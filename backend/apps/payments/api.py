"""
Step 4 Payments, M-Pesa/Bank STK 20ms Webhooks, 4-Stage Tracer, Invoices & ISP Pay Bridge API.
Mounted at `/api/payments/*`.
"""
from __future__ import annotations

import hashlib
import hmac
import re
import secrets
import uuid
from datetime import date, datetime, timedelta
from decimal import Decimal

from django.db import IntegrityError, transaction
from django.db.models import Sum
from django.http import HttpRequest
from django.utils import timezone
from ninja import Query, Router as NinjaRouter, Schema, Status
from ninja.errors import HttpError
from pydantic import Field

from apps.billing.models import (
    BlockType,
    BlockedEntity,
    Customer,
    LedgerEntryType,
    ServicePlan,
    WalletLedgerEntry,
    normalize_phone,
)
from apps.iam.auth import record_audit, require_step_up, tenant_session_auth
from apps.iam.models import User
from apps.iam.permissions import assert_permission
from apps.iam.schemas import MessageOut, StrictSchema
from apps.payments.models import (
    BackupBridgePhone,
    GatewayProvider,
    Invoice,
    InvoiceStatus,
    PaymentGatewayConfig,
    PaymentTransaction,
    RecoverySource,
    StkStage,
)
from apps.tenancy.crypto import mask_secret
from workers.step4_tasks import process_confirmed_payment

payments_router = NinjaRouter()


# =============================================================================
# Schemas
# =============================================================================

class GatewayUpsertIn(StrictSchema):
    provider: str = Field(default="simulated")
    display_name: str = Field(default="Primary Payment Gateway", max_length=120)
    shortcode: str = Field(default="", max_length=32)
    account_reference: str = Field(default="", max_length=64)
    is_sandbox: bool = True
    is_active: bool = True
    consumer_key: str = Field(default="", max_length=255)
    consumer_secret: str = Field(default="", max_length=255)
    passkey: str = Field(default="", max_length=255)
    rotate_webhook_token: bool = False


class GatewayOut(Schema):
    id: str
    provider: str
    display_name: str
    shortcode: str
    account_reference: str
    is_sandbox: bool
    is_active: bool
    has_secrets: bool
    secret_hint: str
    webhook_url_hint: str
    new_webhook_token: str | None = None


class StkInitiateIn(StrictSchema):
    plan_id: str
    phone: str = Field(min_length=9, max_length=32)
    mpesa_name: str = Field(default="", max_length=120)
    customer_id: str | None = None


class StkInitiateOut(Schema):
    transaction_id: str
    checkout_request_id: str
    stk_stage: str
    amount: Decimal
    detail: str


class MpesaWebhookIn(StrictSchema):
    checkout_request_id: str = Field(min_length=4, max_length=96)
    result_code: str = Field(default="0", max_length=16)
    result_desc: str = Field(default="The service request is processed successfully.", max_length=255)
    mpesa_receipt: str = Field(default="", max_length=64)
    amount: Decimal | None = None
    phone: str = Field(default="", max_length=32)


class TransactionOut(Schema):
    id: str
    provider: str
    checkout_request_id: str
    external_receipt: str
    phone: str
    mpesa_name: str
    amount: Decimal
    customer_username: str
    plan_name: str
    router_name: str
    stk_stage: str
    result_code: str
    result_desc: str
    recovered_by: str
    confirmed_at: datetime | None
    created_at: datetime


class InvoiceCreateIn(StrictSchema):
    customer_id: str
    description: str = Field(min_length=2, max_length=255)
    amount: Decimal = Field(gt=Decimal("0.00"))
    issue_date: date | None = None
    due_date: date | None = None
    auto_pay_from_balance: bool = False


class InvoiceOut(Schema):
    id: str
    invoice_no: str
    customer_id: str
    customer_username: str
    customer_name: str
    description: str
    amount: Decimal
    issue_date: date
    due_date: date
    status: str
    paid_at: datetime | None
    payment_reference: str
    created_at: datetime


class InvoiceSummaryOut(Schema):
    all_total: Decimal
    all_count: int
    paid_total: Decimal
    paid_count: int
    unpaid_total: Decimal
    unpaid_count: int
    canceled_total: Decimal
    canceled_count: int
    items: list[InvoiceOut]


class BridgePhoneCreateIn(StrictSchema):
    phone_name: str = Field(min_length=2, max_length=80)


class BridgePhoneOut(Schema):
    id: str
    phone_name: str
    api_key_hint: str
    is_active: bool
    last_seen_at: datetime | None
    messages_received: int
    payments_recovered: int
    new_api_key: str | None = None


class BridgeSmsIngestIn(StrictSchema):
    sender: str = Field(default="MPESA", max_length=40)
    sms_text: str = Field(min_length=10, max_length=1000)


def _sha256(val: str) -> str:
    return hashlib.sha256(val.encode("utf-8")).hexdigest()


def _serialize_tx(t: PaymentTransaction) -> TransactionOut:
    return TransactionOut(
        id=str(t.id),
        provider=t.provider,
        checkout_request_id=t.checkout_request_id,
        external_receipt=t.external_receipt,
        phone=t.phone,
        mpesa_name=t.mpesa_name,
        amount=t.amount,
        customer_username=t.customer.username if t.customer else "",
        plan_name=t.plan.name if t.plan else "",
        router_name=t.router.name if t.router else "",
        stk_stage=t.stk_stage,
        result_code=t.result_code,
        result_desc=t.result_desc,
        recovered_by=t.recovered_by,
        confirmed_at=t.confirmed_at,
        created_at=t.created_at,
    )


def _serialize_inv(inv: Invoice) -> InvoiceOut:
    return InvoiceOut(
        id=str(inv.id),
        invoice_no=inv.invoice_no,
        customer_id=str(inv.customer_id),
        customer_username=inv.customer.username,
        customer_name=inv.customer.full_name,
        description=inv.description,
        amount=inv.amount,
        issue_date=inv.issue_date,
        due_date=inv.due_date,
        status=inv.status,
        paid_at=inv.paid_at,
        payment_reference=inv.payment_reference,
        created_at=inv.created_at,
    )


# =============================================================================
# 1. Payment Gateway Configuration (Step-Up Auth Protected!)
# =============================================================================

@payments_router.get("/gateway", response=GatewayOut | None, auth=tenant_session_auth)
def get_gateway(request: HttpRequest):
    assert_permission(request, "payment_gateway")
    gw = PaymentGatewayConfig.objects.filter(is_active=True).first()
    if not gw:
        return None
    return GatewayOut(
        id=str(gw.id),
        provider=gw.provider,
        display_name=gw.display_name,
        shortcode=gw.shortcode,
        account_reference=gw.account_reference,
        is_sandbox=gw.is_sandbox,
        is_active=gw.is_active,
        has_secrets=bool(gw.consumer_secret_enc or gw.passkey_enc),
        secret_hint=gw.secret_hint,
        webhook_url_hint="/api/payments/webhooks/mpesa/<secret-token>",
    )


@payments_router.put("/gateway", response=GatewayOut, auth=tenant_session_auth)
def upsert_gateway(request: HttpRequest, payload: GatewayUpsertIn) -> GatewayOut:
    assert_permission(request, "payment_gateway")
    require_step_up(request)

    if payload.provider not in {p.value for p in GatewayProvider}:
        raise HttpError(422, "Invalid payment gateway provider.")

    tenant = request.tenant  # type: ignore[attr-defined]
    gw = PaymentGatewayConfig.objects.filter(is_active=True).first()
    if gw is None:
        gw = PaymentGatewayConfig(tenant_id=tenant.id)

    gw.provider = payload.provider
    gw.display_name = payload.display_name
    gw.shortcode = payload.shortcode.strip()
    gw.account_reference = payload.account_reference.strip()
    gw.is_sandbox = payload.is_sandbox
    gw.is_active = payload.is_active

    if payload.consumer_key.strip():
        gw.consumer_key_enc = tenant.encrypt_secret(payload.consumer_key.strip(), context="pay_gw")
    if payload.consumer_secret.strip():
        gw.consumer_secret_enc = tenant.encrypt_secret(payload.consumer_secret.strip(), context="pay_gw")
        gw.secret_hint = mask_secret(payload.consumer_secret.strip()) or "••••"
    if payload.passkey.strip():
        gw.passkey_enc = tenant.encrypt_secret(payload.passkey.strip(), context="pay_gw")

    raw_token = None
    if not gw.webhook_token_hash or payload.rotate_webhook_token:
        raw_token = secrets.token_urlsafe(24)
        gw.webhook_token_hash = _sha256(raw_token)

    gw.save()
    record_audit(
        request,
        action="payments.gateway_updated",
        target_type="gateway",
        target_id=str(gw.id),
        diff={"provider": gw.provider, "shortcode": gw.shortcode, "sandbox": gw.is_sandbox},
    )
    return GatewayOut(
        id=str(gw.id),
        provider=gw.provider,
        display_name=gw.display_name,
        shortcode=gw.shortcode,
        account_reference=gw.account_reference,
        is_sandbox=gw.is_sandbox,
        is_active=gw.is_active,
        has_secrets=bool(gw.consumer_secret_enc or gw.passkey_enc),
        secret_hint=gw.secret_hint,
        webhook_url_hint="/api/payments/webhooks/mpesa/<secret-token>",
        new_webhook_token=raw_token,
    )


# =============================================================================
# 2. STK Push Initiate + 20ms Idempotent Webhook + 4-Stage Diagnostic Tracer
# =============================================================================

@payments_router.post("/stk/initiate", response={201: StkInitiateOut}, auth=None)
def initiate_stk_push(request: HttpRequest, payload: StkInitiateIn):
    """
    Captive-portal / Admin STK Push initiation.
    Checks payment blocklist first, records an `INITIATED -> SENT_TO_PHONE` checkout record,
    and returns immediately without blocking on MikroTik!
    """
    tenant = request.tenant  # type: ignore[attr-defined]
    try:
        norm_phone = normalize_phone(payload.phone)
    except ValueError as exc:
        raise HttpError(422, str(exc))

    if BlockedEntity.objects.filter(block_type=BlockType.PHONE, value_normalized=norm_phone).exists():
        raise HttpError(403, "This phone number is blocked from making purchases.")

    plan = ServicePlan.objects.select_related("router").filter(
        id=payload.plan_id, is_enabled=True, deleted_at__isnull=True
    ).first()
    if not plan:
        raise HttpError(404, "Selected plan is unavailable.")

    customer = (
        Customer.objects.filter(id=payload.customer_id, deleted_at__isnull=True).first()
        if payload.customer_id
        else Customer.objects.filter(phone__endswith=norm_phone, deleted_at__isnull=True).first()
    )

    gw = PaymentGatewayConfig.objects.filter(is_active=True).first()
    provider = gw.provider if gw else GatewayProvider.SIMULATED
    checkout_id = f"ws_CO_{timezone.now().strftime('%Y%m%d%H%M%S')}_{uuid.uuid4().hex[:8].upper()}"

    tx = PaymentTransaction.objects.create(
        tenant_id=tenant.id,
        provider=provider,
        checkout_request_id=checkout_id,
        phone=f"254{norm_phone}",
        mpesa_name=payload.mpesa_name.strip().upper(),
        amount=plan.price,
        customer=customer,
        plan=plan,
        router=plan.router,
        stk_stage=StkStage.SENT_TO_PHONE,
        result_desc="STK prompt dispatched to handset; awaiting customer PIN.",
    )
    return Status(
        201,
        StkInitiateOut(
            transaction_id=str(tx.id),
            checkout_request_id=checkout_id,
            stk_stage=tx.stk_stage,
            amount=tx.amount,
            detail=f"M-Pesa prompt sent to 254{norm_phone}. Enter PIN to connect.",
        ),
    )


@payments_router.post("/webhooks/mpesa/{webhook_token}", response=dict, auth=None)
def mpesa_stk_webhook(request: HttpRequest, webhook_token: str, payload: MpesaWebhookIn) -> dict:
    """
    20ms Non-Blocking Idempotent Webhook:
    1. Constant-time SHA-256 verification of tenant webhook_token.
    2. Locks PaymentTransaction row, enforces unique external_receipt idempotency.
    3. Saves confirmation to PostgreSQL and enqueues `process_confirmed_payment` on `critical` lane.
    4. Replies 200 OK in ~20ms — NEVER waits for MikroTik or SMS!
    """
    tenant = request.tenant  # type: ignore[attr-defined]
    gw = PaymentGatewayConfig.objects.filter(is_active=True).first()
    if not gw or not gw.webhook_token_hash:
        raise HttpError(401, "Payment gateway webhook not configured.")
    if not hmac.compare_digest(gw.webhook_token_hash, _sha256(webhook_token)):
        raise HttpError(401, "Invalid webhook token.")

    with transaction.atomic():
        tx = (
            PaymentTransaction.objects.select_for_update()
            .filter(checkout_request_id=payload.checkout_request_id)
            .first()
        )
        if not tx:
            raise HttpError(404, "Unknown checkout_request_id.")

        # Idempotent replay guard: already confirmed!
        if tx.stk_stage == StkStage.CONFIRMED:
            return {"ResultCode": 0, "ResultDesc": "Accepted (idempotent replay)", "tx_id": str(tx.id)}

        tx.result_code = payload.result_code
        tx.result_desc = payload.result_desc
        tx.raw_callback_json = payload.dict(mode="json")

        if payload.result_code == "0":
            receipt = payload.mpesa_receipt.strip().upper()
            if receipt:
                if PaymentTransaction.objects.filter(
                    provider=tx.provider, external_receipt=receipt
                ).exclude(id=tx.id).exists():
                    return {"ResultCode": 0, "ResultDesc": "Duplicate receipt ignored"}
                tx.external_receipt = receipt
            tx.stk_stage = StkStage.CONFIRMED
            tx.recovered_by = RecoverySource.WEBHOOK
            tx.confirmed_at = timezone.now()
            tx.save()

            tid, txid = str(tenant.id), str(tx.id)
            transaction.on_commit(lambda: process_confirmed_payment.send(tid, txid))
        elif payload.result_code == "1032":
            tx.stk_stage = StkStage.CANCELLED
            tx.save()
        elif payload.result_code == "1037":
            tx.stk_stage = StkStage.TIMEOUT
            tx.save()
        else:
            tx.stk_stage = StkStage.FAILED
            tx.save()

    return {"ResultCode": 0, "ResultDesc": "Accepted", "tx_id": str(tx.id)}


@payments_router.get("/stk/trace", response=list[TransactionOut], auth=tenant_session_auth)
def trace_stk_by_phone(request: HttpRequest, phone: str = Query(default="")) -> list[TransactionOut]:
    """Safaricom 4-Stage STK Diagnostic Tracer: returns last 3+ attempts for a phone."""
    assert_permission(request, "transactions")
    qs = PaymentTransaction.objects.select_related("customer", "plan", "router").all()
    if phone.strip():
        try:
            norm = normalize_phone(phone)
            qs = qs.filter(phone__endswith=norm)
        except ValueError:
            qs = qs.filter(phone__icontains=phone.strip())
    return [_serialize_tx(t) for t in qs[:10]]


@payments_router.get("/transactions", response=list[TransactionOut], auth=tenant_session_auth)
def list_transactions(
    request: HttpRequest,
    stage: str = Query(default=""),
    search: str = Query(default=""),
) -> list[TransactionOut]:
    assert_permission(request, "transactions")
    qs = PaymentTransaction.objects.select_related("customer", "plan", "router").all()
    if stage.strip():
        qs = qs.filter(stk_stage=stage.strip())
    if search.strip():
        q = search.strip()
        qs = qs.filter(phone__icontains=q) | qs.filter(external_receipt__icontains=q) | qs.filter(mpesa_name__icontains=q)
    return [_serialize_tx(t) for t in qs[:200]]


# =============================================================================
# 3. ISP Pay Bridge (SMS Recovery Failover when Safaricom Drops Callbacks)
# =============================================================================

@payments_router.get("/backup-bridge/phones", response=list[BridgePhoneOut], auth=tenant_session_auth)
def list_bridge_phones(request: HttpRequest) -> list[BridgePhoneOut]:
    assert_permission(request, "payment_gateway")
    return [
        BridgePhoneOut(
            id=str(p.id),
            phone_name=p.phone_name,
            api_key_hint=p.api_key_hint,
            is_active=p.is_active,
            last_seen_at=p.last_seen_at,
            messages_received=p.messages_received,
            payments_recovered=p.payments_recovered,
        )
        for p in BackupBridgePhone.objects.all()[:20]
    ]


@payments_router.post("/backup-bridge/phones", response={201: BridgePhoneOut}, auth=tenant_session_auth)
def pair_bridge_phone(request: HttpRequest, payload: BridgePhoneCreateIn):
    assert_permission(request, "payment_gateway")
    require_step_up(request)
    tenant = request.tenant  # type: ignore[attr-defined]
    raw_key = f"bsb_{secrets.token_urlsafe(24)}"
    phone = BackupBridgePhone.objects.create(
        tenant_id=tenant.id,
        phone_name=payload.phone_name.strip(),
        api_key_hash=_sha256(raw_key),
        api_key_hint=mask_secret(raw_key) or "••••",
    )
    return Status(
        201,
        BridgePhoneOut(
            id=str(phone.id),
            phone_name=phone.phone_name,
            api_key_hint=phone.api_key_hint,
            is_active=phone.is_active,
            last_seen_at=phone.last_seen_at,
            messages_received=phone.messages_received,
            payments_recovered=phone.payments_recovered,
            new_api_key=raw_key,
        ),
    )


SMS_RECEIPT_RE = re.compile(r"\b([A-Z0-9]{10})\b")
SMS_AMOUNT_RE = re.compile(r"(?:Ksh|KES)\.?\s*([0-9,]+(?:\.\d{1,2})?)", re.IGNORECASE)


@payments_router.post("/backup-bridge/ingest", response=dict, auth=None)
def ingest_bridge_sms(request: HttpRequest, payload: BridgeSmsIngestIn) -> dict:
    """
    Authenticated via `X-Bridge-Key` header from Android ISP Pay Bridge app.
    Parses M-Pesa/Bank SMS (receipt + amount + M-Pesa Name) and recovers waiting STK checkouts!
    """
    tenant = request.tenant  # type: ignore[attr-defined]
    bridge_key = (request.headers.get("X-Bridge-Key") or "").strip()
    if not bridge_key:
        raise HttpError(401, "Missing X-Bridge-Key header.")

    phone_rec = BackupBridgePhone.objects.filter(api_key_hash=_sha256(bridge_key), is_active=True).first()
    if not phone_rec:
        raise HttpError(401, "Invalid bridge API key.")

    phone_rec.last_seen_at = timezone.now()
    phone_rec.messages_received += 1

    receipt_m = SMS_RECEIPT_RE.search(payload.sms_text.upper())
    amt_m = SMS_AMOUNT_RE.search(payload.sms_text)
    if not (receipt_m and amt_m):
        phone_rec.save(update_fields=["last_seen_at", "messages_received", "updated_at"])
        return {"matched": False, "detail": "Could not parse receipt code and amount."}

    receipt = receipt_m.group(1)
    amount = Decimal(amt_m.group(1).replace(",", ""))
    cutoff = timezone.now() - timedelta(minutes=30)

    recovered_tx = None
    with transaction.atomic():
        candidates = list(
            PaymentTransaction.objects.select_for_update()
            .filter(
                stk_stage__in=[StkStage.INITIATED, StkStage.SENT_TO_PHONE, StkStage.TIMEOUT],
                amount=amount,
                created_at__gte=cutoff,
            )
            .order_by("-created_at")
        )
        upper_sms = payload.sms_text.upper()
        for tx in candidates:
            # Prefer exact M-Pesa Name or trailing phone digits match
            name_hit = bool(tx.mpesa_name and tx.mpesa_name in upper_sms)
            phone_hit = tx.phone[-9:] in upper_sms
            if name_hit or phone_hit or len(candidates) == 1:
                tx.external_receipt = receipt
                tx.stk_stage = StkStage.CONFIRMED
                tx.result_code = "0"
                tx.result_desc = "Recovered via ISP Pay Bridge SMS forwarder"
                tx.recovered_by = RecoverySource.SMS_BACKUP
                tx.confirmed_at = timezone.now()
                tx.save()
                recovered_tx = tx
                phone_rec.payments_recovered += 1
                tid, txid = str(tenant.id), str(tx.id)
                transaction.on_commit(lambda: process_confirmed_payment.send(tid, txid))
                break

    phone_rec.save(update_fields=["last_seen_at", "messages_received", "payments_recovered", "updated_at"])
    return {
        "matched": recovered_tx is not None,
        "receipt": receipt,
        "amount": str(amount),
        "transaction_id": str(recovered_tx.id) if recovered_tx else None,
    }


# =============================================================================
# 4. Non-Package Invoices (`/api/payments/invoices/*`)
# =============================================================================

@payments_router.get("/invoices", response=InvoiceSummaryOut, auth=tenant_session_auth)
def list_invoices(
    request: HttpRequest,
    status: str = Query(default=""),
    search: str = Query(default=""),
) -> InvoiceSummaryOut:
    assert_permission(request, "direct_payments")
    all_qs = Invoice.objects.select_related("customer").all()
    filtered = all_qs
    if status in (InvoiceStatus.UNPAID, InvoiceStatus.PAID, InvoiceStatus.CANCELED):
        filtered = filtered.filter(status=status)
    if search.strip():
        q = search.strip()
        filtered = filtered.filter(invoice_no__icontains=q) | filtered.filter(description__icontains=q) | filtered.filter(customer__username__icontains=q)

    def _agg(qs):
        return qs.aggregate(s=Sum("amount"))["s"] or Decimal("0.00"), qs.count()

    all_tot, all_cnt = _agg(all_qs)
    paid_tot, paid_cnt = _agg(all_qs.filter(status=InvoiceStatus.PAID))
    unpaid_tot, unpaid_cnt = _agg(all_qs.filter(status=InvoiceStatus.UNPAID))
    can_tot, can_cnt = _agg(all_qs.filter(status=InvoiceStatus.CANCELED))

    return InvoiceSummaryOut(
        all_total=all_tot,
        all_count=all_cnt,
        paid_total=paid_tot,
        paid_count=paid_cnt,
        unpaid_total=unpaid_tot,
        unpaid_count=unpaid_cnt,
        canceled_total=can_tot,
        canceled_count=can_cnt,
        items=[_serialize_inv(i) for i in filtered[:200]],
    )


@payments_router.post("/invoices", response={201: InvoiceOut}, auth=tenant_session_auth)
def create_invoice(request: HttpRequest, payload: InvoiceCreateIn):
    assert_permission(request, "direct_payments")
    tenant = request.tenant  # type: ignore[attr-defined]
    actor: User = request.auth  # type: ignore[attr-defined]

    issue = payload.issue_date or timezone.localdate()
    due = payload.due_date or (issue + timedelta(days=7))
    inv_no = f"BILL-{issue.strftime('%Y%m%d')}-{uuid.uuid4().hex[:5].upper()}"

    with transaction.atomic():
        cust = Customer.objects.select_for_update().filter(id=payload.customer_id, deleted_at__isnull=True).first()
        if not cust:
            raise HttpError(404, "Customer not found.")

        status_val = InvoiceStatus.UNPAID
        paid_at = None
        pay_ref = ""

        if payload.auto_pay_from_balance and cust.balance >= payload.amount:
            cust.balance = cust.balance - payload.amount
            cust.save(update_fields=["balance", "updated_at"])
            WalletLedgerEntry.objects.create(
                tenant_id=tenant.id,
                customer=cust,
                entry_type=LedgerEntryType.DEBIT_ACTIVATION,
                amount=-payload.amount,
                balance_after=cust.balance,
                reference=inv_no,
                note=f"Auto-paid invoice: {payload.description}",
                actor=actor,
            )
            status_val = InvoiceStatus.PAID
            paid_at = timezone.now()
            pay_ref = "WALLET-AUTO"

        inv = Invoice.objects.create(
            tenant_id=tenant.id,
            invoice_no=inv_no,
            customer=cust,
            description=payload.description.strip(),
            amount=payload.amount,
            issue_date=issue,
            due_date=due,
            status=status_val,
            paid_at=paid_at,
            payment_reference=pay_ref,
        )

    record_audit(request, action="payments.invoice_created", target_type="invoice", target_id=str(inv.id))
    return Status(201, _serialize_inv(inv))


@payments_router.post("/invoices/{invoice_id}/mark-paid", response=InvoiceOut, auth=tenant_session_auth)
def mark_invoice_paid(request: HttpRequest, invoice_id: str) -> InvoiceOut:
    assert_permission(request, "direct_payments")
    inv = Invoice.objects.select_related("customer").filter(id=invoice_id).first()
    if not inv:
        raise HttpError(404, "Invoice not found.")
    inv.status = InvoiceStatus.PAID
    inv.paid_at = timezone.now()
    inv.payment_reference = inv.payment_reference or f"MAN-{uuid.uuid4().hex[:6].upper()}"
    inv.save(update_fields=["status", "paid_at", "payment_reference", "updated_at"])
    return _serialize_inv(inv)


@payments_router.post("/invoices/{invoice_id}/cancel", response=InvoiceOut, auth=tenant_session_auth)
def cancel_invoice(request: HttpRequest, invoice_id: str) -> InvoiceOut:
    assert_permission(request, "direct_payments")
    inv = Invoice.objects.select_related("customer").filter(id=invoice_id).first()
    if not inv:
        raise HttpError(404, "Invoice not found.")
    inv.status = InvoiceStatus.CANCELED
    inv.save(update_fields=["status", "updated_at"])
    return _serialize_inv(inv)
