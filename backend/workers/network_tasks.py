"""
Step 2 Dramatiq background actors for non-blocking MikroTik RouterOS operations:
- `poll_router_health`     (queue: router_sync) -> updates cached CPU/RAM/online user telemetry
- `sync_ip_pool_to_router` (queue: router_sync) -> idempotent IP pool sync with retries
- `run_router_backup`      (queue: bulk)        -> exports .rsc & retains latest 2 backups/router
"""
from __future__ import annotations

import uuid
import dramatiq
import structlog
from django.utils import timezone

from apps.network.models import IpPool, Router, RouterBackup, RouterStatus, SyncStatus
from apps.tenancy.models import Tenant
from apps.tenancy.rls import tenant_context
from router_service.transport import (
    RouterConnectionConfig,
    execute_with_circuit_breaker,
    get_transport,
)
from workers.broker import QUEUE_BULK, QUEUE_ROUTER_SYNC
from workers.circuit_breaker import CircuitOpenError

logger = structlog.get_logger(__name__)


def _build_conn_config(tenant: Tenant, router: Router) -> RouterConnectionConfig:
    password = (
        tenant.decrypt_secret(router.api_password_enc, context="router_api")
        if router.api_password_enc
        else ""
    )
    target_host = router.wg_assigned_ip if (router.tunnel_type == "wireguard" and router.wg_assigned_ip) else router.ip_address
    return RouterConnectionConfig(
        tenant_id=tenant.id,
        router_id=router.id,
        name=router.name,
        host=str(target_host),
        api_port=router.api_port,
        rest_port=router.rest_port,
        username=router.api_username,
        password=password,
        transport_mode=router.transport_mode,
    )


@dramatiq.actor(queue_name=QUEUE_ROUTER_SYNC, max_retries=3, min_backoff=10_000)
def poll_router_health(tenant_id: str, router_id: str) -> dict:
    tid = uuid.UUID(tenant_id)
    tenant = Tenant.objects.get(id=tid)
    with tenant_context(tid):
        router = Router.objects.filter(id=router_id, deleted_at__isnull=True).first()
        if not router:
            return {"status": "missing"}

        cfg = _build_conn_config(tenant, router)
        transport = get_transport(cfg.transport_mode)
        try:
            snap = execute_with_circuit_breaker(cfg, transport.fetch_health)
            router.status = RouterStatus.ONLINE
            router.routeros_version = snap.routeros_version
            router.cpu_load = snap.cpu_load
            router.memory_used_pct = snap.memory_used_pct
            router.uptime_str = snap.uptime_str
            router.active_hotspot_count = snap.active_hotspot_count
            router.active_pppoe_count = snap.active_pppoe_count
            router.active_static_count = snap.active_static_count
            router.last_seen_at = timezone.now()
            router.last_error = ""
            router.save(
                update_fields=[
                    "status",
                    "routeros_version",
                    "cpu_load",
                    "memory_used_pct",
                    "uptime_str",
                    "active_hotspot_count",
                    "active_pppoe_count",
                    "active_static_count",
                    "last_seen_at",
                    "last_error",
                    "updated_at",
                ]
            )
            return {"status": "online", "cpu_load": snap.cpu_load}
        except CircuitOpenError as exc:
            router.status = RouterStatus.OFFLINE
            router.last_error = str(exc)[:250]
            router.save(update_fields=["status", "last_error", "updated_at"])
            logger.warning("router_poll_circuit_open", router_id=router_id)
            return {"status": "circuit_open"}
        except Exception as exc:
            router.status = RouterStatus.OFFLINE
            router.last_error = str(exc)[:250]
            router.save(update_fields=["status", "last_error", "updated_at"])
            logger.warning("router_poll_failed", router_id=router_id, error=str(exc))
            return {"status": "offline", "error": str(exc)}


@dramatiq.actor(queue_name=QUEUE_ROUTER_SYNC, max_retries=4, min_backoff=15_000)
def sync_ip_pool_to_router(tenant_id: str, pool_id: str) -> dict:
    tid = uuid.UUID(tenant_id)
    tenant = Tenant.objects.get(id=tid)
    with tenant_context(tid):
        pool = IpPool.objects.select_related("router").filter(id=pool_id).first()
        if not pool or pool.router.deleted_at is not None:
            return {"status": "missing"}

        cfg = _build_conn_config(tenant, pool.router)
        transport = get_transport(cfg.transport_mode)
        try:
            execute_with_circuit_breaker(cfg, transport.sync_ip_pool, pool.name, pool.range_ip)
            pool.sync_status = SyncStatus.SYNCED
            pool.last_synced_at = timezone.now()
            pool.last_sync_error = ""
            pool.save(update_fields=["sync_status", "last_synced_at", "last_sync_error", "updated_at"])
            return {"status": "synced"}
        except Exception as exc:
            pool.sync_status = SyncStatus.FAILED
            pool.last_sync_error = str(exc)[:250]
            pool.save(update_fields=["sync_status", "last_sync_error", "updated_at"])
            return {"status": "failed", "error": str(exc)}


@dramatiq.actor(queue_name=QUEUE_BULK, max_retries=2, min_backoff=30_000)
def run_router_backup(tenant_id: str, router_id: str, backup_id: str) -> dict:
    tid = uuid.UUID(tenant_id)
    tenant = Tenant.objects.get(id=tid)
    with tenant_context(tid):
        backup = RouterBackup.objects.select_related("router").filter(id=backup_id, router_id=router_id).first()
        if not backup:
            return {"status": "missing"}

        cfg = _build_conn_config(tenant, backup.router)
        transport = get_transport(cfg.transport_mode)
        try:
            rsc_content = execute_with_circuit_breaker(cfg, transport.export_rsc_backup)
            backup.content_preview = rsc_content[:4000]
            backup.size_bytes = len(rsc_content.encode("utf-8"))
            backup.status = SyncStatus.SYNCED
            backup.error_message = ""
            backup.save(update_fields=["content_preview", "size_bytes", "status", "error_message", "updated_at"])

            # Retention policy: retain ONLY the 2 most recent successful backups per router
            old_ids = list(
                RouterBackup.objects.filter(router_id=router_id, status=SyncStatus.SYNCED)
                .order_by("-created_at")
                .values_list("id", flat=True)[2:]
            )
            if old_ids:
                RouterBackup.objects.filter(id__in=old_ids).delete()
            return {"status": "synced", "size_bytes": backup.size_bytes}
        except Exception as exc:
            backup.status = SyncStatus.FAILED
            backup.error_message = str(exc)[:250]
            backup.save(update_fields=["status", "error_message", "updated_at"])
            return {"status": "failed", "error": str(exc)}
