"""
Isolated Router Transport Protocol & Adapters (MikroTik RouterOS v7 REST + Mock).

Architectural boundary:
- Django & Dramatiq workers ONLY talk to routers through this thin interface.
- Hard socket timeouts (connect=3s, read=5s) + Redis CircuitBreaker guarantee an
  offline router can NEVER hang workers or crash HTTP requests.
- Phase 2 scaling: swap this module's implementation to an internal Go daemon
  with zero changes to Django views, models, or React!
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol
import uuid

import httpx
from workers.circuit_breaker import CircuitBreaker


@dataclass(frozen=True)
class RouterConnectionConfig:
    tenant_id: uuid.UUID
    router_id: uuid.UUID
    name: str
    host: str
    api_port: int
    rest_port: int
    username: str
    password: str
    transport_mode: str  # "rest_v7" | "api_legacy" | "mock"
    verify_tls: bool = False


@dataclass(frozen=True)
class RouterHealthSnapshot:
    online: bool
    routeros_version: str
    cpu_load: int
    memory_used_pct: int
    uptime_str: str
    active_hotspot_count: int
    active_pppoe_count: int
    active_static_count: int
    error: str = ""


class RouterTransport(Protocol):
    def fetch_health(self, cfg: RouterConnectionConfig) -> RouterHealthSnapshot: ...
    def sync_ip_pool(self, cfg: RouterConnectionConfig, name: str, ranges: str) -> None: ...
    def export_rsc_backup(self, cfg: RouterConnectionConfig) -> str: ...
    def provision_subscriber(
        self,
        cfg: RouterConnectionConfig,
        *,
        username: str,
        password: str,
        service_type: str,
        profile_name: str,
    ) -> None: ...
    def disconnect_subscriber(
        self,
        cfg: RouterConnectionConfig,
        *,
        username: str,
        service_type: str,
    ) -> None: ...


class MikroTikRestTransport:
    """
    RouterOS v7+ native REST API transport (`https://<wg-ip>:<port>/rest/...`).
    Enforces strict connect=3s / read=5s timeouts on every call.
    """

    TIMEOUT = httpx.Timeout(connect=3.0, read=5.0, write=5.0, pool=3.0)

    def _client(self, cfg: RouterConnectionConfig) -> httpx.Client:
        scheme = "https" if cfg.rest_port == 443 else "http"
        base_url = f"{scheme}://{cfg.host}:{cfg.rest_port}/rest"
        return httpx.Client(
            base_url=base_url,
            auth=(cfg.username, cfg.password),
            timeout=self.TIMEOUT,
            verify=cfg.verify_tls,
        )

    def fetch_health(self, cfg: RouterConnectionConfig) -> RouterHealthSnapshot:
        with self._client(cfg) as client:
            res = client.get("/system/resource")
            res.raise_for_status()
            data = res.json()

            total_mem = int(data.get("total-memory", 1) or 1)
            free_mem = int(data.get("free-memory", 0) or 0)
            mem_pct = min(100, max(0, int(((total_mem - free_mem) / total_mem) * 100)))

            # Count live sessions with safe fallbacks
            hotspot = self._safe_count(client, "/ip/hotspot/active")
            pppoe = self._safe_count(client, "/ppp/active")
            static = self._safe_count(client, "/queue/simple")

            return RouterHealthSnapshot(
                online=True,
                routeros_version=str(data.get("version", "7.x")),
                cpu_load=int(data.get("cpu-load", 0) or 0),
                memory_used_pct=mem_pct,
                uptime_str=str(data.get("uptime", "0s")),
                active_hotspot_count=hotspot,
                active_pppoe_count=pppoe,
                active_static_count=static,
            )

    def _safe_count(self, client: httpx.Client, endpoint: str) -> int:
        try:
            r = client.get(endpoint, params={"count-only": "true"})
            if r.status_code == 200:
                payload = r.json()
                if isinstance(payload, dict) and "ret" in payload:
                    return int(payload["ret"])
                if isinstance(payload, list):
                    return len(payload)
        except Exception:
            pass
        return 0

    def sync_ip_pool(self, cfg: RouterConnectionConfig, name: str, ranges: str) -> None:
        with self._client(cfg) as client:
            existing = client.get("/ip/pool", params={"name": name})
            existing.raise_for_status()
            rows = existing.json()
            if isinstance(rows, list) and rows:
                pool_id = rows[0].get(".id")
                upd = client.patch(f"/ip/pool/{pool_id}", json={"ranges": ranges})
                upd.raise_for_status()
            else:
                crt = client.put("/ip/pool", json={"name": name, "ranges": ranges})
                crt.raise_for_status()

    def export_rsc_backup(self, cfg: RouterConnectionConfig) -> str:
        with self._client(cfg) as client:
            res = client.post("/export", json={"terse": True})
            res.raise_for_status()
            return res.text

    def provision_subscriber(
        self,
        cfg: RouterConnectionConfig,
        *,
        username: str,
        password: str,
        service_type: str,
        profile_name: str,
    ) -> None:
        endpoint = "/ip/hotspot/user" if service_type == "hotspot" else "/ppp/secret"
        with self._client(cfg) as client:
            existing = client.get(endpoint, params={"name": username})
            existing.raise_for_status()
            rows = existing.json()
            payload = {"name": username, "password": password, "profile": profile_name, "disabled": "no"}
            if isinstance(rows, list) and rows:
                uid = rows[0].get(".id")
                client.patch(f"{endpoint}/{uid}", json=payload).raise_for_status()
            else:
                client.put(endpoint, json=payload).raise_for_status()

    def disconnect_subscriber(
        self,
        cfg: RouterConnectionConfig,
        *,
        username: str,
        service_type: str,
    ) -> None:
        active_ep = "/ip/hotspot/active" if service_type == "hotspot" else "/ppp/active"
        with self._client(cfg) as client:
            rows = client.get(active_ep, params={"user" if service_type == "hotspot" else "name": username}).json()
            if isinstance(rows, list):
                for row in rows:
                    if row.get(".id"):
                        client.delete(f"{active_ep}/{row['.id']}")


class MockRouterTransport:
    """
    Deterministic simulated RouterOS transport for local dev & automated tests
    when no physical MikroTik router is connected yet.
    """

    def fetch_health(self, cfg: RouterConnectionConfig) -> RouterHealthSnapshot:
        if cfg.host.startswith("192.0.2."):  # RFC 5737 TEST-NET-1 simulates unreachable router
            raise TimeoutError(f"Simulated timeout connecting to {cfg.host}:{cfg.api_port}")
        return RouterHealthSnapshot(
            online=True,
            routeros_version="7.16.2 (stable)",
            cpu_load=14,
            memory_used_pct=38,
            uptime_str="4d12h31m",
            active_hotspot_count=27,
            active_pppoe_count=19,
            active_static_count=4,
        )

    def sync_ip_pool(self, cfg: RouterConnectionConfig, name: str, ranges: str) -> None:
        if cfg.host.startswith("192.0.2."):
            raise TimeoutError(f"Simulated timeout syncing pool '{name}' to {cfg.host}")

    def export_rsc_backup(self, cfg: RouterConnectionConfig) -> str:
        if cfg.host.startswith("192.0.2."):
            raise TimeoutError(f"Simulated timeout exporting backup from {cfg.host}")
        return (
            f"# BeeSync Simulated RouterOS Export\n"
            f"# Router: {cfg.name} ({cfg.host})\n"
            f"/system identity set name=\"{cfg.name}\"\n"
        )

    def provision_subscriber(
        self,
        cfg: RouterConnectionConfig,
        *,
        username: str,
        password: str,
        service_type: str,
        profile_name: str,
    ) -> None:
        if cfg.host.startswith("192.0.2."):
            raise TimeoutError(f"Simulated timeout provisioning '{username}' on {cfg.host}")

    def disconnect_subscriber(
        self,
        cfg: RouterConnectionConfig,
        *,
        username: str,
        service_type: str,
    ) -> None:
        if cfg.host.startswith("192.0.2."):
            raise TimeoutError(f"Simulated timeout disconnecting '{username}' on {cfg.host}")


def get_transport(mode: str) -> RouterTransport:
    if mode == "mock":
        return MockRouterTransport()
    return MikroTikRestTransport()


def execute_with_circuit_breaker(cfg: RouterConnectionConfig, fn, *args, **kwargs):
    """Wrap any router transport operation in a per-tenant, per-router Redis CircuitBreaker."""
    cb = CircuitBreaker(
        tenant_id=cfg.tenant_id,
        resource_key=f"router:{cfg.router_id}",
        failure_threshold=3,
        cooldown_seconds=60,
    )
    return cb.call(fn, cfg, *args, **kwargs)
