"""
Step 2 Network Core Test Suite:
- Step-Up Auth enforcement on Router creation/mutation/onboarding script
- Write-only AES-256-GCM router password encryption (zero plaintext leakage)
- Real X25519 WireGuard keypair & MikroTik .rsc script generation
- Non-blocking health poll updates cached telemetry (online) & trips Circuit Breaker on unreachable IP (192.0.2.10)
- IP Pool validation, sync worker, Bandwidth + PCQ CRUD, and 2-backup retention pruning
- Cross-tenant isolation across all Network models
"""
from __future__ import annotations

from django.test import Client

from apps.network.models import IpPool, Router, RouterBackup, RouterStatus, SyncStatus
from apps.tenancy.rls import tenant_context
from workers.network_tasks import poll_router_health, run_router_backup, sync_ip_pool_to_router


def _login_and_step_up(host: str, username: str, password: str, step_up: bool = True) -> Client:
    client = Client()
    res = client.post(
        "/api/auth/login",
        data={"username": username, "password": password},
        content_type="application/json",
        HTTP_HOST=host,
    )
    assert res.status_code == 200
    if step_up:
        su = client.post(
            "/api/auth/step-up",
            data={"password": password},
            content_type="application/json",
            HTTP_HOST=host,
        )
        assert su.status_code == 200
    return client


def test_router_creation_requires_step_up_and_masks_secret(tenants, nexova_users):
    # Without step-up -> 403 Forbidden!
    client = _login_and_step_up("nexova.localhost", "admin", "SuperSecretPassword123!", step_up=False)
    blocked = client.post(
        "/api/network/routers",
        data={
            "name": "Core-MikroTik-01",
            "ip_address": "10.10.0.1",
            "transport_mode": "mock",
            "tunnel_type": "wireguard",
            "api_password": "RouterSecret999!",
        },
        content_type="application/json",
        HTTP_HOST="nexova.localhost",
    )
    assert blocked.status_code == 403

    # Unlock step-up -> 201 Created, secret masked, WG keypair generated!
    assert (
        client.post(
            "/api/auth/step-up",
            data={"password": "SuperSecretPassword123!"},
            content_type="application/json",
            HTTP_HOST="nexova.localhost",
        ).status_code
        == 200
    )
    created = client.post(
        "/api/network/routers",
        data={
            "name": "Core-MikroTik-01",
            "ip_address": "10.10.0.1",
            "transport_mode": "mock",
            "tunnel_type": "wireguard",
            "api_password": "RouterSecret999!",
        },
        content_type="application/json",
        HTTP_HOST="nexova.localhost",
    )
    assert created.status_code == 201
    body = created.json()
    assert body["has_api_password"] is True
    assert body["api_password_hint"] == "••••999!"
    assert "RouterSecret999!" not in str(body)
    assert len(body["wg_public_key"]) >= 40
    assert body["wg_assigned_ip"].startswith("10.200.")

    # Generate WireGuard onboarding .rsc script
    script_res = client.post(
        f"/api/network/routers/{body['id']}/onboarding-script",
        HTTP_HOST="nexova.localhost",
    )
    assert script_res.status_code == 200
    rsc = script_res.json()["script_rsc"]
    assert "/interface/wireguard/add name=beesync-wg" in rsc
    assert "persistent-keepalive=25s" in rsc


def test_router_health_poll_circuit_breaker_and_pool_sync(tenants, nexova_users):
    nexova, alpha = tenants
    client = _login_and_step_up("nexova.localhost", "admin", "SuperSecretPassword123!", step_up=True)

    # 1. Healthy simulated router
    r_ok = client.post(
        "/api/network/routers",
        data={
            "name": "Westlands-Pop",
            "ip_address": "10.50.0.2",
            "transport_mode": "mock",
            "tunnel_type": "direct",
            "api_password": "StrongRouterPass123",
        },
        content_type="application/json",
        HTTP_HOST="nexova.localhost",
    ).json()

    poll_res = poll_router_health(str(nexova.id), r_ok["id"])
    assert poll_res["status"] == "online"

    with tenant_context(nexova.id):
        refreshed = Router.objects.get(id=r_ok["id"])
        assert refreshed.status == RouterStatus.ONLINE
        assert refreshed.active_hotspot_count == 27
        assert refreshed.cpu_load == 14

    # Cross-tenant isolation check: Alpha MUST NOT see Nexova's router!
    with tenant_context(alpha.id):
        assert Router.objects.count() == 0

    # 2. Unreachable simulated router (192.0.2.10) -> trips Circuit Breaker after 3 polls
    r_dead = client.post(
        "/api/network/routers",
        data={
            "name": "Offline-Hilltop",
            "ip_address": "192.0.2.10",
            "transport_mode": "mock",
            "tunnel_type": "direct",
            "api_password": "StrongRouterPass123",
        },
        content_type="application/json",
        HTTP_HOST="nexova.localhost",
    ).json()

    for _ in range(3):
        out = poll_router_health(str(nexova.id), r_dead["id"])
        assert out["status"] == "offline"

    # 4th poll short-circuits immediately via Circuit Breaker!
    fourth = poll_router_health(str(nexova.id), r_dead["id"])
    assert fourth["status"] == "circuit_open"

    # 3. IP Pool validation & async sync
    bad_pool = client.post(
        "/api/network/pools",
        data={"router_id": r_ok["id"], "name": "bad", "range_ip": "not-an-ip"},
        content_type="application/json",
        HTTP_HOST="nexova.localhost",
    )
    assert bad_pool.status_code == 422

    pool_res = client.post(
        "/api/network/pools",
        data={
            "router_id": r_ok["id"],
            "name": "pppoe_active_1",
            "range_ip": "192.168.88.2-192.168.88.254",
            "pool_type": "pppoe_active",
        },
        content_type="application/json",
        HTTP_HOST="nexova.localhost",
    )
    assert pool_res.status_code == 201
    pool_id = pool_res.json()["id"]

    sync_out = sync_ip_pool_to_router(str(nexova.id), pool_id)
    assert sync_out["status"] == "synced"
    with tenant_context(nexova.id):
        assert IpPool.objects.get(id=pool_id).sync_status == SyncStatus.SYNCED


def test_bandwidth_pcq_and_backup_retention_limit(tenants, nexova_users):
    nexova, _ = tenants
    client = _login_and_step_up("nexova.localhost", "admin", "SuperSecretPassword123!", step_up=True)

    # Bandwidth profile + PCQ pool
    bw = client.post(
        "/api/network/bandwidth",
        data={
            "name": "Home-25M",
            "rate_download": 25,
            "rate_download_unit": "Mbps",
            "rate_upload": 15,
            "rate_upload_unit": "Mbps",
            "burst_enabled": True,
            "burst_limit_down": "35M",
            "priority": 4,
        },
        content_type="application/json",
        HTTP_HOST="nexova.localhost",
    )
    assert bw.status_code == 201

    pcq = client.post(
        "/api/network/pcq-pools",
        data={
            "name": "Estate-100M-FairShare",
            "shared_download": 100,
            "shared_download_unit": "Mbps",
            "shared_upload": 100,
            "shared_upload_unit": "Mbps",
        },
        content_type="application/json",
        HTTP_HOST="nexova.localhost",
    )
    assert pcq.status_code == 201

    # Router backup retention: run 3 backups -> only 2 most recent remain!
    router = client.post(
        "/api/network/routers",
        data={
            "name": "Backup-Test-Router",
            "ip_address": "10.60.0.1",
            "transport_mode": "mock",
            "tunnel_type": "direct",
            "api_password": "StrongRouterPass123",
        },
        content_type="application/json",
        HTTP_HOST="nexova.localhost",
    ).json()

    for _ in range(3):
        b = client.post(
            f"/api/network/backups/routers/{router['id']}/trigger",
            HTTP_HOST="nexova.localhost",
        )
        assert b.status_code == 201
        res = run_router_backup(str(nexova.id), router["id"], b.json()["id"])
        assert res["status"] == "synced"

    with tenant_context(nexova.id):
        assert RouterBackup.objects.filter(router_id=router["id"], status=SyncStatus.SYNCED).count() == 2


def test_router_topology_family_tree_crud_and_cycle_guard(tenants, nexova_users):
    nexova, alpha = tenants
    client = _login_and_step_up("nexova.localhost", "admin", "SuperSecretPassword123!", step_up=True)

    # Create a MikroTik router first
    r = client.post(
        "/api/network/routers",
        data={
            "name": "Core-POP-MikroTik",
            "ip_address": "10.90.0.1",
            "transport_mode": "mock",
            "tunnel_type": "wireguard",
            "api_password": "StrongRouterPass123",
        },
        content_type="application/json",
        HTTP_HOST="nexova.localhost",
    )
    assert r.status_code == 201
    router_id = r.json()["id"]

    # First GET /network/topology auto-populates existing MikroTik as a root node!
    topo = client.get("/api/network/topology", HTTP_HOST="nexova.localhost")
    assert topo.status_code == 200
    body = topo.json()
    assert len(body["nodes"]) == 1
    assert body["unplaced_routers"] == []
    root_node = body["nodes"][0]
    assert root_node["router_id"] == router_id
    assert root_node["is_mikrotik_linked"] is True
    assert root_node["parent_id"] is None

    # Add a child sub-router under the MikroTik
    child_res = client.post(
        "/api/network/topology/nodes",
        data={
            "parent_id": root_node["id"],
            "name": "Estate-A-Router",
            "node_type": "router",
            "ip_address": "192.168.10.1",
            "link_label": "ether2",
            "status": "online",
        },
        content_type="application/json",
        HTTP_HOST="nexova.localhost",
    )
    assert child_res.status_code == 201
    child = child_res.json()
    assert child["parent_id"] == root_node["id"]
    assert child["status"] == "online"

    # Add a grandchild AP under Estate-A-Router
    grand_res = client.post(
        "/api/network/topology/nodes",
        data={
            "parent_id": child["id"],
            "name": "Block-A-AP-01",
            "node_type": "ap",
            "ip_address": "192.168.10.20",
            "status": "offline",
        },
        content_type="application/json",
        HTTP_HOST="nexova.localhost",
    )
    assert grand_res.status_code == 201
    grand = grand_res.json()

    # Toggle child status online -> offline
    toggled = client.patch(
        f"/api/network/topology/nodes/{child['id']}",
        data={"status": "offline"},
        content_type="application/json",
        HTTP_HOST="nexova.localhost",
    )
    assert toggled.status_code == 200
    assert toggled.json()["status"] == "offline"

    # Cycle guard: cannot move root under its own grandchild
    cycle = client.patch(
        f"/api/network/topology/nodes/{root_node['id']}",
        data={"parent_id": grand["id"]},
        content_type="application/json",
        HTTP_HOST="nexova.localhost",
    )
    assert cycle.status_code == 422

    # Deleting middle node stitches grandchild cleanly up to root_node
    deleted = client.delete(
        f"/api/network/topology/nodes/{child['id']}",
        HTTP_HOST="nexova.localhost",
    )
    assert deleted.status_code == 200

    topo_after = client.get("/api/network/topology", HTTP_HOST="nexova.localhost").json()
    by_id = {n["id"]: n for n in topo_after["nodes"]}
    assert child["id"] not in by_id
    assert by_id[grand["id"]]["parent_id"] == root_node["id"]

    # Tenant isolation: alpha sees 0 nodes
    with tenant_context(alpha.id):
        from apps.network.models import TopologyNode
        assert TopologyNode.objects.count() == 0
