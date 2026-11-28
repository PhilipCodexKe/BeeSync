"""
Step 5 Growth & Retention Models (ALL tenant-scoped with PostgreSQL RLS):
- VoucherBatch, Voucher, AgentWallet : Prepaid hotspot vouchers & reseller float wallets
- IpBinding                          : MikroTik Hotspot MAC/IP bypasses (Smart TVs, IoT)
- LoyaltyConfig, LoyaltyReward, LoyaltyLedger : Bonga Points earning & voucher redemption
"""
from __future__ import annotations

from decimal import Decimal
from django.db import models

from apps.billing.models import Customer, ServicePlan, ServiceType
from apps.iam.models import User
from apps.network.models import Router, SyncStatus
from apps.tenancy.models import TenantAwareModel


class VoucherFormat(models.TextChoices):
    NUMBERS = "numbers", "Numbers Only"
    UPPERCASE = "uppercase", "UPPERCASE"
    LOWERCASE = "lowercase", "lowercase"
    RANDOM = "random", "Mixed RaNdoM"


class VoucherBatch(TenantAwareModel):
    batch_code = models.CharField(max_length=48)
    plan = models.ForeignKey(ServicePlan, on_delete=models.PROTECT, related_name="voucher_batches")
    router = models.ForeignKey(Router, on_delete=models.PROTECT, related_name="voucher_batches")
    service_type = models.CharField(max_length=16, choices=ServiceType.choices, default=ServiceType.HOTSPOT)
    quantity = models.PositiveIntegerField(default=1)
    voucher_format = models.CharField(max_length=16, choices=VoucherFormat.choices, default=VoucherFormat.NUMBERS)
    prefix = models.CharField(max_length=16, blank=True, default="")
    code_length = models.PositiveSmallIntegerField(default=10)
    printed_at = models.DateTimeField(null=True, blank=True)
    generated_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True)

    class Meta:
        db_table = "growth_voucher_batch"
        ordering = ["-created_at"]


class VoucherStatus(models.TextChoices):
    UNUSED = "unused", "Unused"
    USED = "used", "Used"


class Voucher(TenantAwareModel):
    batch = models.ForeignKey(VoucherBatch, on_delete=models.CASCADE, related_name="vouchers")
    plan = models.ForeignKey(ServicePlan, on_delete=models.PROTECT)
    router = models.ForeignKey(Router, on_delete=models.PROTECT)
    code = models.CharField(max_length=48)
    face_value = models.DecimalField(max_digits=12, decimal_places=2)
    status = models.CharField(
        max_length=12, choices=VoucherStatus.choices, default=VoucherStatus.UNUSED, db_index=True
    )
    used_by_customer = models.ForeignKey(Customer, on_delete=models.SET_NULL, null=True, blank=True)
    used_on = models.DateTimeField(null=True, blank=True)
    generated_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True)

    class Meta:
        db_table = "growth_voucher"
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(fields=["tenant_id", "code"], name="uniq_growth_voucher_code"),
        ]
        indexes = [
            models.Index(fields=["tenant_id", "status"], name="idx_growth_voucher_st"),
        ]


class AgentWallet(TenantAwareModel):
    """Prepaid float & commission ledger for Voucher Reseller Agents."""

    agent_user = models.OneToOneField(User, on_delete=models.CASCADE, related_name="agent_wallet")
    float_balance = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0.00"))
    commission_pct = models.DecimalField(max_digits=5, decimal_places=2, default=Decimal("10.00"))
    total_vouchers_issued = models.PositiveIntegerField(default=0)
    total_vouchers_sold = models.PositiveIntegerField(default=0)
    total_commission_earned = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0.00"))

    class Meta:
        db_table = "growth_agent_wallet"


class BindingType(models.TextChoices):
    BYPASSED = "bypassed", "Bypassed (No Login Required)"
    REGULAR = "regular", "Regular (Require Login)"
    BLOCKED = "blocked", "Blocked (No Access)"


class BindingStatus(models.TextChoices):
    ACTIVE = "active", "Active"
    EXPIRED = "expired", "Expired"


class IpBinding(TenantAwareModel):
    router = models.ForeignKey(Router, on_delete=models.CASCADE, related_name="ip_bindings")
    customer = models.ForeignKey(Customer, on_delete=models.SET_NULL, null=True, blank=True)
    device_name = models.CharField(max_length=120, blank=True, default="")
    mac_address = models.CharField(max_length=32, db_index=True)
    ip_address = models.CharField(max_length=64, blank=True, default="")
    binding_type = models.CharField(max_length=16, choices=BindingType.choices, default=BindingType.BYPASSED)
    limit_speed = models.BooleanField(default=True)
    download_rate = models.CharField(max_length=16, default="2M")
    upload_rate = models.CharField(max_length=16, default="2M")
    expires_on = models.DateTimeField(null=True, blank=True)
    status = models.CharField(max_length=12, choices=BindingStatus.choices, default=BindingStatus.ACTIVE, db_index=True)
    comment = models.CharField(max_length=255, blank=True, default="")
    sync_status = models.CharField(max_length=16, choices=SyncStatus.choices, default=SyncStatus.SYNCED)

    class Meta:
        db_table = "growth_ip_binding"
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["tenant_id", "router", "mac_address"],
                name="uniq_growth_binding_router_mac",
            )
        ]


class LoyaltyConfig(TenantAwareModel):
    is_enabled = models.BooleanField(default=False)
    spend_per_point = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal("100.00"))
    auto_issue_vouchers = models.BooleanField(default=True)
    notify_on_self_redeem = models.BooleanField(default=True)
    tracking_started_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "growth_loyalty_config"


class LoyaltyReward(TenantAwareModel):
    router = models.ForeignKey(Router, on_delete=models.CASCADE)
    plan = models.ForeignKey(ServicePlan, on_delete=models.CASCADE)
    threshold_points = models.PositiveIntegerField(default=10)
    is_active = models.BooleanField(default=True)

    class Meta:
        db_table = "growth_loyalty_reward"
        ordering = ["threshold_points"]


class LoyaltyLedger(TenantAwareModel):
    customer = models.ForeignKey(Customer, on_delete=models.CASCADE, related_name="loyalty_entries")
    points_delta = models.IntegerField()  # +earned, -redeemed
    spend_amount = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0.00"))
    voucher = models.ForeignKey(Voucher, on_delete=models.SET_NULL, null=True, blank=True)
    note = models.CharField(max_length=255, blank=True, default="")

    class Meta:
        db_table = "growth_loyalty_ledger"
        ordering = ["-created_at"]
