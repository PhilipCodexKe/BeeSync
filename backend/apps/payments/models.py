"""
Step 4 Payments & Invoicing Models (ALL tenant-scoped with PostgreSQL RLS):
- PaymentGatewayConfig : Encrypted M-Pesa / Bank STK / UGX Mobile Money credentials (Step-Up gated)
- PaymentTransaction   : Append-only payment ledger + 4-stage STK tracer + DB idempotency constraint
- Invoice              : Non-package billing (installations, routers, relocations) w/ Pay-From-Balance
- BackupBridgePhone    : ISP Pay Bridge Android SMS-forwarding recovery phone registry
"""
from __future__ import annotations

from decimal import Decimal
from django.db import models
from django.utils import timezone

from apps.billing.models import Customer, ServicePlan, Subscription
from apps.network.models import Router
from apps.tenancy.models import TenantAwareModel


class GatewayProvider(models.TextChoices):
    MPESA_PAYBILL = "mpesa_paybill", "M-Pesa Paybill (Daraja STK)"
    MPESA_TILL = "mpesa_till", "M-Pesa Buy Goods Till"
    BANK_STK = "bank_stk", "Bank STK Push (Equity / KCB / Coop)"
    IOTEC_UG = "iotec_ug", "Iotec Mobile Money (UGX)"
    RUKAPAY_UG = "rukapay_ug", "RukaPay Mobile Money (UGX)"
    SIMULATED = "simulated", "Simulated Gateway (Dev/Test)"


class PaymentGatewayConfig(TenantAwareModel):
    provider = models.CharField(
        max_length=24, choices=GatewayProvider.choices, default=GatewayProvider.SIMULATED
    )
    display_name = models.CharField(max_length=120, default="Primary Payment Gateway")
    shortcode = models.CharField(max_length=32, blank=True, default="")
    account_reference = models.CharField(max_length=64, blank=True, default="")
    is_sandbox = models.BooleanField(default=True)
    is_active = models.BooleanField(default=True)

    # AES-256-GCM encrypted secrets (NEVER plaintext, NEVER returned in GET!)
    consumer_key_enc = models.TextField(blank=True, default="")
    consumer_secret_enc = models.TextField(blank=True, default="")
    passkey_enc = models.TextField(blank=True, default="")
    secret_hint = models.CharField(max_length=16, blank=True, default="")

    # SHA-256 hash of webhook token for authenticating Safaricom/Bank callback URLs
    webhook_token_hash = models.CharField(max_length=64, blank=True, default="")

    class Meta:
        db_table = "payments_gateway_config"
        ordering = ["-is_active", "provider"]


class StkStage(models.TextChoices):
    INITIATED = "initiated", "Initiated"
    SENT_TO_PHONE = "sent_to_phone", "Sent to Phone"
    CUSTOMER_PIN = "customer_pin", "Customer PIN"
    CONFIRMED = "confirmed", "Confirmed"
    FAILED = "failed", "Failed"
    CANCELLED = "cancelled", "Cancelled"
    TIMEOUT = "timeout", "Timeout"


class RecoverySource(models.TextChoices):
    WEBHOOK = "webhook", "Direct Webhook"
    STK_SWEEPER = "stk_sweeper", "STK Query Sweeper"
    SMS_BACKUP = "sms_backup", "ISP Pay Bridge (SMS)"
    MANUAL = "manual", "Manual Reconciliation"


class PaymentTransaction(TenantAwareModel):
    """
    Append-only payment ledger & 4-stage Safaricom STK diagnostic tracer.
    Unique constraint on (tenant_id, provider, external_receipt) when non-empty
    physically guarantees duplicate webhooks can NEVER double-credit a customer!
    """

    provider = models.CharField(max_length=24, choices=GatewayProvider.choices, default=GatewayProvider.MPESA_PAYBILL)
    checkout_request_id = models.CharField(max_length=96, db_index=True)
    external_receipt = models.CharField(max_length=64, blank=True, default="", db_index=True)
    phone = models.CharField(max_length=32, db_index=True)
    mpesa_name = models.CharField(max_length=120, blank=True, default="")
    amount = models.DecimalField(max_digits=12, decimal_places=2)

    customer = models.ForeignKey(Customer, on_delete=models.SET_NULL, null=True, blank=True, related_name="payments")
    plan = models.ForeignKey(ServicePlan, on_delete=models.SET_NULL, null=True, blank=True)
    router = models.ForeignKey(Router, on_delete=models.SET_NULL, null=True, blank=True)
    subscription = models.ForeignKey(Subscription, on_delete=models.SET_NULL, null=True, blank=True)

    stk_stage = models.CharField(max_length=20, choices=StkStage.choices, default=StkStage.INITIATED, db_index=True)
    result_code = models.CharField(max_length=16, blank=True, default="")
    result_desc = models.CharField(max_length=255, blank=True, default="")
    recovered_by = models.CharField(max_length=20, choices=RecoverySource.choices, default=RecoverySource.WEBHOOK)
    raw_callback_json = models.JSONField(default=dict, blank=True)
    confirmed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "payments_transaction"
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["tenant_id", "checkout_request_id"],
                name="uniq_pay_tx_tenant_checkout",
            ),
            models.UniqueConstraint(
                fields=["tenant_id", "provider", "external_receipt"],
                condition=~models.Q(external_receipt=""),
                name="uniq_pay_tx_tenant_receipt",
            ),
        ]
        indexes = [
            models.Index(fields=["tenant_id", "phone", "-created_at"], name="idx_pay_tx_phone"),
            models.Index(fields=["tenant_id", "stk_stage"], name="idx_pay_tx_stage"),
        ]


class InvoiceStatus(models.TextChoices):
    UNPAID = "unpaid", "Unpaid"
    PAID = "paid", "Paid"
    CANCELED = "canceled", "Canceled"


class Invoice(TenantAwareModel):
    """Non-package billing: installations, routers, relocations, custom charges."""

    invoice_no = models.CharField(max_length=48)
    customer = models.ForeignKey(Customer, on_delete=models.PROTECT, related_name="invoices")
    description = models.CharField(max_length=255)
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    issue_date = models.DateField(default=timezone.localdate)
    due_date = models.DateField()
    status = models.CharField(
        max_length=16, choices=InvoiceStatus.choices, default=InvoiceStatus.UNPAID, db_index=True
    )
    paid_at = models.DateTimeField(null=True, blank=True)
    payment_reference = models.CharField(max_length=80, blank=True, default="")

    class Meta:
        db_table = "payments_invoice"
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(fields=["tenant_id", "invoice_no"], name="uniq_pay_inv_no"),
        ]


class BackupBridgePhone(TenantAwareModel):
    """Android phone paired via ISP Pay Bridge to forward bank/till SMS when callbacks drop."""

    phone_name = models.CharField(max_length=80)
    api_key_hash = models.CharField(max_length=64, unique=True)
    api_key_hint = models.CharField(max_length=16, default="••••")
    is_active = models.BooleanField(default=True)
    last_seen_at = models.DateTimeField(null=True, blank=True)
    messages_received = models.PositiveIntegerField(default=0)
    payments_recovered = models.PositiveIntegerField(default=0)

    class Meta:
        db_table = "payments_backup_bridge_phone"
        ordering = ["-created_at"]
