"""
Step 2 Network Core Django Ninja API (`/api/network/*`):
- All router credential mutations enforce Step-Up Authentication (`require_step_up`).
- All router/pool/backup syncs are 100% non-blocking (dispatched via transaction.on_commit to Dramatiq).
- Passwords are encrypted with AES-256-GCM per-tenant DEK and NEVER returned in API responses.
"""
from __future__ import annotations

import hashlib
from django.conf import settings
from django.db import IntegrityError, transaction
from django.http import HttpRequest
from django.utils import timezone
from ninja import Query, Router as NinjaRouter, Status
from ninja.errors import HttpError

from apps.iam.auth import record_audit, require_step_up, tenant_session_auth
from apps.iam.models import RecycleBinItem, User
from apps.iam.permissions import assert_permission
from apps.network.models import (
    BandwidthProfile,
    IpPool,
    PcqPool,
    PoolType,
    RateUnit,
    Router,
    RouterBackup,
    RouterStatus,
    SyncStatus,
    TopologyNode,
    TopologyNodeType,
    TransportMode,
    TunnelType,
)
from apps.network.schemas import (
    BandwidthCreateIn,
    BandwidthOut,
    BandwidthUpdateIn,
    IpPoolCreateIn,
    IpPoolOut,
    IpPoolUpdateIn,
    NetworkSummaryOut,
    OnboardingScriptOut,
    PcqPoolCreateIn,
    PcqPoolOut,
    RouterBackupOut,
    RouterCreateIn,
    RouterOut,
    RouterUpdateIn,
    TopologyNodeCreateIn,
    TopologyNodeOut,
    TopologyNodeUpdateIn,
    TopologyTreeOut,
    UnplacedRouterOut,
)
from apps.iam.schemas import MessageOut
from apps.tenancy.crypto import mask_secret
from router_service.wireguard import (
    generate_wireguard_keypair,
    render_openvpn_rsc_fallback,
    render_wireguard_rsc_script,
)
from workers.network_tasks import poll_router_health, run_router_backup, sync_ip_pool_to_router

network_router = NinjaRouter(auth=tenant_session_auth)


def _allocate_wg_ip(tenant_id, router_name: str) -> str:
    """Deterministically allocate an isolated /32 tunnel IP inside 10.200.1.2 - 10.200.254.254."""
    digest = hashlib.sha256(f"{tenant_id}:{router_name}".encode("utf-8")).digest()
    oct3 = 1 + (digest[0] % 253)
    oct4 = 2 + (digest[1] % 252)
    return f"10.200.{oct3}.{oct4}"


def _serialize_router(r: Router) -> RouterOut:
    return RouterOut(
        id=str(r.id),
        name=r.name,
        description=r.description,
        ip_address=r.ip_address,
        api_port=r.api_port,
        rest_port=r.rest_port,
        transport_mode=r.transport_mode,
        tunnel_type=r.tunnel_type,
        api_username=r.api_username,
        has_api_password=bool(r.api_password_enc),
        api_password_hint=r.api_password_hint,
        wg_public_key=r.wg_public_key,
        wg_assigned_ip=str(r.wg_assigned_ip) if r.wg_assigned_ip else None,
        ovpn_profile_name=r.ovpn_profile_name,
        is_enabled=r.is_enabled,
        premium_edge_enabled=r.premium_edge_enabled,
        status=r.status,
        routeros_version=r.routeros_version,
        cpu_load=r.cpu_load,
        memory_used_pct=r.memory_used_pct,
        uptime_str=r.uptime_str,
        active_hotspot_count=r.active_hotspot_count,
        active_pppoe_count=r.active_pppoe_count,
        active_static_count=r.active_static_count,
        last_seen_at=r.last_seen_at,
        last_error=r.last_error,
        created_at=r.created_at,
    )


def _serialize_pool(p: IpPool) -> IpPoolOut:
    return IpPoolOut(
        id=str(p.id),
        router_id=str(p.router_id),
        router_name=p.router.name,
        name=p.name,
        range_ip=p.range_ip,
        pool_type=p.pool_type,
        sync_status=p.sync_status,
        last_synced_at=p.last_synced_at,
        last_sync_error=p.last_sync_error,
        created_at=p.created_at,
    )


def _serialize_bw(b: BandwidthProfile) -> BandwidthOut:
    return BandwidthOut(
        id=str(b.id),
        name=b.name,
        rate_download=b.rate_download,
        rate_download_unit=b.rate_download_unit,
        rate_upload=b.rate_upload,
        rate_upload_unit=b.rate_upload_unit,
        burst_enabled=b.burst_enabled,
        burst_limit_down=b.burst_limit_down,
        burst_limit_up=b.burst_limit_up,
        burst_threshold_down=b.burst_threshold_down,
        burst_threshold_up=b.burst_threshold_up,
        burst_time=b.burst_time,
        priority=b.priority,
        created_at=b.created_at,
    )


def _serialize_pcq(p: PcqPool) -> PcqPoolOut:
    return PcqPoolOut(
        id=str(p.id),
        name=p.name,
        shared_download=p.shared_download,
        shared_download_unit=p.shared_download_unit,
        shared_upload=p.shared_upload,
        shared_upload_unit=p.shared_upload_unit,
        created_at=p.created_at,
    )


def _serialize_backup(b: RouterBackup) -> RouterBackupOut:
    return RouterBackupOut(
        id=str(b.id),
        router_id=str(b.router_id),
        router_name=b.router.name,
        filename=b.filename,
        backup_type=b.backup_type,
        size_bytes=b.size_bytes,
        status=b.status,
        error_message=b.error_message,
        content_preview=b.content_preview,
        created_at=b.created_at,
    )


# =============================================================================
# Dashboard Cache Summary (Zero Router Blocking — Reads DB Cache Only!)
# =============================================================================

@network_router.get("/summary", response=NetworkSummaryOut)
def get_network_summary(request: HttpRequest) -> NetworkSummaryOut:
    assert_permission(request, "dashboard")
    routers = list(Router.objects.filter(deleted_at__isnull=True))
    return NetworkSummaryOut(
        total_routers=len(routers),
        online_routers=sum(1 for r in routers if r.status == RouterStatus.ONLINE),
        offline_routers=sum(1 for r in routers if r.status == RouterStatus.OFFLINE),
        total_pools=IpPool.objects.count(),
        total_bandwidth_profiles=BandwidthProfile.objects.count(),
        total_pcq_pools=PcqPool.objects.count(),
        active_hotspot=sum(r.active_hotspot_count for r in routers),
        active_pppoe=sum(r.active_pppoe_count for r in routers),
        active_static=sum(r.active_static_count for r in routers),
    )


# =============================================================================
# Routers (Step-Up Auth Protected Credentials + WireGuard Keygen + Non-Blocking Poll)
# =============================================================================

@network_router.get("/routers", response=list[RouterOut])
def list_routers(request: HttpRequest, search: str = Query(default="")) -> list[RouterOut]:
    assert_permission(request, "network")
    qs = Router.objects.filter(deleted_at__isnull=True)
    if search.strip():
        q = search.strip()
        qs = qs.filter(name__icontains=q) | qs.filter(ip_address__icontains=q)
    return [_serialize_router(r) for r in qs[:200]]


@network_router.post("/routers", response={201: RouterOut})
def create_router(request: HttpRequest, payload: RouterCreateIn):
    assert_permission(request, "network")
    require_step_up(request)

    if payload.transport_mode not in {m.value for m in TransportMode}:
        raise HttpError(422, f"Invalid transport_mode '{payload.transport_mode}'.")
    if payload.tunnel_type not in {t.value for t in TunnelType}:
        raise HttpError(422, f"Invalid tunnel_type '{payload.tunnel_type}'.")

    tenant = request.tenant  # type: ignore[attr-defined]
    kp = generate_wireguard_keypair()
    wg_ip = _allocate_wg_ip(tenant.id, payload.name) if payload.tunnel_type == TunnelType.WIREGUARD else None
    ovpn_name = f"{tenant.slug}_{payload.name.lower().replace(' ', '_')}.ovpn"

    try:
        router = Router.objects.create(
            tenant_id=tenant.id,
            name=payload.name.strip(),
            description=payload.description.strip(),
            ip_address=payload.ip_address.strip(),
            api_port=payload.api_port,
            rest_port=payload.rest_port,
            transport_mode=payload.transport_mode,
            tunnel_type=payload.tunnel_type,
            api_username=payload.api_username.strip(),
            api_password_enc=tenant.encrypt_secret(payload.api_password, context="router_api"),
            api_password_hint=mask_secret(payload.api_password) or "••••",
            wg_public_key=kp.public_key_b64,
            wg_private_key_enc=tenant.encrypt_secret(kp.private_key_b64, context="router_wg"),
            wg_assigned_ip=wg_ip,
            ovpn_profile_name=ovpn_name,
            is_enabled=payload.is_enabled,
        )
    except IntegrityError:
        raise HttpError(409, f"A router named '{payload.name}' already exists in this workspace.")

    record_audit(
        request,
        action="network.router_created",
        target_type="router",
        target_id=str(router.id),
        diff={"name": router.name, "tunnel_type": router.tunnel_type, "transport_mode": router.transport_mode},
    )
    return Status(201, _serialize_router(router))


@network_router.patch("/routers/{router_id}", response=RouterOut)
def update_router(request: HttpRequest, router_id: str, payload: RouterUpdateIn) -> RouterOut:
    assert_permission(request, "network")
    require_step_up(request)

    tenant = request.tenant  # type: ignore[attr-defined]
    router = Router.objects.filter(id=router_id, deleted_at__isnull=True).first()
    if not router:
        raise HttpError(404, "Router not found.")

    changed: dict[str, object] = {}
    for field in (
        "name",
        "description",
        "ip_address",
        "api_port",
        "rest_port",
        "transport_mode",
        "tunnel_type",
        "api_username",
        "is_enabled",
        "premium_edge_enabled",
    ):
        val = getattr(payload, field)
        if val is not None:
            setattr(router, field, val)
            changed[field] = val

    if payload.api_password:
        router.api_password_enc = tenant.encrypt_secret(payload.api_password, context="router_api")
        router.api_password_hint = mask_secret(payload.api_password) or "••••"
        changed["api_password"] = "rotated"

    router.save()
    record_audit(request, action="network.router_updated", target_type="router", target_id=str(router.id), diff=changed)
    return _serialize_router(router)


@network_router.delete("/routers/{router_id}", response=MessageOut)
def delete_router(request: HttpRequest, router_id: str) -> MessageOut:
    assert_permission(request, "network")
    require_step_up(request)

    actor: User = request.auth  # type: ignore[attr-defined]
    router = Router.objects.filter(id=router_id, deleted_at__isnull=True).first()
    if not router:
        raise HttpError(404, "Router not found.")

    router.is_enabled = False
    router.deleted_at = timezone.now()
    router.save(update_fields=["is_enabled", "deleted_at", "updated_at"])

    RecycleBinItem.objects.create(
        tenant_id=actor.tenant_id,
        entity_type="router",
        entity_id=str(router.id),
        display_name=f"{router.name} ({router.ip_address})",
        details_json={"tunnel_type": router.tunnel_type, "wg_assigned_ip": str(router.wg_assigned_ip or "")},
        deleted_by=actor,
    )
    record_audit(request, action="network.router_soft_deleted", target_type="router", target_id=str(router.id))
    return MessageOut(detail=f"Router '{router.name}' moved to Recycle Bin.")


@network_router.post("/routers/{router_id}/onboarding-script", response=OnboardingScriptOut)
def get_onboarding_script(request: HttpRequest, router_id: str) -> OnboardingScriptOut:
    """
    Generate the zero-touch WireGuard (RoS 7+) or OpenVPN (RoS 6) .rsc onboarding script.
    Requires Step-Up Auth because the script embeds the router's private key & API password.
    """
    assert_permission(request, "network")
    require_step_up(request)

    tenant = request.tenant  # type: ignore[attr-defined]
    router = Router.objects.filter(id=router_id, deleted_at__isnull=True).first()
    if not router:
        raise HttpError(404, "Router not found.")

    api_pass = tenant.decrypt_secret(router.api_password_enc, context="router_api") if router.api_password_enc else ""
    server_host = getattr(settings, "BEESYNC_WG_ENDPOINT_HOST", "vpn.beesync.local")
    server_port = int(getattr(settings, "BEESYNC_WG_ENDPOINT_PORT", 51820))
    server_pub = getattr(settings, "BEESYNC_WG_SERVER_PUBLIC_KEY", "REPLACE_WITH_BEESYNC_WG_SERVER_PUBKEY=")

    if router.tunnel_type == TunnelType.OPENVPN:
        script = render_openvpn_rsc_fallback(
            tenant_slug=tenant.slug,
            router_name=router.name,
            ovpn_profile_name=router.ovpn_profile_name,
            server_host=server_host,
            api_username=router.api_username,
            api_password=api_pass,
            api_port=router.api_port,
        )
    else:
        wg_priv = tenant.decrypt_secret(router.wg_private_key_enc, context="router_wg") if router.wg_private_key_enc else ""
        script = render_wireguard_rsc_script(
            tenant_slug=tenant.slug,
            router_name=router.name,
            wg_private_key=wg_priv,
            wg_assigned_ip=str(router.wg_assigned_ip or "10.200.1.2"),
            server_public_key=server_pub,
            server_endpoint_host=server_host,
            server_endpoint_port=server_port,
            api_username=router.api_username,
            api_password=api_pass,
            api_port=router.api_port,
        )

    record_audit(request, action="network.onboarding_script_viewed", target_type="router", target_id=str(router.id))
    return OnboardingScriptOut(
        router_id=str(router.id),
        router_name=router.name,
        tunnel_type=router.tunnel_type,
        wg_public_key=router.wg_public_key,
        wg_assigned_ip=str(router.wg_assigned_ip) if router.wg_assigned_ip else None,
        ovpn_profile_name=router.ovpn_profile_name,
        script_rsc=script,
    )


@network_router.post("/routers/{router_id}/poll-health", response=MessageOut)
def trigger_router_health_poll(request: HttpRequest, router_id: str) -> MessageOut:
    """Enqueue non-blocking health poll onto `router_sync` Dramatiq queue (<20ms response!)."""
    assert_permission(request, "network")
    tenant = request.tenant  # type: ignore[attr-defined]
    router = Router.objects.filter(id=router_id, deleted_at__isnull=True).first()
    if not router:
        raise HttpError(404, "Router not found.")

    tid, rid = str(tenant.id), str(router.id)
    transaction.on_commit(lambda: poll_router_health.send(tid, rid))
    return MessageOut(detail=f"Health poll queued for '{router.name}'.")


# =============================================================================
# IP Pools (`/api/network/pools/*`)
# =============================================================================

@network_router.get("/pools", response=list[IpPoolOut])
def list_ip_pools(request: HttpRequest, router_id: str = Query(default="")) -> list[IpPoolOut]:
    assert_permission(request, "network")
    qs = IpPool.objects.select_related("router").filter(router__deleted_at__isnull=True)
    if router_id.strip():
        qs = qs.filter(router_id=router_id.strip())
    return [_serialize_pool(p) for p in qs[:200]]


@network_router.post("/pools", response={201: IpPoolOut})
def create_ip_pool(request: HttpRequest, payload: IpPoolCreateIn):
    assert_permission(request, "network")
    if payload.pool_type not in {t.value for t in PoolType}:
        raise HttpError(422, f"Invalid pool_type '{payload.pool_type}'.")

    tenant = request.tenant  # type: ignore[attr-defined]
    router = Router.objects.filter(id=payload.router_id, deleted_at__isnull=True).first()
    if not router:
        raise HttpError(404, "Target router not found.")

    try:
        pool = IpPool.objects.create(
            tenant_id=tenant.id,
            router=router,
            name=payload.name.strip(),
            range_ip=payload.range_ip.strip(),
            pool_type=payload.pool_type,
            sync_status=SyncStatus.PENDING,
        )
    except IntegrityError:
        raise HttpError(409, f"Pool '{payload.name}' already exists on router '{router.name}'.")

    tid, pid = str(tenant.id), str(pool.id)
    transaction.on_commit(lambda: sync_ip_pool_to_router.send(tid, pid))
    record_audit(request, action="network.pool_created", target_type="ip_pool", target_id=pid, diff={"name": pool.name})
    return Status(201, _serialize_pool(pool))


@network_router.patch("/pools/{pool_id}", response=IpPoolOut)
def update_ip_pool(request: HttpRequest, pool_id: str, payload: IpPoolUpdateIn) -> IpPoolOut:
    assert_permission(request, "network")
    tenant = request.tenant  # type: ignore[attr-defined]
    pool = IpPool.objects.select_related("router").filter(id=pool_id).first()
    if not pool:
        raise HttpError(404, "IP pool not found.")

    for field in ("name", "range_ip", "pool_type"):
        val = getattr(payload, field)
        if val is not None:
            setattr(pool, field, val)
    pool.sync_status = SyncStatus.PENDING
    pool.save()

    tid, pid = str(tenant.id), str(pool.id)
    transaction.on_commit(lambda: sync_ip_pool_to_router.send(tid, pid))
    return _serialize_pool(pool)


@network_router.delete("/pools/{pool_id}", response=MessageOut)
def delete_ip_pool(request: HttpRequest, pool_id: str) -> MessageOut:
    assert_permission(request, "network")
    deleted, _ = IpPool.objects.filter(id=pool_id).delete()
    if not deleted:
        raise HttpError(404, "IP pool not found.")
    record_audit(request, action="network.pool_deleted", target_type="ip_pool", target_id=pool_id)
    return MessageOut(detail="IP pool deleted.")


@network_router.post("/pools/sync-all", response=MessageOut)
def sync_all_pools(request: HttpRequest) -> MessageOut:
    assert_permission(request, "network")
    tenant = request.tenant  # type: ignore[attr-defined]
    pools = list(IpPool.objects.filter(router__deleted_at__isnull=True))
    tid = str(tenant.id)
    for pool in pools:
        pool.sync_status = SyncStatus.PENDING
        pool.save(update_fields=["sync_status", "updated_at"])
        pid = str(pool.id)
        transaction.on_commit(lambda p=pid: sync_ip_pool_to_router.send(tid, p))
    return MessageOut(detail=f"Queued sync for {len(pools)} IP pool(s).")


@network_router.post("/pools/{pool_id}/sync", response=MessageOut)
def sync_single_pool(request: HttpRequest, pool_id: str) -> MessageOut:
    assert_permission(request, "network")
    tenant = request.tenant  # type: ignore[attr-defined]
    pool = IpPool.objects.filter(id=pool_id).first()
    if not pool:
        raise HttpError(404, "IP pool not found.")
    pool.sync_status = SyncStatus.PENDING
    pool.save(update_fields=["sync_status", "updated_at"])
    tid, pid = str(tenant.id), str(pool.id)
    transaction.on_commit(lambda: sync_ip_pool_to_router.send(tid, pid))
    return MessageOut(detail=f"Sync queued for pool '{pool.name}'.")


# =============================================================================
# Bandwidth Profiles & PCQ Shared Pools (`/api/network/bandwidth/*`, `/pcq-pools/*`)
# =============================================================================

@network_router.get("/bandwidth", response=list[BandwidthOut])
def list_bandwidth(request: HttpRequest) -> list[BandwidthOut]:
    assert_permission(request, "plans")
    return [_serialize_bw(b) for b in BandwidthProfile.objects.all()[:200]]


@network_router.post("/bandwidth", response={201: BandwidthOut})
def create_bandwidth(request: HttpRequest, payload: BandwidthCreateIn):
    assert_permission(request, "plans")
    valid_units = {u.value for u in RateUnit}
    if payload.rate_download_unit not in valid_units or payload.rate_upload_unit not in valid_units:
        raise HttpError(422, "Rate unit must be 'Mbps' or 'Kbps'.")

    tenant = request.tenant  # type: ignore[attr-defined]
    try:
        bw = BandwidthProfile.objects.create(tenant_id=tenant.id, **payload.dict())
    except IntegrityError:
        raise HttpError(409, f"Bandwidth profile '{payload.name}' already exists.")
    record_audit(request, action="network.bandwidth_created", target_type="bandwidth", target_id=str(bw.id))
    return Status(201, _serialize_bw(bw))


@network_router.patch("/bandwidth/{bw_id}", response=BandwidthOut)
def update_bandwidth(request: HttpRequest, bw_id: str, payload: BandwidthUpdateIn) -> BandwidthOut:
    assert_permission(request, "plans")
    bw = BandwidthProfile.objects.filter(id=bw_id).first()
    if not bw:
        raise HttpError(404, "Bandwidth profile not found.")
    for k, v in payload.dict(exclude_unset=True).items():
        if v is not None:
            setattr(bw, k, v)
    bw.save()
    return _serialize_bw(bw)


@network_router.delete("/bandwidth/{bw_id}", response=MessageOut)
def delete_bandwidth(request: HttpRequest, bw_id: str) -> MessageOut:
    assert_permission(request, "plans")
    deleted, _ = BandwidthProfile.objects.filter(id=bw_id).delete()
    if not deleted:
        raise HttpError(404, "Bandwidth profile not found.")
    return MessageOut(detail="Bandwidth profile deleted.")


@network_router.get("/pcq-pools", response=list[PcqPoolOut])
def list_pcq_pools(request: HttpRequest) -> list[PcqPoolOut]:
    assert_permission(request, "advanced_bandwidth")
    return [_serialize_pcq(p) for p in PcqPool.objects.all()[:200]]


@network_router.post("/pcq-pools", response={201: PcqPoolOut})
def create_pcq_pool(request: HttpRequest, payload: PcqPoolCreateIn):
    assert_permission(request, "advanced_bandwidth")
    tenant = request.tenant  # type: ignore[attr-defined]
    try:
        pcq = PcqPool.objects.create(tenant_id=tenant.id, **payload.dict())
    except IntegrityError:
        raise HttpError(409, f"PCQ pool '{payload.name}' already exists.")
    record_audit(request, action="network.pcq_created", target_type="pcq_pool", target_id=str(pcq.id))
    return Status(201, _serialize_pcq(pcq))


@network_router.delete("/pcq-pools/{pcq_id}", response=MessageOut)
def delete_pcq_pool(request: HttpRequest, pcq_id: str) -> MessageOut:
    assert_permission(request, "advanced_bandwidth")
    deleted, _ = PcqPool.objects.filter(id=pcq_id).delete()
    if not deleted:
        raise HttpError(404, "PCQ pool not found.")
    return MessageOut(detail="PCQ pool deleted.")


# =============================================================================
# Router Backups (`/api/network/backups/*`)
# =============================================================================

@network_router.get("/backups", response=list[RouterBackupOut])
def list_backups(request: HttpRequest, router_id: str = Query(default="")) -> list[RouterBackupOut]:
    assert_permission(request, "network")
    qs = RouterBackup.objects.select_related("router").filter(router__deleted_at__isnull=True)
    if router_id.strip():
        qs = qs.filter(router_id=router_id.strip())
    return [_serialize_backup(b) for b in qs[:100]]


@network_router.post("/backups/routers/{router_id}/trigger", response={201: RouterBackupOut})
def trigger_router_backup(request: HttpRequest, router_id: str):
    assert_permission(request, "network")
    tenant = request.tenant  # type: ignore[attr-defined]
    router = Router.objects.filter(id=router_id, deleted_at__isnull=True).first()
    if not router:
        raise HttpError(404, "Router not found.")

    ts = timezone.now().strftime("%Y%m%d-%H%M%S")
    backup = RouterBackup.objects.create(
        tenant_id=tenant.id,
        router=router,
        filename=f"{router.name.lower().replace(' ', '_')}_{ts}.rsc",
        backup_type="rsc",
        status=SyncStatus.PENDING,
    )
    tid, rid, bid = str(tenant.id), str(router.id), str(backup.id)
    transaction.on_commit(lambda: run_router_backup.send(tid, rid, bid))
    record_audit(request, action="network.backup_triggered", target_type="router", target_id=rid)
    return Status(201, _serialize_backup(backup))


# =============================================================================
# Router Topology Canvas (Family Tree) (`/api/network/topology/*`)
# =============================================================================

_VALID_TOPO_TYPES = {t.value for t in TopologyNodeType}
_VALID_MANUAL_STATUSES = {"online", "offline"}


def _serialize_topology_node(n: TopologyNode) -> TopologyNodeOut:
    router = n.router if (n.router_id and n.router and n.router.deleted_at is None) else None
    return TopologyNodeOut(
        id=str(n.id),
        parent_id=str(n.parent_id) if n.parent_id else None,
        router_id=str(router.id) if router else None,
        name=router.name if router else n.name,
        node_type=n.node_type,
        ip_address=(str(router.wg_assigned_ip) if router.wg_assigned_ip else router.ip_address)
        if router
        else n.ip_address,
        link_label=n.link_label,
        status=router.status if router else n.status,
        sort_order=n.sort_order,
        notes=n.notes,
        is_mikrotik_linked=router is not None,
        routeros_version=router.routeros_version if router else "",
        cpu_load=router.cpu_load if router else 0,
        memory_used_pct=router.memory_used_pct if router else 0,
        uptime_str=router.uptime_str if router else "",
        active_hotspot_count=router.active_hotspot_count if router else 0,
        active_pppoe_count=router.active_pppoe_count if router else 0,
        active_static_count=router.active_static_count if router else 0,
    )


def _build_topology_response(tenant_id) -> TopologyTreeOut:
    # Auto-populate existing MikroTik routers as root nodes on first visit
    if not TopologyNode.objects.exists():
        routers = list(Router.objects.filter(deleted_at__isnull=True).order_by("name"))
        if routers:
            TopologyNode.objects.bulk_create(
                [
                    TopologyNode(
                        tenant_id=tenant_id,
                        router=r,
                        name=r.name,
                        node_type=TopologyNodeType.MIKROTIK,
                        ip_address=str(r.wg_assigned_ip) if r.wg_assigned_ip else r.ip_address,
                        status="online" if r.status == RouterStatus.ONLINE else "offline",
                        sort_order=idx,
                    )
                    for idx, r in enumerate(routers)
                ]
            )

    nodes = list(
        TopologyNode.objects.select_related("router").order_by("sort_order", "name")
    )
    placed_router_ids = {n.router_id for n in nodes if n.router_id}
    unplaced = [
        UnplacedRouterOut(
            id=str(r.id),
            name=r.name,
            ip_address=str(r.wg_assigned_ip) if r.wg_assigned_ip else r.ip_address,
            status=r.status,
        )
        for r in Router.objects.filter(deleted_at__isnull=True).order_by("name")
        if r.id not in placed_router_ids
    ]
    return TopologyTreeOut(
        nodes=[_serialize_topology_node(n) for n in nodes],
        unplaced_routers=unplaced,
    )


@network_router.get("/topology", response=TopologyTreeOut)
def get_topology(request: HttpRequest) -> TopologyTreeOut:
    assert_permission(request, "network")
    tenant = request.tenant  # type: ignore[attr-defined]
    return _build_topology_response(tenant.id)


@network_router.post("/topology/sync-mikrotiks", response=TopologyTreeOut)
def sync_topology_mikrotiks(request: HttpRequest) -> TopologyTreeOut:
    """Attach any unplaced MikroTik routers as root nodes."""
    assert_permission(request, "network")
    tenant = request.tenant  # type: ignore[attr-defined]
    placed_ids = set(
        TopologyNode.objects.filter(router__isnull=False).values_list("router_id", flat=True)
    )
    unplaced = list(
        Router.objects.filter(deleted_at__isnull=True)
        .exclude(id__in=placed_ids)
        .order_by("name")
    )
    if unplaced:
        base_order = TopologyNode.objects.count()
        TopologyNode.objects.bulk_create(
            [
                TopologyNode(
                    tenant_id=tenant.id,
                    router=r,
                    name=r.name,
                    node_type=TopologyNodeType.MIKROTIK,
                    ip_address=str(r.wg_assigned_ip) if r.wg_assigned_ip else r.ip_address,
                    status="online" if r.status == RouterStatus.ONLINE else "offline",
                    sort_order=base_order + idx,
                )
                for idx, r in enumerate(unplaced)
            ]
        )
    return _build_topology_response(tenant.id)


@network_router.post("/topology/nodes", response={201: TopologyNodeOut})
def create_topology_node(request: HttpRequest, payload: TopologyNodeCreateIn):
    assert_permission(request, "network")
    tenant = request.tenant  # type: ignore[attr-defined]

    if payload.node_type not in _VALID_TOPO_TYPES:
        raise HttpError(422, f"Invalid node_type. Choose from: {', '.join(sorted(_VALID_TOPO_TYPES))}")
    if payload.status not in _VALID_MANUAL_STATUSES:
        raise HttpError(422, "Status must be 'online' or 'offline'.")

    parent = None
    if payload.parent_id:
        parent = TopologyNode.objects.filter(id=payload.parent_id).first()
        if not parent:
            raise HttpError(404, "Parent topology node not found.")

    linked_router = None
    node_name = payload.name.strip()
    node_type = payload.node_type
    ip_addr = payload.ip_address.strip()

    if payload.router_id:
        linked_router = Router.objects.filter(id=payload.router_id, deleted_at__isnull=True).first()
        if not linked_router:
            raise HttpError(404, "MikroTik router not found.")
        if TopologyNode.objects.filter(router=linked_router).exists():
            raise HttpError(409, f"Router '{linked_router.name}' is already placed on the tree.")
        node_name = node_name or linked_router.name
        node_type = TopologyNodeType.MIKROTIK
        ip_addr = ip_addr or (
            str(linked_router.wg_assigned_ip) if linked_router.wg_assigned_ip else linked_router.ip_address
        )
    elif not node_name:
        raise HttpError(422, "Node name is required when not linking an existing MikroTik router.")

    node = TopologyNode.objects.create(
        tenant_id=tenant.id,
        parent=parent,
        router=linked_router,
        name=node_name,
        node_type=node_type,
        ip_address=ip_addr,
        link_label=payload.link_label.strip(),
        status=payload.status,
        sort_order=payload.sort_order,
        notes=payload.notes.strip(),
    )
    record_audit(request, action="network.topology_node_created", target_type="topology_node", target_id=str(node.id))
    return Status(201, _serialize_topology_node(node))


@network_router.patch("/topology/nodes/{node_id}", response=TopologyNodeOut)
def update_topology_node(
    request: HttpRequest, node_id: str, payload: TopologyNodeUpdateIn
) -> TopologyNodeOut:
    assert_permission(request, "network")
    node = TopologyNode.objects.select_related("router").filter(id=node_id).first()
    if not node:
        raise HttpError(404, "Topology node not found.")

    data = payload.dict(exclude_unset=True)

    if "node_type" in data and data["node_type"] is not None:
        if data["node_type"] not in _VALID_TOPO_TYPES:
            raise HttpError(422, "Invalid node_type.")
        node.node_type = data["node_type"]

    if "status" in data and data["status"] is not None:
        if data["status"] not in _VALID_MANUAL_STATUSES:
            raise HttpError(422, "Status must be 'online' or 'offline'.")
        node.status = data["status"]

    if "parent_id" in data:
        new_parent_id = data["parent_id"]
        if new_parent_id is None or new_parent_id == "":
            node.parent = None
        else:
            if str(new_parent_id) == str(node.id):
                raise HttpError(422, "A router cannot be its own parent.")
            target_parent = TopologyNode.objects.filter(id=new_parent_id).first()
            if not target_parent:
                raise HttpError(404, "Target parent node not found.")
            # Cycle check: walk upward from target_parent to root
            parent_map = {
                str(nid): str(pid) if pid else None
                for nid, pid in TopologyNode.objects.values_list("id", "parent_id")
            }
            cur: str | None = str(target_parent.id)
            seen: set[str] = set()
            while cur:
                if cur == str(node.id):
                    raise HttpError(422, "Cannot move a router under one of its own descendants.")
                if cur in seen:
                    break
                seen.add(cur)
                cur = parent_map.get(cur)
            node.parent = target_parent

    for field in ("name", "ip_address", "link_label", "notes"):
        if field in data and data[field] is not None:
            setattr(node, field, data[field].strip())
    if "sort_order" in data and data["sort_order"] is not None:
        node.sort_order = data["sort_order"]

    node.save()
    return _serialize_topology_node(node)


@network_router.delete("/topology/nodes/{node_id}", response=MessageOut)
def delete_topology_node(request: HttpRequest, node_id: str) -> MessageOut:
    assert_permission(request, "network")
    node = TopologyNode.objects.filter(id=node_id).first()
    if not node:
        raise HttpError(404, "Topology node not found.")
    # Stitch direct children cleanly up to the deleted node's parent
    TopologyNode.objects.filter(parent=node).update(parent=node.parent)
    name = node.name
    node.delete()
    record_audit(request, action="network.topology_node_deleted", target_type="topology_node", target_id=node_id)
    return MessageOut(detail=f"Removed '{name}' from router tree.")
