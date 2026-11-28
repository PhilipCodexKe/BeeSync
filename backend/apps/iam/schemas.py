"""
Strict Pydantic v2 schemas (extra="forbid" on all inputs to prevent mass-assignment).
"""
from __future__ import annotations

from datetime import datetime
from ninja import Schema
from pydantic import ConfigDict, Field


class StrictSchema(Schema):
    model_config = ConfigDict(extra="forbid")


class MessageOut(Schema):
    ok: bool = True
    detail: str


# --- Auth & 2FA ---

class LoginIn(StrictSchema):
    username: str = Field(min_length=1, max_length=80)
    password: str = Field(min_length=1, max_length=128)
    remember_me: bool = False


class TwoFactorVerifyIn(StrictSchema):
    code: str = Field(min_length=6, max_length=8)


class ChangePasswordIn(StrictSchema):
    current_password: str = Field(min_length=1, max_length=128)
    new_password: str = Field(min_length=10, max_length=128)


class StepUpIn(StrictSchema):
    password: str = Field(min_length=1, max_length=128)
    totp_code: str | None = Field(default=None, min_length=6, max_length=8)


class UserProfileOut(Schema):
    id: str
    username: str
    full_name: str
    email: str
    phone: str
    role: str
    role_label: str
    is_active: bool
    is_2fa_enabled: bool
    section_permissions: list[str]
    effective_permissions: list[str]
    default_landing_route: str
    city: str
    sub_district: str
    ward: str
    last_login: datetime | None
    created_at: datetime


class LoginOut(Schema):
    requires_2fa: bool
    user: UserProfileOut | None = None
    detail: str


class TwoFactorSetupOut(Schema):
    secret: str
    provisioning_uri: str


class StepUpOut(Schema):
    ok: bool = True
    valid_until: int


# --- Users & RBAC ---

class UserCreateIn(StrictSchema):
    username: str = Field(min_length=2, max_length=80)
    full_name: str = Field(min_length=2, max_length=150)
    password: str = Field(min_length=10, max_length=128)
    email: str = Field(default="", max_length=254)
    phone: str = Field(default="", max_length=32)
    city: str = Field(default="", max_length=80)
    sub_district: str = Field(default="", max_length=80)
    ward: str = Field(default="", max_length=80)
    role: str = Field(default="report_viewer")
    section_permissions: list[str] = Field(default_factory=list)
    default_landing_route: str = Field(default="", max_length=120)


class UserUpdateIn(StrictSchema):
    full_name: str | None = Field(default=None, min_length=2, max_length=150)
    email: str | None = Field(default=None, max_length=254)
    phone: str | None = Field(default=None, max_length=32)
    city: str | None = Field(default=None, max_length=80)
    sub_district: str | None = Field(default=None, max_length=80)
    ward: str | None = Field(default=None, max_length=80)
    role: str | None = None
    section_permissions: list[str] | None = None
    default_landing_route: str | None = Field(default=None, max_length=120)
    is_active: bool | None = None
    password: str | None = Field(default=None, min_length=10, max_length=128)


class PermissionItemOut(Schema):
    key: str
    label: str
    group: str


class RoleOptionOut(Schema):
    value: str
    label: str
    default_permissions: list[str]


class PermissionCatalogOut(Schema):
    roles: list[RoleOptionOut]
    permissions: list[PermissionItemOut]


# --- Sessions, Audit Logs, Favorites, Recycle Bin ---

class SessionOut(Schema):
    id: str
    session_prefix: str
    username: str
    ip_address: str | None
    user_agent: str
    last_seen_at: datetime
    created_at: datetime
    is_current: bool


class AuditLogOut(Schema):
    id: str
    actor_username: str
    action: str
    target_type: str
    target_id: str
    ip_address: str | None
    request_id: str
    diff: dict
    created_at: datetime


class AuditLogPageOut(Schema):
    items: list[AuditLogOut]
    next_cursor: str | None = None
    total_count: int


class FavoriteIn(StrictSchema):
    route_key: str = Field(min_length=1, max_length=120)
    label: str = Field(min_length=1, max_length=100)


class FavoriteOut(Schema):
    id: str
    route_key: str
    label: str
    sort_order: int


class RecycleBinItemOut(Schema):
    id: str
    entity_type: str
    entity_id: str
    display_name: str
    details: dict
    deleted_by: str
    deleted_at: datetime
