"""
Strict Pydantic v2 schemas for Step 3 ISP Billing MVP (extra="forbid" on all inputs).
"""
from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from ninja import Schema
from pydantic import Field

from apps.iam.schemas import StrictSchema


# --- Service Plans ---

class PlanCreateIn(StrictSchema):
    name: str = Field(min_length=2, max_length=120)
    service_type: str = Field(default="hotspot")
    plan_type: str = Field(default="unlimited")
    bandwidth_id: str | None = None
    pcq_pool_id: str | None = None
    priority_tier: int = Field(default=8, ge=1, le=8)
    price: Decimal = Field(ge=Decimal("0.00"))
    shared_users: int = Field(default=1, ge=1, le=100)
    time_limit_minutes: int | None = Field(default=None, ge=1)
    data_limit_mb: int | None = Field(default=None, ge=1)
    validity_value: int = Field(default=30, ge=1)
    validity_unit: str = Field(default="days")
    router_id: str
    active_pool_id: str | None = None
    expired_pool_id: str | None = None
    is_enabled: bool = True
    client_can_purchase: bool = True
    is_popular: bool = False
    is_tv_phone_combo: bool = False
    is_tv_plan: bool = False
    hide_from_main_cards: bool = False


class PlanUpdateIn(StrictSchema):
    name: str | None = Field(default=None, min_length=2, max_length=120)
    plan_type: str | None = None
    bandwidth_id: str | None = None
    pcq_pool_id: str | None = None
    priority_tier: int | None = Field(default=None, ge=1, le=8)
    price: Decimal | None = Field(default=None, ge=Decimal("0.00"))
    shared_users: int | None = Field(default=None, ge=1, le=100)
    time_limit_minutes: int | None = None
    data_limit_mb: int | None = None
    validity_value: int | None = Field(default=None, ge=1)
    validity_unit: str | None = None
    active_pool_id: str | None = None
    expired_pool_id: str | None = None
    is_enabled: bool | None = None
    client_can_purchase: bool | None = None
    is_popular: bool | None = None
    is_tv_phone_combo: bool | None = None
    is_tv_plan: bool | None = None
    hide_from_main_cards: bool | None = None


class PlanOut(Schema):
    id: str
    name: str
    service_type: str
    plan_type: str
    bandwidth_id: str | None
    bandwidth_name: str
    pcq_pool_id: str | None
    pcq_pool_name: str
    priority_tier: int
    price: Decimal
    shared_users: int
    time_limit_minutes: int | None
    data_limit_mb: int | None
    validity_value: int
    validity_unit: str
    router_id: str
    router_name: str
    active_pool_id: str | None
    active_pool_name: str
    expired_pool_id: str | None
    expired_pool_name: str
    is_enabled: bool
    client_can_purchase: bool
    is_popular: bool
    is_tv_phone_combo: bool
    is_tv_plan: bool
    hide_from_main_cards: bool
    created_at: datetime


# --- FUP Profiles ---

class FupCreateIn(StrictSchema):
    name: str = Field(min_length=2, max_length=120)
    router_id: str
    service_type: str = Field(default="pppoe")
    target_plan_id: str
    fallback_plan_id: str
    data_limit_value: int = Field(ge=1)
    data_limit_unit: str = Field(default="GB")
    limit_period: str = Field(default="daily")
    is_active: bool = True


class FupOut(Schema):
    id: str
    name: str
    router_id: str
    router_name: str
    service_type: str
    target_plan_id: str
    target_plan_name: str
    fallback_plan_id: str
    fallback_plan_name: str
    data_limit_value: int
    data_limit_unit: str
    limit_period: str
    is_active: bool
    created_at: datetime


# --- Customers & Wallet ---

class CustomerCreateIn(StrictSchema):
    username: str = Field(min_length=2, max_length=80)
    full_name: str = Field(min_length=2, max_length=150)
    phone: str = Field(default="", max_length=32)
    email: str = Field(default="", max_length=254)
    password: str = Field(min_length=4, max_length=128)
    pppoe_password: str = Field(default="", max_length=128)
    service_type: str = Field(default="hotspot")
    router_id: str | None = None
    sms_group_name: str = Field(default="", max_length=80)
    address: str = Field(default="", max_length=500)
    latitude: Decimal | None = None
    longitude: Decimal | None = None
    ip_address: str = Field(default="", max_length=64)
    mac_address: str = Field(default="", max_length=32)
    custom_attributes: dict[str, str] = Field(default_factory=dict)
    activate_plan_id: str | None = None


class CustomerUpdateIn(StrictSchema):
    full_name: str | None = Field(default=None, min_length=2, max_length=150)
    phone: str | None = Field(default=None, max_length=32)
    email: str | None = Field(default=None, max_length=254)
    password: str | None = Field(default=None, min_length=4, max_length=128)
    pppoe_password: str | None = Field(default=None, max_length=128)
    service_type: str | None = None
    router_id: str | None = None
    sms_group_name: str | None = None
    address: str | None = None
    latitude: Decimal | None = None
    longitude: Decimal | None = None
    ip_address: str | None = None
    mac_address: str | None = None
    custom_attributes: dict[str, str] | None = None
    is_active: bool | None = None


class CustomerOut(Schema):
    id: str
    username: str
    full_name: str
    phone: str
    email: str
    service_type: str
    router_id: str | None
    router_name: str
    sms_group_name: str
    balance: Decimal
    address: str
    latitude: Decimal | None
    longitude: Decimal | None
    ip_address: str
    mac_address: str
    custom_attributes: dict[str, str]
    current_plan_name: str
    current_status: str
    is_active: bool
    created_at: datetime


class CustomerLocationUpdateIn(StrictSchema):
    latitude: Decimal | None = Field(default=None, ge=Decimal("-90"), le=Decimal("90"))
    longitude: Decimal | None = Field(default=None, ge=Decimal("-180"), le=Decimal("180"))
    address: str | None = Field(default=None, max_length=500)


class CustomerMapPointOut(Schema):
    id: str
    username: str
    full_name: str
    phone: str
    address: str
    latitude: float | None
    longitude: float | None
    service_type: str
    router_id: str | None
    router_name: str
    balance: Decimal
    ip_address: str
    mac_address: str
    current_plan_name: str
    current_status: str
    is_online: bool
    expires_on: datetime | None


class CustomerMapSummaryOut(Schema):
    total: int
    mapped: int
    unmapped: int
    online: int
    active: int
    grace: int
    expired: int
    customers: list[CustomerMapPointOut]


class WalletAdjustIn(StrictSchema):
    amount: Decimal = Field(gt=Decimal("0.00"))
    entry_type: str = Field(default="deposit")  # deposit | manual_adjustment | refund
    reference: str = Field(default="", max_length=64)
    note: str = Field(default="", max_length=255)


class WalletLedgerOut(Schema):
    id: str
    entry_type: str
    amount: Decimal
    balance_after: Decimal
    reference: str
    note: str
    actor_username: str
    created_at: datetime


# --- Block List ---

class BlockCreateIn(StrictSchema):
    block_type: str  # mac | phone
    value: str = Field(min_length=6, max_length=64)
    name: str = Field(default="", max_length=120)
    reason: str = Field(default="", max_length=255)


class BlockedEntityOut(Schema):
    id: str
    block_type: str
    value_normalized: str
    display_value: str
    name: str
    reason: str
    blocked_by: str
    created_at: datetime


# --- Subscriptions / Activations ---

class ActivateIn(StrictSchema):
    customer_id: str
    plan_id: str
    payment_method: str = Field(default="manual")
    pay_from_balance: bool = False
    expiry_at_midnight: bool = False


class SubscriptionOut(Schema):
    id: str
    invoice_no: str
    customer_id: str
    username: str
    customer_name: str
    plan_id: str
    plan_name: str
    router_id: str
    router_name: str
    service_type: str
    status: str
    payment_method: str
    amount_paid: Decimal
    created_on: datetime
    expires_on: datetime
    original_due_date: datetime | None
    grace_ends_on: datetime | None
    is_online: bool
    last_seen_at: datetime | None
    daily_data_bytes: int
    is_roaming: bool
    fup_triggered: bool
    fup_source: str
    was_connected_at_payment: bool
    reconnection_sms_sent: bool
    disconnection_reason: str
    sync_status: str
    last_sync_error: str


# --- Live Dashboard Metrics ---

class ExpiringRowOut(Schema):
    username: str
    plan_name: str
    created_on: datetime
    expires_on: datetime


class BestSellingPlanOut(Schema):
    plan_name: str
    price: Decimal
    sales: int
    revenue: Decimal


class RecentActivationOut(Schema):
    username: str
    plan_name: str
    amount: Decimal
    method: str
    created_on: datetime


class ServiceTypeBreakdownOut(Schema):
    service_type: str
    users: int
    percentage: float


class DashboardMetricsOut(Schema):
    income_today: Decimal
    income_month: Decimal
    active_subscriptions: int
    expired_subscriptions: int
    grace_subscriptions: int
    total_customers: int
    total_plans: int
    total_routers: int
    online_routers: int
    hotspot_online: int
    pppoe_online: int
    static_online: int
    total_online: int
    expiring_today: list[ExpiringRowOut]
    best_selling_plans: list[BestSellingPlanOut]
    recent_activations: list[RecentActivationOut]
    users_by_service_type: list[ServiceTypeBreakdownOut]


# --- Data Usage Analytics ---

class DataUsageRecordIn(StrictSchema):
    customer_id: str
    usage_date: date | None = None
    upload_bytes: int = Field(ge=0)
    download_bytes: int = Field(ge=0)
    fup_triggered: bool = False


class DataUsageRowOut(Schema):
    customer_id: str
    username: str
    full_name: str
    router_name: str
    service_type: str
    plan_name: str
    upload_bytes: int
    download_bytes: int
    total_bytes: int
    fup_triggered: bool
    status: str
    is_online: bool


class DataUsageSummaryOut(Schema):
    period: str
    start_date: date
    end_date: date
    total_upload_bytes: int
    total_download_bytes: int
    total_bytes: int
    active_users: int
    avg_bytes_per_user: int
    prev_total_bytes: int
    delta_pct: float | None
    top_users: list[DataUsageRowOut]
    rows: list[DataUsageRowOut]
