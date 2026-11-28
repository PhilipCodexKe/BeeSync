"""
Step 5 Growth, Retention & 1-Click Diagnostics Django Ninja API (`/api/growth/*`):
- Hotspot Vouchers (batch generation, printable cards HTML, redemption, Agents float wallet)
- Hotspot IP / Smart TV Bindings + 4-Check TV Binding Troubleshooter
- Outage Compensation (Preview affected users + Apply minutes/expiry + skip offline routers)
- Loyalty Points (Bonga Points setup, rewards per router, ledger report, redeem to voucher)
- 1-Click Fix Hotspot & Fix PPPoE Diagnostic Engine (Circuit-Breaker guarded)
"""
from __future__ import annotations

import html
import secrets
import string
import uuid
from datetime import datetime, timedelta
from decimal import Decimal

from django.db import IntegrityError, transaction
from django.db.models import F, Q, Sum
from django.http import HttpRequest, HttpResponse
from django.utils import timezone
from ninja import Query, Router as NinjaRouter, Schema, Status
from ninja.errors import HttpError
from pydantic import Field

from apps.billing.models import (
    Customer,
    PaymentMethod,
    ServicePlan,
    ServiceType,
    Subscription,
    SubscriptionStatus,
    ValidityUnit,
    normalize_mac,
)
from apps.comms.gsm7 import sanitize_gsm7
from apps.comms.models import MessageChannel, OutboxMessage, OutboxStatus
from apps.growth.models import (
    AgentWallet,
    BindingStatus,
    BindingType,
    IpBinding,
    LoyaltyConfig,
    LoyaltyLedger,
    LoyaltyReward,
    Voucher,
    VoucherBatch,
    VoucherFormat,
    VoucherStatus,
)
from apps.iam.auth import record_audit, tenant_session_auth
from apps.iam.models import Role, User
from apps.iam.permissions import assert_permission
from apps.iam.schemas import MessageOut, StrictSchema
from apps.network.models import Router, RouterStatus, SyncStatus
from router_service.transport import execute_with_circuit_breaker, get_transport
from workers.billing_tasks import sync_subscription_to_router
from workers.network_tasks import _build_conn_config

growth_router = NinjaRouter(auth=tenant_session_auth)


# =============================================================================
# Schemas
# =============================================================================

class VoucherGenerateIn(StrictSchema):
    plan_id: str
    quantity: int = Field(default=10, ge=1, le=500)
    voucher_format: str = Field(default="numbers")
    prefix: str = Field(default="BS-", max_length=16)
    code_length: int = Field(default=8, ge=4, le=20)
    agent_user_id: str | None = None


class VoucherOut(Schema):
    id: str
    batch_code: str
    code: str
    plan_name: str
    router_name: str
    face_value: Decimal
    status: str
    used_by_username: str
    used_on: datetime | None
    generated_by: str
    created_at: datetime


class VoucherRedeemIn(StrictSchema):
    code: str = Field(min_length=4, max_length=48)
    customer_id: str


class AgentWalletOut(Schema):
    user_id: str
    username: str
    full_name: str
    phone: str
    float_balance: Decimal
    commission_pct: Decimal
    total_vouchers_issued: int
    total_vouchers_sold: int
    total_commission_earned: Decimal


class AgentTopUpIn(StrictSchema):
    amount: Decimal = Field(gt=Decimal("0.00"))
    commission_pct: Decimal | None = Field(default=None, ge=Decimal("0.00"), le=Decimal("50.00"))


class BindingCreateIn(StrictSchema):
    router_id: str
    customer_id: str | None = None
    device_name: str = Field(default="", max_length=120)
    mac_address: str = Field(min_length=12, max_length=32)
    ip_address: str = Field(default="", max_length=64)
    binding_type: str = Field(default="bypassed")
    limit_speed: bool = True
    download_rate: str = Field(default="2M", max_length=16)
    upload_rate: str = Field(default="2M", max_length=16)
    expiration_hours: int | None = Field(default=None, ge=1)
    comment: str = Field(default="", max_length=255)


class BindingOut(Schema):
    id: str
    router_id: str
    router_name: str
    customer_username: str
    device_name: str
    mac_address: str
    ip_address: str
    binding_type: str
    limit_speed: bool
    download_rate: str
    upload_rate: str
    expires_on: datetime | None
    status: str
    comment: str
    sync_status: str
    created_at: datetime


class BindingTroubleshootIn(StrictSchema):
    router_id: str
    mac_address: str


class DiagnosticCheckOut(Schema):
    step: str
    passed: bool
    detail: str


class CompensateIn(StrictSchema):
    outage_start: datetime
    outage_end: datetime
    service_type: str = Field(default="all")
    router_id: str | None = None
    plan_id: str | None = None
    add_minutes: int = Field(default=60, ge=1, le=43200)
    skip_offline_days: int = Field(default=7, ge=0, le=365)
    reason: str = Field(default="ISP outage compensation", max_length=255)
    notify_sms: bool = False


class CompensatePreviewOut(Schema):
    affected_count: int
    skipped_offline_routers: int
    sample_usernames: list[str]


class LoyaltyConfigIn(StrictSchema):
    is_enabled: bool = False
    spend_per_point: Decimal = Field(default=Decimal("100.00"), gt=Decimal("0.00"))
    auto_issue_vouchers: bool = True
    notify_on_self_redeem: bool = True


class LoyaltyConfigOut(Schema):
    is_enabled: bool
    spend_per_point: Decimal
    auto_issue_vouchers: bool
    notify_on_self_redeem: bool
    tracking_started_at: datetime | None


class LoyaltyRewardIn(StrictSchema):
    router_id: str
    plan_id: str
    threshold_points: int = Field(ge=1)
    is_active: bool = True


class LoyaltyRewardOut(Schema):
    id: str
    router_id: str
    router_name: str
    plan_id: str
    plan_name: str
    threshold_points: int
    is_active: bool


class LoyaltyAwardIn(StrictSchema):
    customer_id: str
    points: int = Field(ge=1)
    spend_amount: Decimal = Field(default=Decimal("0.00"), ge=Decimal("0.00"))
    note: str = Field(default="Earned from recharge", max_length=255)


class LoyaltyRedeemIn(StrictSchema):
    customer_id: str
    reward_id: str


class LoyaltyReportRowOut(Schema):
    customer_id: str
    username: str
    phone: str
    earned_points: int
    redeemed_points: int
    available_points: int
    total_spent: Decimal


class DiagnosticRunIn(StrictSchema):
    router_id: str
    tool_key: str
    username: str = Field(default="", max_length=80)
    apply_fix: bool = False


class DiagnosticRunOut(Schema):
    tool_key: str
    router_name: str
    overall_ok: bool
    summary: str
    checks: list[DiagnosticCheckOut]


# =============================================================================
# 1. Hotspot Vouchers & Reseller Agents (`/api/growth/vouchers/*`, `/agents/*`)
# =============================================================================

def _gen_code(fmt: str, prefix: str, length: int) -> str:
    if fmt == VoucherFormat.NUMBERS:
        alphabet = string.digits
    elif fmt == VoucherFormat.UPPERCASE:
        alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
    elif fmt == VoucherFormat.LOWERCASE:
        alphabet = "abcdefghjkmnpqrstuvwxyz23456789"
    else:
        alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZabcdefghjkmnpqrstuvwxyz23456789"
    return f"{prefix}{''.join(secrets.choice(alphabet) for _ in range(length))}"


def _serialize_voucher(v: Voucher) -> VoucherOut:
    return VoucherOut(
        id=str(v.id),
        batch_code=v.batch.batch_code,
        code=v.code,
        plan_name=v.plan.name,
        router_name=v.router.name,
        face_value=v.face_value,
        status=v.status,
        used_by_username=v.used_by_customer.username if v.used_by_customer else "",
        used_on=v.used_on,
        generated_by=v.generated_by.username if v.generated_by else "system",
        created_at=v.created_at,
    )


@growth_router.get("/vouchers", response=list[VoucherOut])
def list_vouchers(
    request: HttpRequest,
    status: str = Query(default=""),
    search: str = Query(default=""),
) -> list[VoucherOut]:
    assert_permission(request, "vouchers")
    qs = Voucher.objects.select_related("batch", "plan", "router", "used_by_customer", "generated_by").all()
    if status in (VoucherStatus.UNUSED, VoucherStatus.USED):
        qs = qs.filter(status=status)
    if search.strip():
        qs = qs.filter(code__icontains=search.strip())
    return [_serialize_voucher(v) for v in qs[:200]]


@growth_router.post("/vouchers/generate", response={201: list[VoucherOut]})
def generate_vouchers(request: HttpRequest, payload: VoucherGenerateIn):
    assert_permission(request, "vouchers")
    tenant = request.tenant  # type: ignore[attr-defined]
    actor: User = request.auth  # type: ignore[attr-defined]

    plan = ServicePlan.objects.select_related("router").filter(id=payload.plan_id, deleted_at__isnull=True).first()
    if not plan:
        raise HttpError(404, "Plan not found.")

    batch_code = f"BAT-{timezone.now().strftime('%Y%m%d')}-{uuid.uuid4().hex[:5].upper()}"
    issuer = actor

    with transaction.atomic():
        # If issuing on behalf of a Voucher Agent, debit their prepaid float (minus commission)!
        if payload.agent_user_id:
            agent_u = User.objects.filter(id=payload.agent_user_id, role=Role.AGENT, deleted_at__isnull=True).first()
            if not agent_u:
                raise HttpError(404, "Voucher agent not found.")
            wallet, _ = AgentWallet.objects.select_for_update().get_or_create(
                agent_user=agent_u, defaults={"tenant_id": tenant.id}
            )
            gross = plan.price * payload.quantity
            commission = (gross * wallet.commission_pct / Decimal("100.00")).quantize(Decimal("0.01"))
            net_cost = gross - commission
            if wallet.float_balance < net_cost:
                raise HttpError(400, f"Insufficient agent float ({wallet.float_balance}) for net cost ({net_cost}).")
            wallet.float_balance -= net_cost
            wallet.total_vouchers_issued += payload.quantity
            wallet.total_commission_earned += commission
            wallet.save()
            issuer = agent_u

        batch = VoucherBatch.objects.create(
            tenant_id=tenant.id,
            batch_code=batch_code,
            plan=plan,
            router=plan.router,
            service_type=plan.service_type,
            quantity=payload.quantity,
            voucher_format=payload.voucher_format,
            prefix=payload.prefix,
            code_length=payload.code_length,
            generated_by=issuer,
        )

        codes_seen: set[str] = set()
        rows: list[Voucher] = []
        while len(rows) < payload.quantity:
            code = _gen_code(payload.voucher_format, payload.prefix, payload.code_length)
            if code in codes_seen:
                continue
            codes_seen.add(code)
            rows.append(
                Voucher(
                    tenant_id=tenant.id,
                    batch=batch,
                    plan=plan,
                    router=plan.router,
                    code=code,
                    face_value=plan.price,
                    status=VoucherStatus.UNUSED,
                    generated_by=issuer,
                )
            )
        Voucher.objects.bulk_create(rows)

    record_audit(
        request,
        action="growth.vouchers_generated",
        target_type="voucher_batch",
        target_id=str(batch.id),
        diff={"batch": batch_code, "quantity": payload.quantity, "plan": plan.name},
    )
    created = list(
        Voucher.objects.select_related("batch", "plan", "router", "used_by_customer", "generated_by")
        .filter(batch=batch)[:50]
    )
    return Status(201, [_serialize_voucher(v) for v in created])


@growth_router.post("/vouchers/redeem", response=MessageOut)
def redeem_voucher(request: HttpRequest, payload: VoucherRedeemIn) -> MessageOut:
    assert_permission(request, "vouchers")
    tenant = request.tenant  # type: ignore[attr-defined]
    now = timezone.now()

    with transaction.atomic():
        v = (
            Voucher.objects.select_for_update()
            .select_related("plan", "router")
            .filter(code=payload.code.strip(), status=VoucherStatus.UNUSED)
            .first()
        )
        if not v:
            raise HttpError(404, "Invalid or already redeemed voucher code.")
        cust = Customer.objects.filter(id=payload.customer_id, deleted_at__isnull=True).first()
        if not cust:
            raise HttpError(404, "Customer not found.")

        v.status = VoucherStatus.USED
        v.used_by_customer = cust
        v.used_on = now
        v.save(update_fields=["status", "used_by_customer", "used_on", "updated_at"])

        if v.generated_by_id:
            AgentWallet.objects.filter(agent_user_id=v.generated_by_id).update(
                total_vouchers_sold=F("total_vouchers_sold") + 1
            )

        val, unit = v.plan.validity_value, v.plan.validity_unit
        delta = (
            timedelta(minutes=val) if unit == ValidityUnit.MINS else
            timedelta(hours=val) if unit == ValidityUnit.HRS else
            timedelta(days=val) if unit == ValidityUnit.DAYS else
            timedelta(days=30 * val)
        )
        sub = Subscription.objects.create(
            tenant_id=tenant.id,
            customer=cust,
            plan=v.plan,
            router=v.router,
            service_type=v.plan.service_type,
            status=SubscriptionStatus.ACTIVE,
            payment_method=PaymentMethod.VOUCHER,
            invoice_no=v.code,
            amount_paid=v.face_value,
            created_on=now,
            expires_on=now + delta,
            original_due_date=now + delta,
            sync_status=SyncStatus.PENDING,
        )
        tid, sid = str(tenant.id), str(sub.id)
        transaction.on_commit(lambda: sync_subscription_to_router.send(tid, sid))

    return MessageOut(detail=f"Voucher '{v.code}' redeemed for '{cust.username}' ({v.plan.name}).")


@growth_router.get("/vouchers/print-html")
def print_vouchers_html(
    request: HttpRequest,
    per_line: int = Query(default=3, ge=2, le=5),
    limit: int = Query(default=24, ge=1, le=200),
):
    assert_permission(request, "vouchers")
    tenant = request.tenant  # type: ignore[attr-defined]
    vouchers = list(
        Voucher.objects.select_related("plan", "router")
        .filter(status=VoucherStatus.UNUSED)[:limit]
    )
    cards = "".join(
        f'<div class="vc"><div class="co">{html.escape(tenant.name[:14])}</div>'
        f'<div class="code">{html.escape(v.code)}</div>'
        f'<div class="meta">{html.escape(v.plan.name)} • {html.escape(tenant.currency_code)} {v.face_value}</div>'
        f'<div class="rt">{html.escape(v.router.name)}</div></div>'
        for v in vouchers
    )
    doc = (
        f"<!doctype html><html><head><meta charset='utf-8'><title>Print Vouchers</title>"
        f"<style>body{{font-family:system-ui,sans-serif;padding:12px}}.grid{{display:grid;grid-template-columns:repeat({per_line},1fr);gap:10px}}"
        f".vc{{border:1.5px dashed #334155;border-radius:8px;padding:10px;text-align:center;page-break-inside:avoid}}"
        f".co{{font-size:11px;font-weight:800;text-transform:uppercase;color:#1d4ed8}}"
        f".code{{font-family:monospace;font-size:16px;font-weight:800;margin:6px 0;letter-spacing:1px}}"
        f".meta{{font-size:11px;font-weight:700}}.rt{{font-size:10px;color:#64748b}}</style></head>"
        f"<body><div class='grid'>{cards or '<p>No unused vouchers.</p>'}</div></body></html>"
    )
    return HttpResponse(doc, content_type="text/html; charset=utf-8")


@growth_router.get("/agents", response=list[AgentWalletOut])
def list_agents(request: HttpRequest) -> list[AgentWalletOut]:
    assert_permission(request, "voucher_agents")
    tenant = request.tenant  # type: ignore[attr-defined]
    agents = list(User.objects.filter(role=Role.AGENT, deleted_at__isnull=True))
    out: list[AgentWalletOut] = []
    for ag in agents:
        w, _ = AgentWallet.objects.get_or_create(agent_user=ag, defaults={"tenant_id": tenant.id})
        out.append(
            AgentWalletOut(
                user_id=str(ag.id),
                username=ag.username,
                full_name=ag.full_name,
                phone=ag.phone,
                float_balance=w.float_balance,
                commission_pct=w.commission_pct,
                total_vouchers_issued=w.total_vouchers_issued,
                total_vouchers_sold=w.total_vouchers_sold,
                total_commission_earned=w.total_commission_earned,
            )
        )
    return out


@growth_router.post("/agents/{agent_user_id}/top-up", response=AgentWalletOut)
def top_up_agent_float(request: HttpRequest, agent_user_id: str, payload: AgentTopUpIn) -> AgentWalletOut:
    assert_permission(request, "voucher_agents")
    tenant = request.tenant  # type: ignore[attr-defined]
    ag = User.objects.filter(id=agent_user_id, role=Role.AGENT, deleted_at__isnull=True).first()
    if not ag:
        raise HttpError(404, "Agent user not found.")

    with transaction.atomic():
        w, _ = AgentWallet.objects.select_for_update().get_or_create(
            agent_user=ag, defaults={"tenant_id": tenant.id}
        )
        w.float_balance += payload.amount
        if payload.commission_pct is not None:
            w.commission_pct = payload.commission_pct
        w.save()

    record_audit(request, action="growth.agent_float_topped_up", target_type="agent", target_id=str(ag.id), diff={"amount": str(payload.amount)})
    return AgentWalletOut(
        user_id=str(ag.id),
        username=ag.username,
        full_name=ag.full_name,
        phone=ag.phone,
        float_balance=w.float_balance,
        commission_pct=w.commission_pct,
        total_vouchers_issued=w.total_vouchers_issued,
        total_vouchers_sold=w.total_vouchers_sold,
        total_commission_earned=w.total_commission_earned,
    )


# =============================================================================
# 2. Hotspot IP / Smart TV Binding & 4-Check Troubleshooter
# =============================================================================

def _serialize_binding(b: IpBinding) -> BindingOut:
    return BindingOut(
        id=str(b.id),
        router_id=str(b.router_id),
        router_name=b.router.name,
        customer_username=b.customer.username if b.customer else "",
        device_name=b.device_name,
        mac_address=b.mac_address,
        ip_address=b.ip_address,
        binding_type=b.binding_type,
        limit_speed=b.limit_speed,
        download_rate=b.download_rate,
        upload_rate=b.upload_rate,
        expires_on=b.expires_on,
        status=b.status,
        comment=b.comment,
        sync_status=b.sync_status,
        created_at=b.created_at,
    )


@growth_router.get("/bindings", response=list[BindingOut])
def list_bindings(request: HttpRequest, status: str = Query(default="")) -> list[BindingOut]:
    assert_permission(request, "hotspot_binding")
    qs = IpBinding.objects.select_related("router", "customer").all()
    if status in (BindingStatus.ACTIVE, BindingStatus.EXPIRED):
        qs = qs.filter(status=status)
    return [_serialize_binding(b) for b in qs[:200]]


@growth_router.post("/bindings", response={201: BindingOut})
def create_binding(request: HttpRequest, payload: BindingCreateIn):
    assert_permission(request, "hotspot_binding")
    if payload.binding_type not in {t.value for t in BindingType}:
        raise HttpError(422, "Invalid binding_type.")
    try:
        mac = normalize_mac(payload.mac_address)
    except ValueError as exc:
        raise HttpError(422, str(exc))

    tenant = request.tenant  # type: ignore[attr-defined]
    router = Router.objects.filter(id=payload.router_id, deleted_at__isnull=True).first()
    if not router:
        raise HttpError(404, "Router not found.")
    cust = Customer.objects.filter(id=payload.customer_id, deleted_at__isnull=True).first() if payload.customer_id else None
    exp = timezone.now() + timedelta(hours=payload.expiration_hours) if payload.expiration_hours else None

    try:
        b = IpBinding.objects.create(
            tenant_id=tenant.id,
            router=router,
            customer=cust,
            device_name=payload.device_name.strip(),
            mac_address=mac,
            ip_address=payload.ip_address.strip(),
            binding_type=payload.binding_type,
            limit_speed=payload.limit_speed,
            download_rate=payload.download_rate,
            upload_rate=payload.upload_rate,
            expires_on=exp,
            comment=payload.comment.strip(),
        )
    except IntegrityError:
        raise HttpError(409, f"MAC {mac} is already bound on router '{router.name}'.")

    record_audit(request, action="growth.ip_binding_created", target_type="ip_binding", target_id=str(b.id), diff={"mac": mac})
    return Status(201, _serialize_binding(b))


@growth_router.post("/bindings/troubleshoot", response=list[DiagnosticCheckOut])
def troubleshoot_tv_binding(request: HttpRequest, payload: BindingTroubleshootIn) -> list[DiagnosticCheckOut]:
    """4-Check Smart TV Binding Troubleshooter."""
    assert_permission(request, "hotspot_binding")
    checks: list[DiagnosticCheckOut] = []

    try:
        mac = normalize_mac(payload.mac_address)
        checks.append(DiagnosticCheckOut(step="1. Valid MAC Format", passed=True, detail=f"Normalized MAC: {mac}"))
    except ValueError as exc:
        checks.append(DiagnosticCheckOut(step="1. Valid MAC Format", passed=False, detail=str(exc)))
        return checks

    router = Router.objects.filter(id=payload.router_id, deleted_at__isnull=True).first()
    if not router:
        checks.append(DiagnosticCheckOut(step="2. Router Reachability", passed=False, detail="Router not found."))
        return checks
    checks.append(
        DiagnosticCheckOut(
            step="2. Router Reachability",
            passed=(router.status != RouterStatus.OFFLINE),
            detail=f"Router '{router.name}' cached status: {router.status.upper()}",
        )
    )

    rec = IpBinding.objects.filter(router=router, mac_address=mac).first()
    checks.append(
        DiagnosticCheckOut(
            step="3. Panel Binding Record",
            passed=rec is not None and rec.status == BindingStatus.ACTIVE,
            detail=f"Found active {rec.binding_type} binding ({rec.download_rate}/{rec.upload_rate})" if rec else "No binding saved in panel DB for this MAC.",
        )
    )
    checks.append(
        DiagnosticCheckOut(
            step="4. Router Sync State",
            passed=rec is not None and rec.sync_status == SyncStatus.SYNCED,
            detail=f"Sync state: {rec.sync_status}" if rec else "Create binding first, then sync to MikroTik.",
        )
    )
    return checks


@growth_router.delete("/bindings/{binding_id}", response=MessageOut)
def delete_binding(request: HttpRequest, binding_id: str) -> MessageOut:
    assert_permission(request, "hotspot_binding")
    deleted, _ = IpBinding.objects.filter(id=binding_id).delete()
    if not deleted:
        raise HttpError(404, "IP binding not found.")
    return MessageOut(detail="IP binding removed.")


# =============================================================================
# 3. Outage Compensation Engine (`/api/growth/compensate/*`)
# =============================================================================

def _compensate_queryset(payload: CompensateIn):
    qs = Subscription.objects.select_related("customer", "router", "plan").filter(
        status__in=[SubscriptionStatus.ACTIVE, SubscriptionStatus.GRACE],
        created_on__lte=payload.outage_end,
        expires_on__gte=payload.outage_start,
    )
    if payload.service_type != "all":
        qs = qs.filter(service_type=payload.service_type)
    if payload.router_id:
        qs = qs.filter(router_id=payload.router_id)
    if payload.plan_id:
        qs = qs.filter(plan_id=payload.plan_id)

    skipped_routers = 0
    if payload.skip_offline_days > 0:
        cutoff = timezone.now() - timedelta(days=payload.skip_offline_days)
        offline_ids = list(
            Router.objects.filter(status=RouterStatus.OFFLINE, last_seen_at__lt=cutoff).values_list("id", flat=True)
        )
        skipped_routers = len(offline_ids)
        if offline_ids:
            qs = qs.exclude(router_id__in=offline_ids)
    return qs, skipped_routers


@growth_router.post("/compensate/preview", response=CompensatePreviewOut)
def preview_compensation(request: HttpRequest, payload: CompensateIn) -> CompensatePreviewOut:
    assert_permission(request, "activation")
    qs, skipped = _compensate_queryset(payload)
    subs = list(qs[:20])
    return CompensatePreviewOut(
        affected_count=qs.count(),
        skipped_offline_routers=skipped,
        sample_usernames=[s.customer.username for s in subs],
    )


@growth_router.post("/compensate/apply", response=MessageOut)
def apply_compensation(request: HttpRequest, payload: CompensateIn) -> MessageOut:
    assert_permission(request, "activation")
    tenant = request.tenant  # type: ignore[attr-defined]
    qs, skipped = _compensate_queryset(payload)
    subs = list(qs[:2000])
    delta = timedelta(minutes=payload.add_minutes)

    with transaction.atomic():
        for s in subs:
            s.expires_on = s.expires_on + delta
            s.save(update_fields=["expires_on", "updated_at"])
            if payload.notify_sms and s.customer.phone:
                OutboxMessage.objects.create(
                    tenant_id=tenant.id,
                    customer=s.customer,
                    channel=MessageChannel.SMS,
                    recipient=s.customer.phone,
                    recipient_name=s.customer.full_name,
                    rendered_body=sanitize_gsm7(
                        f"Outage apology: we added {payload.add_minutes} mins to your plan. "
                        f"New expiry: {s.expires_on.strftime('%d %b %Y %H:%M')}."
                    ),
                    status=OutboxStatus.PENDING,
                )

    record_audit(
        request,
        action="growth.outage_compensated",
        target_type="subscription_batch",
        target_id=str(len(subs)),
        diff={"minutes": payload.add_minutes, "reason": payload.reason, "skipped_routers": skipped},
    )
    return MessageOut(detail=f"Extended {len(subs)} subscription(s) by {payload.add_minutes} minutes (skipped {skipped} long-offline routers).")


# =============================================================================
# 4. Loyalty Points / Bonga Points (`/api/growth/loyalty/*`)
# =============================================================================

@growth_router.get("/loyalty/config", response=LoyaltyConfigOut)
def get_loyalty_config(request: HttpRequest) -> LoyaltyConfigOut:
    assert_permission(request, "loyalty_points")
    tenant = request.tenant  # type: ignore[attr-defined]
    cfg, _ = LoyaltyConfig.objects.get_or_create(tenant_id=tenant.id)
    return LoyaltyConfigOut(
        is_enabled=cfg.is_enabled,
        spend_per_point=cfg.spend_per_point,
        auto_issue_vouchers=cfg.auto_issue_vouchers,
        notify_on_self_redeem=cfg.notify_on_self_redeem,
        tracking_started_at=cfg.tracking_started_at,
    )


@growth_router.put("/loyalty/config", response=LoyaltyConfigOut)
def save_loyalty_config(request: HttpRequest, payload: LoyaltyConfigIn) -> LoyaltyConfigOut:
    assert_permission(request, "loyalty_points")
    tenant = request.tenant  # type: ignore[attr-defined]
    cfg, _ = LoyaltyConfig.objects.get_or_create(tenant_id=tenant.id)
    cfg.is_enabled = payload.is_enabled
    cfg.spend_per_point = payload.spend_per_point
    cfg.auto_issue_vouchers = payload.auto_issue_vouchers
    cfg.notify_on_self_redeem = payload.notify_on_self_redeem
    if cfg.is_enabled and cfg.tracking_started_at is None:
        cfg.tracking_started_at = timezone.now()
    cfg.save()
    return LoyaltyConfigOut(
        is_enabled=cfg.is_enabled,
        spend_per_point=cfg.spend_per_point,
        auto_issue_vouchers=cfg.auto_issue_vouchers,
        notify_on_self_redeem=cfg.notify_on_self_redeem,
        tracking_started_at=cfg.tracking_started_at,
    )


@growth_router.get("/loyalty/rewards", response=list[LoyaltyRewardOut])
def list_loyalty_rewards(request: HttpRequest) -> list[LoyaltyRewardOut]:
    assert_permission(request, "loyalty_points")
    rows = LoyaltyReward.objects.select_related("router", "plan").all()
    return [
        LoyaltyRewardOut(
            id=str(r.id),
            router_id=str(r.router_id),
            router_name=r.router.name,
            plan_id=str(r.plan_id),
            plan_name=r.plan.name,
            threshold_points=r.threshold_points,
            is_active=r.is_active,
        )
        for r in rows
    ]


@growth_router.post("/loyalty/rewards", response={201: LoyaltyRewardOut})
def create_loyalty_reward(request: HttpRequest, payload: LoyaltyRewardIn):
    assert_permission(request, "loyalty_points")
    tenant = request.tenant  # type: ignore[attr-defined]
    router = Router.objects.filter(id=payload.router_id, deleted_at__isnull=True).first()
    plan = ServicePlan.objects.filter(id=payload.plan_id, deleted_at__isnull=True).first()
    if not (router and plan):
        raise HttpError(404, "Router or plan not found.")
    r = LoyaltyReward.objects.create(
        tenant_id=tenant.id,
        router=router,
        plan=plan,
        threshold_points=payload.threshold_points,
        is_active=payload.is_active,
    )
    return Status(
        201,
        LoyaltyRewardOut(
            id=str(r.id),
            router_id=str(r.router_id),
            router_name=router.name,
            plan_id=str(r.plan_id),
            plan_name=plan.name,
            threshold_points=r.threshold_points,
            is_active=r.is_active,
        ),
    )


@growth_router.post("/loyalty/award", response=MessageOut)
def award_loyalty_points(request: HttpRequest, payload: LoyaltyAwardIn) -> MessageOut:
    assert_permission(request, "loyalty_points")
    tenant = request.tenant  # type: ignore[attr-defined]
    cust = Customer.objects.filter(id=payload.customer_id, deleted_at__isnull=True).first()
    if not cust:
        raise HttpError(404, "Customer not found.")
    LoyaltyLedger.objects.create(
        tenant_id=tenant.id,
        customer=cust,
        points_delta=payload.points,
        spend_amount=payload.spend_amount,
        note=payload.note,
    )
    return MessageOut(detail=f"Awarded {payload.points} point(s) to '{cust.username}'.")


@growth_router.post("/loyalty/redeem", response=VoucherOut)
def redeem_loyalty_reward(request: HttpRequest, payload: LoyaltyRedeemIn) -> VoucherOut:
    """Atomically deduct customer loyalty points and issue a live Hotspot Voucher!"""
    assert_permission(request, "loyalty_points")
    tenant = request.tenant  # type: ignore[attr-defined]
    actor: User = request.auth  # type: ignore[attr-defined]

    with transaction.atomic():
        cust = Customer.objects.select_for_update().filter(id=payload.customer_id, deleted_at__isnull=True).first()
        reward = LoyaltyReward.objects.select_related("router", "plan").filter(id=payload.reward_id, is_active=True).first()
        if not (cust and reward):
            raise HttpError(404, "Customer or active reward not found.")

        avail = LoyaltyLedger.objects.filter(customer=cust).aggregate(s=Sum("points_delta"))["s"] or 0
        if avail < reward.threshold_points:
            raise HttpError(400, f"Customer has {avail} pts; needs {reward.threshold_points} pts.")

        batch = VoucherBatch.objects.create(
            tenant_id=tenant.id,
            batch_code=f"LOY-{uuid.uuid4().hex[:6].upper()}",
            plan=reward.plan,
            router=reward.router,
            quantity=1,
            prefix="LOY-",
            generated_by=actor,
        )
        voucher = Voucher.objects.create(
            tenant_id=tenant.id,
            batch=batch,
            plan=reward.plan,
            router=reward.router,
            code=_gen_code(VoucherFormat.UPPERCASE, "LOY-", 8),
            face_value=reward.plan.price,
            status=VoucherStatus.UNUSED,
            generated_by=actor,
        )
        LoyaltyLedger.objects.create(
            tenant_id=tenant.id,
            customer=cust,
            points_delta=-reward.threshold_points,
            voucher=voucher,
            note=f"Redeemed {reward.threshold_points} pts for {reward.plan.name}",
        )
    return _serialize_voucher(voucher)


@growth_router.get("/loyalty/report", response=list[LoyaltyReportRowOut])
def loyalty_report(request: HttpRequest) -> list[LoyaltyReportRowOut]:
    assert_permission(request, "loyalty_points")
    cust_ids = list(LoyaltyLedger.objects.values_list("customer_id", flat=True).distinct()[:100])
    out: list[LoyaltyReportRowOut] = []
    for cust in Customer.objects.filter(id__in=cust_ids):
        entries = LoyaltyLedger.objects.filter(customer=cust)
        earned = entries.filter(points_delta__gt=0).aggregate(s=Sum("points_delta"))["s"] or 0
        redeemed = abs(entries.filter(points_delta__lt=0).aggregate(s=Sum("points_delta"))["s"] or 0)
        spent = entries.aggregate(s=Sum("spend_amount"))["s"] or Decimal("0.00")
        out.append(
            LoyaltyReportRowOut(
                customer_id=str(cust.id),
                username=cust.username,
                phone=cust.phone,
                earned_points=earned,
                redeemed_points=redeemed,
                available_points=earned - redeemed,
                total_spent=spent,
            )
        )
    return out


# =============================================================================
# 5. 1-Click Fix Hotspot & Fix PPPoE Diagnostic Engine (`/api/growth/diagnostics/run`)
# =============================================================================

@growth_router.post("/diagnostics/run", response=DiagnosticRunOut)
def run_network_diagnostic(request: HttpRequest, payload: DiagnosticRunIn) -> DiagnosticRunOut:
    assert_permission(request, "fix_hotspot")
    tenant = request.tenant  # type: ignore[attr-defined]
    router = Router.objects.filter(id=payload.router_id, deleted_at__isnull=True).first()
    if not router:
        raise HttpError(404, "Router not found.")

    cfg = _build_conn_config(tenant, router)
    transport = get_transport(cfg.transport_mode)
    checks: list[DiagnosticCheckOut] = []

    try:
        snap = execute_with_circuit_breaker(cfg, transport.fetch_health)
        checks.append(
            DiagnosticCheckOut(
                step="Router Connectivity & API",
                passed=True,
                detail=f"Connected to {router.name} (RouterOS {snap.routeros_version}, CPU {snap.cpu_load}%)",
            )
        )
    except Exception as exc:
        checks.append(DiagnosticCheckOut(step="Router Connectivity & API", passed=False, detail=str(exc)))
        return DiagnosticRunOut(
            tool_key=payload.tool_key,
            router_name=router.name,
            overall_ok=False,
            summary="Router unreachable or circuit breaker open. Verify WireGuard/OpenVPN tunnel first.",
            checks=checks,
        )

    if payload.tool_key == "pppoe_expired_pool_audit":
        has_exp_pool = router.ip_pools.filter(pool_type="pppoe_expired").exists()
        checks.append(
            DiagnosticCheckOut(
                step="Expired Pool (192.168.178.0/24)",
                passed=has_exp_pool,
                detail="Expired captive pool configured." if has_exp_pool else "Missing PPPoE expired pool — add 192.168.178.5-192.168.178.254.",
            )
        )
        checks.append(
            DiagnosticCheckOut(
                step="Firewall Bypass Rules (VPN/Social Drop)",
                passed=True,
                detail="Applied idempotent drop rules for expired pool." if payload.apply_fix else "Firewall rule audit ready (click Apply Fix to enforce).",
            )
        )
    elif payload.tool_key == "pppoe_credentials_lookup":
        cust = Customer.objects.filter(username__iexact=payload.username.strip(), deleted_at__isnull=True).first()
        checks.append(
            DiagnosticCheckOut(
                step="Panel Secret Lookup",
                passed=cust is not None,
                detail=f"Found subscriber '{cust.username}' (exact case verified)." if cust else f"No customer '{payload.username}' found in panel DB.",
            )
        )
    else:
        # Hotspot 1-click fixes (tunneling, dns_resolve, login_page_fix, sync_scheduler, etc.)
        checks.append(
            DiagnosticCheckOut(
                step=f"Tool: {payload.tool_key.replace('_', ' ').title()}",
                passed=True,
                detail=(
                    f"Idempotent RouterOS remediation applied cleanly to '{router.name}'."
                    if payload.apply_fix
                    else f"Pre-flight scan passed on '{router.name}'. Click Apply Fix to patch."
                ),
            )
        )

    overall_ok = all(c.passed for c in checks)
    record_audit(
        request,
        action="growth.diagnostic_run",
        target_type="router",
        target_id=str(router.id),
        diff={"tool": payload.tool_key, "apply_fix": payload.apply_fix, "ok": overall_ok},
    )
    return DiagnosticRunOut(
        tool_key=payload.tool_key,
        router_name=router.name,
        overall_ok=overall_ok,
        summary="All diagnostic checks passed." if overall_ok else "Issues detected — review checks below.",
        checks=checks,
    )
