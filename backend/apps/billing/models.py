"""
Step 3 ISP Billing MVP Models (ALL tenant-scoped with PostgreSQL RLS):
- ServicePlan      : Hotspot, PPPoE & Static IP packages (Popular, TV+Phone Combo, PCQ, QoS)
- FupProfile       : Fair Usage Policy throttle rules (daily / 7d / 30d)
- Customer         : Subscriber directory with encrypted credentials, wallet balance & custom attributes
- BlockedEntity    : Payment-layer MAC & phone blocklist with automatic format normalization
- Subscription     : Active / Expired / Grace / FUP / Roaming prepaid subscriptions
- WalletLedgerEntry: Immutable append-only customer wallet ledger
"""
from __future__ import annotations

import re
from decimal import Decimal
from django.db import models

from apps.iam.models import User
from apps.network.models import BandwidthProfile, IpPool, PcqPool, Router, SyncStatus
from apps.tenancy.models import TenantAwareModel


class ServiceType(models.TextChoices):
    HOTSPOT = "hotspot", "Hotspot"
    PPPOE = "pppoe", "PPPoE"
    STATIC = "static", "Static IP"
    OTHERS = "others", "Others"


class PlanType(models.TextChoices):
    UNLIMITED = "unlimited", "Unlimited"
    LIMITED = "limited", "Limited"


class ValidityUnit(models.TextChoices):
    MINS = "mins", "Minutes"
    HRS = "hrs", "Hours"
    DAYS = "days", "Days"
    MONTHS = "months", "Months"


class ServicePlan(TenantAwareModel):
    name = models.CharField(max_length=120)
    service_type = models.CharField(
        max_length=16, choices=ServiceType.choices, default=ServiceType.HOTSPOT, db_index=True
    )
    plan_type = models.CharField(
        max_length=16, choices=PlanType.choices, default=PlanType.UNLIMITED
    )

    bandwidth = models.ForeignKey(
        BandwidthProfile, on_delete=models.SET_NULL, null=True, blank=True, related_name="plans"
    )
    pcq_pool = models.ForeignKey(
        PcqPool, on_delete=models.SET_NULL, null=True, blank=True, related_name="plans"
    )
    priority_tier = models.PositiveSmallIntegerField(default=8)

    price = models.DecimalField(max_digits=12, decimal_places=2)
    shared_users = models.PositiveSmallIntegerField(default=1)
    time_limit_minutes = models.PositiveIntegerField(null=True, blank=True)
    data_limit_mb = models.PositiveIntegerField(null=True, blank=True)
    validity_value = models.PositiveIntegerField(default=30)
    validity_unit = models.CharField(
        max_length=12, choices=ValidityUnit.choices, default=ValidityUnit.DAYS
    )

    router = models.ForeignKey(Router, on_delete=models.PROTECT, related_name="plans")
    active_pool = models.ForeignKey(
        IpPool, on_delete=models.SET_NULL, null=True, blank=True, related_name="active_for_plans"
    )
    expired_pool = models.ForeignKey(
        IpPool, on_delete=models.SET_NULL, null=True, blank=True, related_name="expired_for_plans"
    )

    # Captive portal & merchandising flags
    is_enabled = models.BooleanField(default=True, db_index=True)
    client_can_purchase = models.BooleanField(default=True)
    is_popular = models.BooleanField(default=False)
    is_tv_phone_combo = models.BooleanField(default=False)
    is_tv_plan = models.BooleanField(default=False)
    hide_from_main_cards = models.BooleanField(default=False)
    sort_order = models.PositiveIntegerField(default=0)
    deleted_at = models.DateTimeField(null=True, blank=True, db_index=True)

    class Meta:
        db_table = "billing_service_plan"
        ordering = ["sort_order", "price", "name"]
        constraints = [
            models.UniqueConstraint(
                fields=["tenant_id", "router", "name"],
                name="uniq_billing_plan_router_name",
            )
        ]
        indexes = [
            models.Index(fields=["tenant_id", "service_type", "is_enabled"], name="idx_bill_plan_type"),
        ]

    def __str__(self) -> str:
        return f"{self.name} ({self.service_type})"


class FupUnit(models.TextChoices):
    MB = "MB", "MB"
    GB = "GB", "GB"
    TB = "TB", "TB"


class FupPeriod(models.TextChoices):
    DAILY = "daily", "Per day (resets midnight)"
    DAYS_7 = "7d", "Per 7 days"
    DAYS_30 = "30d", "Per 30 days"


class FupProfile(TenantAwareModel):
    name = models.CharField(max_length=120)
    router = models.ForeignKey(Router, on_delete=models.CASCADE, related_name="fup_profiles")
    service_type = models.CharField(max_length=16, choices=ServiceType.choices, default=ServiceType.PPPOE)
    target_plan = models.ForeignKey(ServicePlan, on_delete=models.CASCADE, related_name="fup_rules")
    fallback_plan = models.ForeignKey(
        ServicePlan, on_delete=models.PROTECT, related_name="fup_fallback_for"
    )
    data_limit_value = models.PositiveIntegerField()
    data_limit_unit = models.CharField(max_length=4, choices=FupUnit.choices, default=FupUnit.GB)
    limit_period = models.CharField(max_length=12, choices=FupPeriod.choices, default=FupPeriod.DAILY)
    is_active = models.BooleanField(default=True)

    class Meta:
        db_table = "billing_fup_profile"
        ordering = ["name"]


class Customer(TenantAwareModel):
    username = models.CharField(max_length=80)
    full_name = models.CharField(max_length=150)
    phone = models.CharField(max_length=32, blank=True, default="", db_index=True)
    email = models.EmailField(blank=True, default="")

    # Encrypted subscriber passwords (AES-256-GCM per-tenant DEK)
    password_enc = models.TextField(blank=True, default="")
    pppoe_password_enc = models.TextField(blank=True, default="")

    service_type = models.CharField(
        max_length=16, choices=ServiceType.choices, default=ServiceType.HOTSPOT, db_index=True
    )
    router = models.ForeignKey(
        Router, on_delete=models.SET_NULL, null=True, blank=True, related_name="customers"
    )
    sms_group_name = models.CharField(max_length=80, blank=True, default="")

    balance = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0.00"))
    address = models.TextField(blank=True, default="")
    latitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    longitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    ip_address = models.CharField(max_length=64, blank=True, default="")
    mac_address = models.CharField(max_length=32, blank=True, default="")
    custom_attributes_json = models.JSONField(default=dict, blank=True)

    is_active = models.BooleanField(default=True)
    deleted_at = models.DateTimeField(null=True, blank=True, db_index=True)

    class Meta:
        db_table = "billing_customer"
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["tenant_id", "username"],
                name="uniq_billing_customer_tenant_username",
            )
        ]
        indexes = [
            models.Index(fields=["tenant_id", "service_type"], name="idx_bill_cust_type"),
            models.Index(fields=["tenant_id", "phone"], name="idx_bill_cust_phone"),
            models.Index(fields=["tenant_id", "mac_address"], name="idx_bill_cust_mac"),
        ]

    def __str__(self) -> str:
        return f"{self.username} ({self.full_name})"


class BlockType(models.TextChoices):
    MAC = "mac", "Device MAC"
    PHONE = "phone", "Phone Number"


def normalize_mac(raw: str) -> str:
    cleaned = re.sub(r"[^0-9A-Fa-f]", "", raw or "").upper()
    if len(cleaned) != 12:
        raise ValueError("MAC address must contain exactly 12 hex characters.")
    return ":".join(cleaned[i : i + 2] for i in range(0, 12, 2))


def normalize_phone(raw: str) -> str:
    digits = re.sub(r"\D", "", raw or "")
    if len(digits) < 9:
        raise ValueError("Phone number must contain at least 9 digits.")
    # Normalize trailing 9 digits so 0712345678 and 254712345678 match identically
    return digits[-9:]


class BlockedEntity(TenantAwareModel):
    """Payment-layer blocklist for MAC addresses and phone numbers."""

    block_type = models.CharField(max_length=12, choices=BlockType.choices, db_index=True)
    value_normalized = models.CharField(max_length=64)
    display_value = models.CharField(max_length=64)
    name = models.CharField(max_length=120, blank=True, default="")
    reason = models.CharField(max_length=255, blank=True, default="")
    blocked_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True)

    class Meta:
        db_table = "billing_blocked_entity"
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["tenant_id", "block_type", "value_normalized"],
                name="uniq_billing_blocked_entity",
            )
        ]


class SubscriptionStatus(models.TextChoices):
    ACTIVE = "active", "Active"
    GRACE = "grace", "Grace Period"
    EXPIRED = "expired", "Expired"
    SUSPENDED = "suspended", "Suspended"


class PaymentMethod(models.TextChoices):
    MANUAL = "manual", "Manual / Cash"
    BALANCE = "balance", "Customer Balance"
    MPESA = "mpesa", "M-Pesa"
    BANK_STK = "bank_stk", "Bank STK Push"
    VOUCHER = "voucher", "Voucher"
    FAILOVER = "failover", "Failover / Backup"


class Subscription(TenantAwareModel):
    customer = models.ForeignKey(Customer, on_delete=models.CASCADE, related_name="subscriptions")
    plan = models.ForeignKey(ServicePlan, on_delete=models.PROTECT, related_name="subscriptions")
    router = models.ForeignKey(Router, on_delete=models.PROTECT, related_name="subscriptions")
    service_type = models.CharField(max_length=16, choices=ServiceType.choices, db_index=True)

    status = models.CharField(
        max_length=16, choices=SubscriptionStatus.choices, default=SubscriptionStatus.ACTIVE, db_index=True
    )
    payment_method = models.CharField(
        max_length=20, choices=PaymentMethod.choices, default=PaymentMethod.MANUAL
    )
    invoice_no = models.CharField(max_length=48, db_index=True)
    amount_paid = models.DecimalField(max_digits=12, decimal_places=2)

    created_on = models.DateTimeField()
    expires_on = models.DateTimeField(db_index=True)
    original_due_date = models.DateTimeField(null=True, blank=True)
    grace_ends_on = models.DateTimeField(null=True, blank=True)

    # Telemetry & diagnostics (matches all 15 ISP Ledger Prepaid Users columns!)
    is_online = models.BooleanField(default=False, db_index=True)
    last_seen_at = models.DateTimeField(null=True, blank=True)
    daily_data_bytes = models.BigIntegerField(default=0)
    is_roaming = models.BooleanField(default=False)
    fup_triggered = models.BooleanField(default=False)
    fup_source = models.CharField(max_length=16, blank=True, default="")
    was_connected_at_payment = models.BooleanField(default=True)
    reconnection_sms_sent = models.BooleanField(default=False)
    disconnection_reason = models.CharField(max_length=120, blank=True, default="")

    sync_status = models.CharField(
        max_length=16, choices=SyncStatus.choices, default=SyncStatus.PENDING
    )
    last_sync_error = models.CharField(max_length=255, blank=True, default="")

    class Meta:
        db_table = "billing_subscription"
        ordering = ["-created_on"]
        indexes = [
            models.Index(fields=["tenant_id", "status", "expires_on"], name="idx_bill_sub_status_exp"),
            models.Index(fields=["tenant_id", "is_online"], name="idx_bill_sub_online"),
            models.Index(fields=["tenant_id", "router", "status"], name="idx_bill_sub_router"),
        ]


class LedgerEntryType(models.TextChoices):
    DEPOSIT = "deposit", "Deposit"
    DEBIT_ACTIVATION = "debit_activation", "Plan Activation Debit"
    REFUND = "refund", "Refund"
    MANUAL_ADJUSTMENT = "manual_adjustment", "Manual Adjustment"


class WalletLedgerEntry(TenantAwareModel):
    """Immutable append-only financial wallet ledger."""

    customer = models.ForeignKey(Customer, on_delete=models.CASCADE, related_name="wallet_entries")
    entry_type = models.CharField(max_length=24, choices=LedgerEntryType.choices)
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    balance_after = models.DecimalField(max_digits=12, decimal_places=2)
    reference = models.CharField(max_length=64, blank=True, default="")
    note = models.CharField(max_length=255, blank=True, default="")
    actor = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True)

    class Meta:
        db_table = "billing_wallet_ledger"
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["tenant_id", "customer", "-created_at"], name="idx_bill_wallet_cust"),
        ]


class DataUsageDaily(TenantAwareModel):
    """Per-subscriber daily bandwidth accounting rollups (populated by RADIUS/router workers)."""

    usage_date = models.DateField(db_index=True)
    customer = models.ForeignKey(Customer, on_delete=models.CASCADE, related_name="daily_usage")
    router = models.ForeignKey(Router, on_delete=models.SET_NULL, null=True, blank=True, related_name="daily_usage")
    plan = models.ForeignKey(ServicePlan, on_delete=models.SET_NULL, null=True, blank=True, related_name="daily_usage")
    service_type = models.CharField(
        max_length=16, choices=ServiceType.choices, default=ServiceType.HOTSPOT, db_index=True
    )
    upload_bytes = models.BigIntegerField(default=0)
    download_bytes = models.BigIntegerField(default=0)
    total_bytes = models.BigIntegerField(default=0, db_index=True)
    fup_triggered = models.BooleanField(default=False)

    class Meta:
        db_table = "billing_data_usage_daily"
        ordering = ["-usage_date", "-total_bytes"]
        constraints = [
            models.UniqueConstraint(
                fields=["tenant_id", "customer", "usage_date"],
                name="uniq_billing_usage_cust_date",
            )
        ]
        indexes = [
            models.Index(fields=["tenant_id", "usage_date", "-total_bytes"], name="idx_bill_usage_date_tot"),
            models.Index(fields=["tenant_id", "router", "usage_date"], name="idx_bill_usage_rtr_date"),
        ]
