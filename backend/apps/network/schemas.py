"""
Strict Pydantic v2 schemas for Step 2 Network Core (all inputs inherit extra="forbid").
"""
from __future__ import annotations

from datetime import datetime
import re
from ninja import Schema
from pydantic import Field, field_validator

from apps.iam.schemas import StrictSchema

IP_RANGE_RE = re.compile(
    r"^(\d{1,3}\.){3}\d{1,3}(-(\d{1,3}\.){3}\d{1,3}|/\d{1,2})?$"
)


# --- Routers ---

class RouterCreateIn(StrictSchema):
    name: str = Field(min_length=2, max_length=120)
    description: str = Field(default="", max_length=255)
    ip_address: str = Field(min_length=3, max_length=120)
    api_port: int = Field(default=8728, ge=1, le=65535)
    rest_port: int = Field(default=443, ge=1, le=65535)
    transport_mode: str = Field(default="rest_v7")
    tunnel_type: str = Field(default="wireguard")
    api_username: str = Field(default="beesync", min_length=1, max_length=80)
    api_password: str = Field(min_length=6, max_length=128)
    is_enabled: bool = True


class RouterUpdateIn(StrictSchema):
    name: str | None = Field(default=None, min_length=2, max_length=120)
    description: str | None = Field(default=None, max_length=255)
    ip_address: str | None = Field(default=None, min_length=3, max_length=120)
    api_port: int | None = Field(default=None, ge=1, le=65535)
    rest_port: int | None = Field(default=None, ge=1, le=65535)
    transport_mode: str | None = None
    tunnel_type: str | None = None
    api_username: str | None = Field(default=None, min_length=1, max_length=80)
    api_password: str | None = Field(default=None, min_length=6, max_length=128)
    is_enabled: bool | None = None
    premium_edge_enabled: bool | None = None


class RouterOut(Schema):
    id: str
    name: str
    description: str
    ip_address: str
    api_port: int
    rest_port: int
    transport_mode: str
    tunnel_type: str
    api_username: str
    has_api_password: bool
    api_password_hint: str
    wg_public_key: str
    wg_assigned_ip: str | None
    ovpn_profile_name: str
    is_enabled: bool
    premium_edge_enabled: bool
    status: str
    routeros_version: str
    cpu_load: int
    memory_used_pct: int
    uptime_str: str
    active_hotspot_count: int
    active_pppoe_count: int
    active_static_count: int
    last_seen_at: datetime | None
    last_error: str
    created_at: datetime


class OnboardingScriptOut(Schema):
    router_id: str
    router_name: str
    tunnel_type: str
    wg_public_key: str
    wg_assigned_ip: str | None
    ovpn_profile_name: str
    script_rsc: str


class NetworkSummaryOut(Schema):
    total_routers: int
    online_routers: int
    offline_routers: int
    total_pools: int
    total_bandwidth_profiles: int
    total_pcq_pools: int
    active_hotspot: int
    active_pppoe: int
    active_static: int


# --- IP Pools ---

class IpPoolCreateIn(StrictSchema):
    router_id: str
    name: str = Field(min_length=2, max_length=100)
    range_ip: str = Field(min_length=7, max_length=160)
    pool_type: str = Field(default="pppoe_active")

    @field_validator("range_ip")
    @classmethod
    def validate_range_ip(cls, v: str) -> str:
        parts = [p.strip() for p in v.split(",") if p.strip()]
        if not parts:
            raise ValueError("IP range cannot be empty.")
        for part in parts:
            if not IP_RANGE_RE.match(part):
                raise ValueError(
                    f"Invalid IP range segment '{part}'. Use format '192.168.88.2-192.168.88.254' or CIDR."
                )
        return ",".join(parts)


class IpPoolUpdateIn(StrictSchema):
    name: str | None = Field(default=None, min_length=2, max_length=100)
    range_ip: str | None = Field(default=None, min_length=7, max_length=160)
    pool_type: str | None = None

    @field_validator("range_ip")
    @classmethod
    def validate_range_ip(cls, v: str | None) -> str | None:
        if v is None:
            return v
        parts = [p.strip() for p in v.split(",") if p.strip()]
        for part in parts:
            if not IP_RANGE_RE.match(part):
                raise ValueError(f"Invalid IP range segment '{part}'.")
        return ",".join(parts)


class IpPoolOut(Schema):
    id: str
    router_id: str
    router_name: str
    name: str
    range_ip: str
    pool_type: str
    sync_status: str
    last_synced_at: datetime | None
    last_sync_error: str
    created_at: datetime


# --- Bandwidth Profiles ---

class BandwidthCreateIn(StrictSchema):
    name: str = Field(min_length=2, max_length=100)
    rate_download: int = Field(ge=1, le=100000)
    rate_download_unit: str = Field(default="Mbps")
    rate_upload: int = Field(ge=1, le=100000)
    rate_upload_unit: str = Field(default="Mbps")
    burst_enabled: bool = False
    burst_limit_down: str = Field(default="", max_length=24)
    burst_limit_up: str = Field(default="", max_length=24)
    burst_threshold_down: str = Field(default="", max_length=24)
    burst_threshold_up: str = Field(default="", max_length=24)
    burst_time: str = Field(default="", max_length=24)
    priority: int = Field(default=8, ge=1, le=8)


class BandwidthUpdateIn(StrictSchema):
    name: str | None = Field(default=None, min_length=2, max_length=100)
    rate_download: int | None = Field(default=None, ge=1, le=100000)
    rate_download_unit: str | None = None
    rate_upload: int | None = Field(default=None, ge=1, le=100000)
    rate_upload_unit: str | None = None
    burst_enabled: bool | None = None
    burst_limit_down: str | None = Field(default=None, max_length=24)
    burst_limit_up: str | None = Field(default=None, max_length=24)
    burst_threshold_down: str | None = Field(default=None, max_length=24)
    burst_threshold_up: str | None = Field(default=None, max_length=24)
    burst_time: str | None = Field(default=None, max_length=24)
    priority: int | None = Field(default=None, ge=1, le=8)


class BandwidthOut(Schema):
    id: str
    name: str
    rate_download: int
    rate_download_unit: str
    rate_upload: int
    rate_upload_unit: str
    burst_enabled: bool
    burst_limit_down: str
    burst_limit_up: str
    burst_threshold_down: str
    burst_threshold_up: str
    burst_time: str
    priority: int
    created_at: datetime


# --- PCQ Pools (Advanced Bandwidth) ---

class PcqPoolCreateIn(StrictSchema):
    name: str = Field(min_length=2, max_length=100)
    shared_download: int = Field(ge=1, le=100000)
    shared_download_unit: str = Field(default="Mbps")
    shared_upload: int = Field(ge=1, le=100000)
    shared_upload_unit: str = Field(default="Mbps")


class PcqPoolOut(Schema):
    id: str
    name: str
    shared_download: int
    shared_download_unit: str
    shared_upload: int
    shared_upload_unit: str
    created_at: datetime


# --- Router Backups ---

class RouterBackupOut(Schema):
    id: str
    router_id: str
    router_name: str
    filename: str
    backup_type: str
    size_bytes: int
    status: str
    error_message: str
    content_preview: str
    created_at: datetime


# --- Router Topology Canvas (Family Tree) ---

class TopologyNodeCreateIn(StrictSchema):
    parent_id: str | None = None
    router_id: str | None = None
    name: str = Field(default="", max_length=120)
    node_type: str = Field(default="router")
    ip_address: str = Field(default="", max_length=120)
    link_label: str = Field(default="", max_length=64)
    status: str = Field(default="online")
    sort_order: int = 0
    notes: str = Field(default="", max_length=255)


class TopologyNodeUpdateIn(StrictSchema):
    parent_id: str | None = None
    name: str | None = Field(default=None, min_length=1, max_length=120)
    node_type: str | None = None
    ip_address: str | None = Field(default=None, max_length=120)
    link_label: str | None = Field(default=None, max_length=64)
    status: str | None = None
    sort_order: int | None = None
    notes: str | None = Field(default=None, max_length=255)


class TopologyNodeOut(Schema):
    id: str
    parent_id: str | None
    router_id: str | None
    name: str
    node_type: str
    ip_address: str
    link_label: str
    status: str
    sort_order: int
    notes: str
    is_mikrotik_linked: bool
    routeros_version: str
    cpu_load: int
    memory_used_pct: int
    uptime_str: str
    active_hotspot_count: int
    active_pppoe_count: int
    active_static_count: int


class UnplacedRouterOut(Schema):
    id: str
    name: str
    ip_address: str
    status: str


class TopologyTreeOut(Schema):
    nodes: list[TopologyNodeOut]
    unplaced_routers: list[UnplacedRouterOut]
