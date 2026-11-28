"""
Step 2 Network Core models (ALL tenant-scoped with PostgreSQL RLS):
- Router (MikroTik / FreeispOS, AES-256-GCM encrypted API & WireGuard keys, cached health telemetry)
- IpPool (Active / Expired PPPoE / Static / Hotspot IP ranges synced asynchronously)
- BandwidthProfile (Download/Upload rates + optional Burst & QoS Priority 1..8)
- PcqPool (Advanced Bandwidth shared PCQ pools for high-density routers)
- RouterBackup (Automated daily backups retaining latest 2 per router)
"""
from __future__ import annotations

from django.db import models
from apps.tenancy.models import TenantAwareModel


class TransportMode(models.TextChoices):
    REST_V7 = "rest_v7", "RouterOS v7 REST API"
    API_LEGACY = "api_legacy", "RouterOS Legacy API (8728)"
    MOCK = "mock", "Simulated Router (Dev/Test)"


class TunnelType(models.TextChoices):
    WIREGUARD = "wireguard", "WireGuard (RouterOS v7+ Recommended)"
    OPENVPN = "openvpn", "OpenVPN (RouterOS v6 Fallback)"
    DIRECT = "direct", "Direct Public IP"


class RouterStatus(models.TextChoices):
    PENDING = "pending", "Pending Setup"
    ONLINE = "online", "Online"
    OFFLINE = "offline", "Offline"
    DEGRADED = "degraded", "Degraded"


class SyncStatus(models.TextChoices):
    PENDING = "pending", "Pending Sync"
    SYNCED = "synced", "Synced"
    FAILED = "failed", "Sync Failed"


class Router(TenantAwareModel):
    name = models.CharField(max_length=120)
    description = models.CharField(max_length=255, blank=True, default="")
    ip_address = models.CharField(max_length=120)
    api_port = models.PositiveIntegerField(default=8728)
    rest_port = models.PositiveIntegerField(default=443)
    transport_mode = models.CharField(
        max_length=20, choices=TransportMode.choices, default=TransportMode.REST_V7
    )
    tunnel_type = models.CharField(
        max_length=20, choices=TunnelType.choices, default=TunnelType.WIREGUARD
    )

    # Encrypted credentials (AES-256-GCM via Tenant DEK — NEVER plaintext!)
    api_username = models.CharField(max_length=80, default="beesync")
    api_password_enc = models.TextField(blank=True, default="")
    api_password_hint = models.CharField(max_length=16, blank=True, default="")

    # WireGuard / OpenVPN tunnel identity
    wg_public_key = models.CharField(max_length=128, blank=True, default="")
    wg_private_key_enc = models.TextField(blank=True, default="")
    wg_assigned_ip = models.GenericIPAddressField(null=True, blank=True)
    ovpn_profile_name = models.CharField(max_length=80, blank=True, default="")

    # Operational switches
    is_enabled = models.BooleanField(default=True, db_index=True)
    premium_edge_enabled = models.BooleanField(default=False)
    hotspot_server_disabled_until = models.DateTimeField(null=True, blank=True)

    # Cached telemetry updated ONLY by background workers (cache-first reads!)
    status = models.CharField(
        max_length=16, choices=RouterStatus.choices, default=RouterStatus.PENDING, db_index=True
    )
    routeros_version = models.CharField(max_length=64, blank=True, default="")
    cpu_load = models.PositiveSmallIntegerField(default=0)
    memory_used_pct = models.PositiveSmallIntegerField(default=0)
    uptime_str = models.CharField(max_length=64, blank=True, default="")
    active_hotspot_count = models.PositiveIntegerField(default=0)
    active_pppoe_count = models.PositiveIntegerField(default=0)
    active_static_count = models.PositiveIntegerField(default=0)
    last_seen_at = models.DateTimeField(null=True, blank=True)
    last_error = models.CharField(max_length=255, blank=True, default="")

    # Soft delete
    deleted_at = models.DateTimeField(null=True, blank=True, db_index=True)

    class Meta:
        db_table = "network_router"
        ordering = ["name"]
        constraints = [
            models.UniqueConstraint(
                fields=["tenant_id", "name"],
                name="uniq_network_router_tenant_name",
            )
        ]
        indexes = [
            models.Index(fields=["tenant_id", "status"], name="idx_net_router_tenant_status"),
            models.Index(fields=["tenant_id", "is_enabled"], name="idx_net_router_tenant_en"),
        ]

    def __str__(self) -> str:
        return f"{self.name} ({self.ip_address})"


class PoolType(models.TextChoices):
    HOTSPOT = "hotspot", "Hotspot Pool"
    PPPOE_ACTIVE = "pppoe_active", "PPPoE Active Pool"
    PPPOE_EXPIRED = "pppoe_expired", "PPPoE Expired Captive Pool"
    STATIC = "static", "Static IP Pool"


class IpPool(TenantAwareModel):
    router = models.ForeignKey(Router, on_delete=models.CASCADE, related_name="ip_pools")
    name = models.CharField(max_length=100)
    range_ip = models.CharField(max_length=160)
    pool_type = models.CharField(
        max_length=20, choices=PoolType.choices, default=PoolType.PPPOE_ACTIVE
    )
    sync_status = models.CharField(
        max_length=16, choices=SyncStatus.choices, default=SyncStatus.PENDING
    )
    last_synced_at = models.DateTimeField(null=True, blank=True)
    last_sync_error = models.CharField(max_length=255, blank=True, default="")

    class Meta:
        db_table = "network_ip_pool"
        ordering = ["name"]
        constraints = [
            models.UniqueConstraint(
                fields=["tenant_id", "router", "name"],
                name="uniq_network_pool_router_name",
            )
        ]
        indexes = [
            models.Index(fields=["tenant_id", "router"], name="idx_net_pool_tenant_router"),
        ]


class RateUnit(models.TextChoices):
    MBPS = "Mbps", "Mbps"
    KBPS = "Kbps", "Kbps"


class BandwidthProfile(TenantAwareModel):
    name = models.CharField(max_length=100)
    rate_download = models.PositiveIntegerField()
    rate_download_unit = models.CharField(
        max_length=8, choices=RateUnit.choices, default=RateUnit.MBPS
    )
    rate_upload = models.PositiveIntegerField()
    rate_upload_unit = models.CharField(
        max_length=8, choices=RateUnit.choices, default=RateUnit.MBPS
    )

    # Optional MikroTik Burst & Priority Tier (1=Highest .. 8=Lowest)
    burst_enabled = models.BooleanField(default=False)
    burst_limit_down = models.CharField(max_length=24, blank=True, default="")
    burst_limit_up = models.CharField(max_length=24, blank=True, default="")
    burst_threshold_down = models.CharField(max_length=24, blank=True, default="")
    burst_threshold_up = models.CharField(max_length=24, blank=True, default="")
    burst_time = models.CharField(max_length=24, blank=True, default="")
    priority = models.PositiveSmallIntegerField(default=8)

    class Meta:
        db_table = "network_bandwidth_profile"
        ordering = ["name"]
        constraints = [
            models.UniqueConstraint(
                fields=["tenant_id", "name"],
                name="uniq_net_bw_tenant_name",
            )
        ]


class PcqPool(TenantAwareModel):
    """Advanced Bandwidth (MikroTik PCQ fair-sharing shared capacity pools)."""

    name = models.CharField(max_length=100)
    shared_download = models.PositiveIntegerField()
    shared_download_unit = models.CharField(
        max_length=8, choices=RateUnit.choices, default=RateUnit.MBPS
    )
    shared_upload = models.PositiveIntegerField()
    shared_upload_unit = models.CharField(
        max_length=8, choices=RateUnit.choices, default=RateUnit.MBPS
    )

    class Meta:
        db_table = "network_pcq_pool"
        ordering = ["name"]
        constraints = [
            models.UniqueConstraint(
                fields=["tenant_id", "name"],
                name="uniq_net_pcq_tenant_name",
            )
        ]


class RouterBackup(TenantAwareModel):
    """Automated daily MikroTik configuration backups (retains 2 most recent per router)."""

    router = models.ForeignKey(Router, on_delete=models.CASCADE, related_name="backups")
    filename = models.CharField(max_length=160)
    backup_type = models.CharField(max_length=16, default="rsc")
    size_bytes = models.PositiveIntegerField(default=0)
    content_preview = models.TextField(blank=True, default="")
    status = models.CharField(
        max_length=16, choices=SyncStatus.choices, default=SyncStatus.PENDING
    )
    error_message = models.CharField(max_length=255, blank=True, default="")

    class Meta:
        db_table = "network_router_backup"
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["tenant_id", "router", "-created_at"], name="idx_net_bkp_router_ts"),
        ]


class TopologyNodeType(models.TextChoices):
    ISP = "isp", "ISP Uplink"
    MIKROTIK = "mikrotik", "MikroTik Router"
    ROUTER = "router", "Sub-Router"
    SWITCH = "switch", "Switch"
    AP = "ap", "Access Point"
    OLT = "olt", "OLT / Fiber"


class TopologyNode(TenantAwareModel):
    """Lightweight family-tree router topology node (optionally linked to a MikroTik Router)."""

    parent = models.ForeignKey(
        "self",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="children",
    )
    router = models.OneToOneField(
        Router,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="topology_node",
    )
    name = models.CharField(max_length=120)
    node_type = models.CharField(
        max_length=16, choices=TopologyNodeType.choices, default=TopologyNodeType.ROUTER
    )
    ip_address = models.CharField(max_length=120, blank=True, default="")
    link_label = models.CharField(max_length=64, blank=True, default="")
    status = models.CharField(max_length=16, default="online")
    sort_order = models.IntegerField(default=0)
    notes = models.CharField(max_length=255, blank=True, default="")

    class Meta:
        db_table = "network_topology_node"
        ordering = ["sort_order", "name"]
        indexes = [
            models.Index(fields=["tenant_id", "parent"], name="idx_net_topo_tenant_parent"),
        ]

    def __str__(self) -> str:
        return self.router.name if self.router_id else self.name
