"""
Step 3 Hardened Billing Django Ninja API (`/api/billing/*`):
- Service Plans (Hotspot / PPPoE / Static) + FUP Profiles
- Customers (with AES-256-GCM passwords, custom attributes, atomic Wallet Ledger, CSV export)
- Payment-Layer Block List (normalized MAC & Phone)
- Prepaid Activations (atomic wallet debit, blocklist enforcement, Grace Period preservation, critical-queue router sync)
- Live Dashboard Metrics (cache-first DB aggregator — zero router blocking!)
"""
from __future__ import annotations

import csv
import io
import uuid
from datetime import date, timedelta
from decimal import Decimal

from django.db import IntegrityError, transaction
from django.db.models import Count, Q, Sum
from django.http import HttpRequest, HttpResponse
from django.utils import timezone
from ninja import Query, Router as NinjaRouter, Status
from ninja.errors import HttpError

from apps.billing.models import (
    BlockType,
    BlockedEntity,
    Customer,
    DataUsageDaily,
    FupPeriod,
    FupProfile,
    FupUnit,
    LedgerEntryType,
    PaymentMethod,
    PlanType,
    ServicePlan,
    ServiceType,
    Subscription,
    SubscriptionStatus,
    ValidityUnit,
    WalletLedgerEntry,
    normalize_mac,
    normalize_phone,
)
from apps.billing.schemas import (
    ActivateIn,
    BestSellingPlanOut,
    BlockCreateIn,
    BlockedEntityOut,
    CustomerCreateIn,
    CustomerLocationUpdateIn,
    CustomerMapPointOut,
    CustomerMapSummaryOut,
    CustomerOut,
    CustomerUpdateIn,
    DashboardMetricsOut,
    DataUsageRecordIn,
    DataUsageRowOut,
    DataUsageSummaryOut,
    ExpiringRowOut,
    FupCreateIn,
    FupOut,
    PlanCreateIn,
    PlanOut,
    PlanUpdateIn,
    RecentActivationOut,
    ServiceTypeBreakdownOut,
    SubscriptionOut,
    WalletAdjustIn,
    WalletLedgerOut,
)
from apps.iam.auth import record_audit, tenant_session_auth
from apps.iam.models import RecycleBinItem, User
from apps.iam.permissions import assert_permission
from apps.iam.schemas import MessageOut
from apps.network.models import BandwidthProfile, IpPool, PcqPool, Router, RouterStatus, SyncStatus
from workers.billing_tasks import sweep_expired_subscriptions, sync_subscription_to_router

billing_router = NinjaRouter(auth=tenant_session_auth)


def _compute_expiry(start, value: int, unit: str, expiry_at_midnight: bool = False):
    if unit == ValidityUnit.MINS:
        end = start + timedelta(minutes=value)
    elif unit == ValidityUnit.HRS:
        end = start + timedelta(hours=value)
    elif unit == ValidityUnit.DAYS:
        end = start + timedelta(days=value)
    else:  # months
        end = start + timedelta(days=30 * value)
    if expiry_at_midnight:
        end = end.replace(hour=23, minute=59, second=59, microsecond=0)
    return end


def _assert_not_blocked(customer: Customer) -> None:
    """Enforce payment-layer MAC & phone blocklist before allowing activation."""
    if customer.mac_address:
        try:
            norm_mac = normalize_mac(customer.mac_address)
            if BlockedEntity.objects.filter(block_type=BlockType.MAC, value_normalized=norm_mac).exists():
                raise HttpError(403, f"Device MAC {norm_mac} is on the payment blocklist.")
        except ValueError:
            pass
    if customer.phone:
        try:
            norm_phone = normalize_phone(customer.phone)
            if BlockedEntity.objects.filter(block_type=BlockType.PHONE, value_normalized=norm_phone).exists():
                raise HttpError(403, f"Phone number ending in {norm_phone} is on the payment blocklist.")
        except ValueError:
            pass


def _serialize_plan(p: ServicePlan) -> PlanOut:
    return PlanOut(
        id=str(p.id),
        name=p.name,
        service_type=p.service_type,
        plan_type=p.plan_type,
        bandwidth_id=str(p.bandwidth_id) if p.bandwidth_id else None,
        bandwidth_name=p.bandwidth.name if p.bandwidth else "",
        pcq_pool_id=str(p.pcq_pool_id) if p.pcq_pool_id else None,
        pcq_pool_name=p.pcq_pool.name if p.pcq_pool else "",
        priority_tier=p.priority_tier,
        price=p.price,
        shared_users=p.shared_users,
        time_limit_minutes=p.time_limit_minutes,
        data_limit_mb=p.data_limit_mb,
        validity_value=p.validity_value,
        validity_unit=p.validity_unit,
        router_id=str(p.router_id),
        router_name=p.router.name,
        active_pool_id=str(p.active_pool_id) if p.active_pool_id else None,
        active_pool_name=p.active_pool.name if p.active_pool else "",
        expired_pool_id=str(p.expired_pool_id) if p.expired_pool_id else None,
        expired_pool_name=p.expired_pool.name if p.expired_pool else "",
        is_enabled=p.is_enabled,
        client_can_purchase=p.client_can_purchase,
        is_popular=p.is_popular,
        is_tv_phone_combo=p.is_tv_phone_combo,
        is_tv_plan=p.is_tv_plan,
        hide_from_main_cards=p.hide_from_main_cards,
        created_at=p.created_at,
    )


def _serialize_customer(c: Customer, latest_sub: Subscription | None = None) -> CustomerOut:
    return CustomerOut(
        id=str(c.id),
        username=c.username,
        full_name=c.full_name,
        phone=c.phone,
        email=c.email,
        service_type=c.service_type,
        router_id=str(c.router_id) if c.router_id else None,
        router_name=c.router.name if c.router else "",
        sms_group_name=c.sms_group_name,
        balance=c.balance,
        address=c.address,
        latitude=c.latitude,
        longitude=c.longitude,
        ip_address=c.ip_address,
        mac_address=c.mac_address,
        custom_attributes=c.custom_attributes_json or {},
        current_plan_name=latest_sub.plan.name if latest_sub else "",
        current_status=latest_sub.status if latest_sub else "new",
        is_active=c.is_active,
        created_at=c.created_at,
    )


def _serialize_sub(s: Subscription) -> SubscriptionOut:
    return SubscriptionOut(
        id=str(s.id),
        invoice_no=s.invoice_no,
        customer_id=str(s.customer_id),
        username=s.customer.username,
        customer_name=s.customer.full_name,
        plan_id=str(s.plan_id),
        plan_name=s.plan.name,
        router_id=str(s.router_id),
        router_name=s.router.name,
        service_type=s.service_type,
        status=s.status,
        payment_method=s.payment_method,
        amount_paid=s.amount_paid,
        created_on=s.created_on,
        expires_on=s.expires_on,
        original_due_date=s.original_due_date,
        grace_ends_on=s.grace_ends_on,
        is_online=s.is_online,
        last_seen_at=s.last_seen_at,
        daily_data_bytes=s.daily_data_bytes,
        is_roaming=s.is_roaming,
        fup_triggered=s.fup_triggered,
        fup_source=s.fup_source,
        was_connected_at_payment=s.was_connected_at_payment,
        reconnection_sms_sent=s.reconnection_sms_sent,
        disconnection_reason=s.disconnection_reason,
        sync_status=s.sync_status,
        last_sync_error=s.last_sync_error,
    )


def _create_activation_internal(
    *,
    request: HttpRequest,
    customer: Customer,
    plan: ServicePlan,
    payment_method: str,
    pay_from_balance: bool,
    expiry_at_midnight: bool,
) -> Subscription:
    tenant = request.tenant  # type: ignore[attr-defined]
    actor: User | None = getattr(request, "auth", None)
    _assert_not_blocked(customer)

    if not plan.is_enabled or plan.deleted_at is not None:
        raise HttpError(400, "Selected plan is disabled.")

    now = timezone.now()
    invoice_no = f"INV-{now.strftime('%Y%m%d')}-{uuid.uuid4().hex[:6].upper()}"

    with transaction.atomic():
        locked_cust = Customer.objects.select_for_update().get(id=customer.id)

        if pay_from_balance:
            if locked_cust.balance < plan.price:
                raise HttpError(
                    400,
                    f"Insufficient customer balance ({locked_cust.balance}) for plan price ({plan.price}).",
                )
            locked_cust.balance = locked_cust.balance - plan.price
            locked_cust.save(update_fields=["balance", "updated_at"])
            WalletLedgerEntry.objects.create(
                tenant_id=tenant.id,
                customer=locked_cust,
                entry_type=LedgerEntryType.DEBIT_ACTIVATION,
                amount=-plan.price,
                balance_after=locked_cust.balance,
                reference=invoice_no,
                note=f"Activated plan '{plan.name}'",
                actor=actor,
            )
            payment_method = PaymentMethod.BALANCE

        # Preserve billing anchor if renewing inside Grace Period!
        prev_grace = (
            Subscription.objects.filter(customer=locked_cust, status=SubscriptionStatus.GRACE)
            .order_by("-created_on")
            .first()
        )
        anchor = prev_grace.original_due_date if (prev_grace and prev_grace.original_due_date) else now
        expires_on = _compute_expiry(anchor, plan.validity_value, plan.validity_unit, expiry_at_midnight)

        # Mark any previous active/grace subscriptions for this customer superseded/expired
        Subscription.objects.filter(
            customer=locked_cust, status__in=[SubscriptionStatus.ACTIVE, SubscriptionStatus.GRACE]
        ).update(status=SubscriptionStatus.EXPIRED, updated_at=now)

        sub = Subscription.objects.create(
            tenant_id=tenant.id,
            customer=locked_cust,
            plan=plan,
            router=plan.router,
            service_type=plan.service_type,
            status=SubscriptionStatus.ACTIVE,
            payment_method=payment_method,
            invoice_no=invoice_no,
            amount_paid=plan.price,
            created_on=now,
            expires_on=expires_on,
            original_due_date=expires_on,
            sync_status=SyncStatus.PENDING,
        )

        tid, sid = str(tenant.id), str(sub.id)
        transaction.on_commit(lambda: sync_subscription_to_router.send(tid, sid))

    record_audit(
        request,
        action="billing.subscription_activated",
        target_type="subscription",
        target_id=str(sub.id),
        diff={"username": customer.username, "plan": plan.name, "amount": str(plan.price), "method": payment_method},
    )
    return sub


# =============================================================================
# Service Plans & FUP (`/api/billing/plans/*`, `/fup-profiles/*`)
# =============================================================================

@billing_router.get("/plans", response=list[PlanOut])
def list_plans(
    request: HttpRequest,
    service_type: str = Query(default=""),
    router_id: str = Query(default=""),
    search: str = Query(default=""),
) -> list[PlanOut]:
    assert_permission(request, "plans")
    qs = ServicePlan.objects.select_related(
        "router", "bandwidth", "pcq_pool", "active_pool", "expired_pool"
    ).filter(deleted_at__isnull=True)
    if service_type.strip():
        qs = qs.filter(service_type=service_type.strip())
    if router_id.strip():
        qs = qs.filter(router_id=router_id.strip())
    if search.strip():
        qs = qs.filter(name__icontains=search.strip())
    return [_serialize_plan(p) for p in qs[:200]]


@billing_router.post("/plans", response={201: PlanOut})
def create_plan(request: HttpRequest, payload: PlanCreateIn):
    assert_permission(request, "plans")
    if payload.service_type not in {ServiceType.HOTSPOT, ServiceType.PPPOE, ServiceType.STATIC}:
        raise HttpError(422, "service_type must be hotspot, pppoe, or static.")
    if payload.plan_type not in {t.value for t in PlanType}:
        raise HttpError(422, "Invalid plan_type.")
    if payload.validity_unit not in {u.value for u in ValidityUnit}:
        raise HttpError(422, "Invalid validity_unit.")

    tenant = request.tenant  # type: ignore[attr-defined]
    router = Router.objects.filter(id=payload.router_id, deleted_at__isnull=True).first()
    if not router:
        raise HttpError(404, "Target router not found.")

    bw = BandwidthProfile.objects.filter(id=payload.bandwidth_id).first() if payload.bandwidth_id else None
    pcq = PcqPool.objects.filter(id=payload.pcq_pool_id).first() if payload.pcq_pool_id else None
    active_pool = IpPool.objects.filter(id=payload.active_pool_id).first() if payload.active_pool_id else None
    expired_pool = IpPool.objects.filter(id=payload.expired_pool_id).first() if payload.expired_pool_id else None

    try:
        plan = ServicePlan.objects.create(
            tenant_id=tenant.id,
            name=payload.name.strip(),
            service_type=payload.service_type,
            plan_type=payload.plan_type,
            bandwidth=bw,
            pcq_pool=pcq,
            priority_tier=payload.priority_tier,
            price=payload.price,
            shared_users=payload.shared_users,
            time_limit_minutes=payload.time_limit_minutes,
            data_limit_mb=payload.data_limit_mb,
            validity_value=payload.validity_value,
            validity_unit=payload.validity_unit,
            router=router,
            active_pool=active_pool,
            expired_pool=expired_pool,
            is_enabled=payload.is_enabled,
            client_can_purchase=payload.client_can_purchase,
            is_popular=payload.is_popular,
            is_tv_phone_combo=payload.is_tv_phone_combo,
            is_tv_plan=payload.is_tv_plan,
            hide_from_main_cards=payload.hide_from_main_cards,
        )
    except IntegrityError:
        raise HttpError(409, f"Plan '{payload.name}' already exists on router '{router.name}'.")

    record_audit(request, action="billing.plan_created", target_type="plan", target_id=str(plan.id), diff={"name": plan.name})
    return Status(201, _serialize_plan(plan))


@billing_router.patch("/plans/{plan_id}", response=PlanOut)
def update_plan(request: HttpRequest, plan_id: str, payload: PlanUpdateIn) -> PlanOut:
    assert_permission(request, "plans")
    plan = ServicePlan.objects.select_related(
        "router", "bandwidth", "pcq_pool", "active_pool", "expired_pool"
    ).filter(id=plan_id, deleted_at__isnull=True).first()
    if not plan:
        raise HttpError(404, "Plan not found.")

    data = payload.dict(exclude_unset=True)
    for fk_field, model in (
        ("bandwidth_id", BandwidthProfile),
        ("pcq_pool_id", PcqPool),
        ("active_pool_id", IpPool),
        ("expired_pool_id", IpPool),
    ):
        if fk_field in data:
            val = data.pop(fk_field)
            setattr(plan, fk_field[:-3], model.objects.filter(id=val).first() if val else None)

    for k, v in data.items():
        if v is not None:
            setattr(plan, k, v)
    plan.save()
    return _serialize_plan(plan)


@billing_router.delete("/plans/{plan_id}", response=MessageOut)
def delete_plan(request: HttpRequest, plan_id: str) -> MessageOut:
    assert_permission(request, "plans")
    actor: User = request.auth  # type: ignore[attr-defined]
    plan = ServicePlan.objects.filter(id=plan_id, deleted_at__isnull=True).first()
    if not plan:
        raise HttpError(404, "Plan not found.")
    plan.is_enabled = False
    plan.deleted_at = timezone.now()
    plan.save(update_fields=["is_enabled", "deleted_at", "updated_at"])

    RecycleBinItem.objects.create(
        tenant_id=actor.tenant_id,
        entity_type="plan",
        entity_id=str(plan.id),
        display_name=f"{plan.name} ({plan.service_type})",
        details_json={"price": str(plan.price)},
        deleted_by=actor,
    )
    record_audit(request, action="billing.plan_soft_deleted", target_type="plan", target_id=str(plan.id))
    return MessageOut(detail=f"Plan '{plan.name}' moved to Recycle Bin.")


@billing_router.get("/fup-profiles", response=list[FupOut])
def list_fup_profiles(request: HttpRequest) -> list[FupOut]:
    assert_permission(request, "plans")
    rows = FupProfile.objects.select_related("router", "target_plan", "fallback_plan").all()[:200]
    return [
        FupOut(
            id=str(f.id),
            name=f.name,
            router_id=str(f.router_id),
            router_name=f.router.name,
            service_type=f.service_type,
            target_plan_id=str(f.target_plan_id),
            target_plan_name=f.target_plan.name,
            fallback_plan_id=str(f.fallback_plan_id),
            fallback_plan_name=f.fallback_plan.name,
            data_limit_value=f.data_limit_value,
            data_limit_unit=f.data_limit_unit,
            limit_period=f.limit_period,
            is_active=f.is_active,
            created_at=f.created_at,
        )
        for f in rows
    ]


@billing_router.post("/fup-profiles", response={201: FupOut})
def create_fup_profile(request: HttpRequest, payload: FupCreateIn):
    assert_permission(request, "plans")
    if payload.data_limit_unit not in {u.value for u in FupUnit}:
        raise HttpError(422, "Invalid FUP unit (MB/GB/TB).")
    if payload.limit_period not in {p.value for p in FupPeriod}:
        raise HttpError(422, "Invalid FUP period (daily/7d/30d).")

    tenant = request.tenant  # type: ignore[attr-defined]
    router = Router.objects.filter(id=payload.router_id, deleted_at__isnull=True).first()
    target = ServicePlan.objects.filter(id=payload.target_plan_id, deleted_at__isnull=True).first()
    fallback = ServicePlan.objects.filter(id=payload.fallback_plan_id, deleted_at__isnull=True).first()
    if not (router and target and fallback):
        raise HttpError(404, "Router, target plan, or fallback plan not found.")

    f = FupProfile.objects.create(
        tenant_id=tenant.id,
        name=payload.name.strip(),
        router=router,
        service_type=payload.service_type,
        target_plan=target,
        fallback_plan=fallback,
        data_limit_value=payload.data_limit_value,
        data_limit_unit=payload.data_limit_unit,
        limit_period=payload.limit_period,
        is_active=payload.is_active,
    )
    return Status(
        201,
        FupOut(
            id=str(f.id),
            name=f.name,
            router_id=str(f.router_id),
            router_name=f.router.name,
            service_type=f.service_type,
            target_plan_id=str(f.target_plan_id),
            target_plan_name=f.target_plan.name,
            fallback_plan_id=str(f.fallback_plan_id),
            fallback_plan_name=f.fallback_plan.name,
            data_limit_value=f.data_limit_value,
            data_limit_unit=f.data_limit_unit,
            limit_period=f.limit_period,
            is_active=f.is_active,
            created_at=f.created_at,
        ),
    )


@billing_router.delete("/fup-profiles/{fup_id}", response=MessageOut)
def delete_fup_profile(request: HttpRequest, fup_id: str) -> MessageOut:
    assert_permission(request, "plans")
    deleted, _ = FupProfile.objects.filter(id=fup_id).delete()
    if not deleted:
        raise HttpError(404, "FUP profile not found.")
    return MessageOut(detail="FUP profile deleted.")


# =============================================================================
# Customers, Wallet Ledger & CSV Export (`/api/billing/customers/*`)
# =============================================================================

@billing_router.get("/customers/export-csv")
def export_customers_csv(request: HttpRequest):
    assert_permission(request, "customers")
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["Username", "Full Name", "Phone", "Email", "Service Type", "Balance", "IP", "MAC", "Router", "Created"])
    for c in Customer.objects.select_related("router").filter(deleted_at__isnull=True)[:5000]:
        writer.writerow([
            c.username,
            c.full_name,
            c.phone,
            c.email,
            c.service_type,
            str(c.balance),
            c.ip_address,
            c.mac_address,
            c.router.name if c.router else "",
            c.created_at.isoformat(),
        ])
    resp = HttpResponse(buf.getvalue(), content_type="text/csv")
    resp["Content-Disposition"] = 'attachment; filename="beesync-customers.csv"'
    return resp


@billing_router.get("/customers/map", response=CustomerMapSummaryOut)
def get_customers_map(
    request: HttpRequest,
    status: str = Query(default="all"),
    service_type: str = Query(default=""),
    router_id: str = Query(default=""),
    search: str = Query(default=""),
) -> CustomerMapSummaryOut:
    """Single-query customer GPS directory with live subscription status for Leaflet GIS."""
    assert_permission(request, "customers")
    qs = Customer.objects.select_related("router").filter(deleted_at__isnull=True)
    if router_id.strip():
        qs = qs.filter(router_id=router_id.strip())
    if service_type.strip() in {t.value for t in ServiceType}:
        qs = qs.filter(service_type=service_type.strip())
    if search.strip():
        q = search.strip()
        qs = qs.filter(
            Q(username__icontains=q)
            | Q(full_name__icontains=q)
            | Q(phone__icontains=q)
            | Q(address__icontains=q)
            | Q(ip_address__icontains=q)
            | Q(mac_address__icontains=q)
        )

    customers = list(qs[:2000])
    cust_ids = [c.id for c in customers]
    latest_by_cust: dict[uuid.UUID, Subscription] = {}
    for s in (
        Subscription.objects.select_related("plan")
        .filter(customer_id__in=cust_ids)
        .order_by("customer_id", "-created_on")
    ):
        if s.customer_id not in latest_by_cust:
            latest_by_cust[s.customer_id] = s

    total = len(customers)
    mapped = 0
    unmapped = 0
    online = 0
    active = 0
    grace = 0
    expired = 0
    points: list[CustomerMapPointOut] = []

    st_filter = status.strip().lower()
    for c in customers:
        sub = latest_by_cust.get(c.id)
        sub_status = sub.status if sub else "new"
        is_online = bool(sub and sub.is_online)
        has_coords = c.latitude is not None and c.longitude is not None

        if has_coords:
            mapped += 1
        else:
            unmapped += 1
        if is_online:
            online += 1
        if sub_status == SubscriptionStatus.ACTIVE:
            active += 1
        elif sub_status == SubscriptionStatus.GRACE:
            grace += 1
        elif sub_status in (SubscriptionStatus.EXPIRED, SubscriptionStatus.SUSPENDED):
            expired += 1

        if st_filter == "online" and not is_online:
            continue
        if st_filter == "active" and sub_status != SubscriptionStatus.ACTIVE:
            continue
        if st_filter == "grace" and sub_status != SubscriptionStatus.GRACE:
            continue
        if st_filter == "expired" and sub_status not in (SubscriptionStatus.EXPIRED, SubscriptionStatus.SUSPENDED):
            continue
        if st_filter == "unmapped" and has_coords:
            continue

        points.append(
            CustomerMapPointOut(
                id=str(c.id),
                username=c.username,
                full_name=c.full_name,
                phone=c.phone,
                address=c.address,
                latitude=float(c.latitude) if c.latitude is not None else None,
                longitude=float(c.longitude) if c.longitude is not None else None,
                service_type=c.service_type,
                router_id=str(c.router_id) if c.router_id else None,
                router_name=c.router.name if c.router else "",
                balance=c.balance,
                ip_address=c.ip_address,
                mac_address=c.mac_address,
                current_plan_name=sub.plan.name if sub else "",
                current_status=sub_status,
                is_online=is_online,
                expires_on=sub.expires_on if sub else None,
            )
        )

    return CustomerMapSummaryOut(
        total=total,
        mapped=mapped,
        unmapped=unmapped,
        online=online,
        active=active,
        grace=grace,
        expired=expired,
        customers=points,
    )


@billing_router.get("/customers/map/geojson")
def export_customers_geojson(request: HttpRequest) -> dict:
    """RFC 7946 GeoJSON FeatureCollection of all mapped tenant customers."""
    assert_permission(request, "customers")
    customers = list(
        Customer.objects.select_related("router")
        .filter(deleted_at__isnull=True, latitude__isnull=False, longitude__isnull=False)[:2000]
    )
    cust_ids = [c.id for c in customers]
    latest_by_cust: dict[uuid.UUID, Subscription] = {}
    for s in (
        Subscription.objects.select_related("plan")
        .filter(customer_id__in=cust_ids)
        .order_by("customer_id", "-created_on")
    ):
        if s.customer_id not in latest_by_cust:
            latest_by_cust[s.customer_id] = s

    features = []
    for c in customers:
        sub = latest_by_cust.get(c.id)
        features.append(
            {
                "type": "Feature",
                "geometry": {
                    "type": "Point",
                    "coordinates": [float(c.longitude), float(c.latitude)],
                },
                "properties": {
                    "id": str(c.id),
                    "username": c.username,
                    "full_name": c.full_name,
                    "phone": c.phone,
                    "address": c.address,
                    "service_type": c.service_type,
                    "router": c.router.name if c.router else "",
                    "plan": sub.plan.name if sub else "",
                    "status": sub.status if sub else "new",
                    "is_online": bool(sub and sub.is_online),
                },
            }
        )
    return {"type": "FeatureCollection", "features": features}


@billing_router.get("/customers", response=list[CustomerOut])
def list_customers(
    request: HttpRequest,
    tab: str = Query(default="all"),
    router_id: str = Query(default=""),
    search: str = Query(default=""),
) -> list[CustomerOut]:
    assert_permission(request, "customers")
    qs = Customer.objects.select_related("router").filter(deleted_at__isnull=True)
    if router_id.strip():
        qs = qs.filter(router_id=router_id.strip())
    if search.strip():
        q = search.strip()
        qs = qs.filter(
            Q(username__icontains=q)
            | Q(full_name__icontains=q)
            | Q(phone__icontains=q)
            | Q(email__icontains=q)
            | Q(ip_address__icontains=q)
            | Q(mac_address__icontains=q)
        )
    if tab in ("hotspot", "pppoe", "static"):
        qs = qs.filter(service_type=tab)

    customers = list(qs[:200])
    cust_ids = [c.id for c in customers]
    latest_by_cust: dict[uuid.UUID, Subscription] = {}
    for s in Subscription.objects.select_related("plan").filter(customer_id__in=cust_ids).order_by("customer_id", "-created_on"):
        if s.customer_id not in latest_by_cust:
            latest_by_cust[s.customer_id] = s

    results = []
    for c in customers:
        sub = latest_by_cust.get(c.id)
        st = sub.status if sub else "new"
        if tab == "active" and st not in (SubscriptionStatus.ACTIVE, SubscriptionStatus.GRACE):
            continue
        if tab == "expired" and st != SubscriptionStatus.EXPIRED:
            continue
        if tab == "new" and sub is not None:
            continue
        results.append(_serialize_customer(c, sub))
    return results


@billing_router.post("/customers", response={201: CustomerOut})
def create_customer(request: HttpRequest, payload: CustomerCreateIn):
    assert_permission(request, "customers")
    if payload.service_type not in {t.value for t in ServiceType}:
        raise HttpError(422, "Invalid service_type.")

    tenant = request.tenant  # type: ignore[attr-defined]
    router = Router.objects.filter(id=payload.router_id, deleted_at__isnull=True).first() if payload.router_id else None

    try:
        customer = Customer.objects.create(
            tenant_id=tenant.id,
            username=payload.username.strip(),
            full_name=payload.full_name.strip(),
            phone=payload.phone.strip(),
            email=payload.email.strip(),
            password_enc=tenant.encrypt_secret(payload.password, context="customer_pw"),
            pppoe_password_enc=(
                tenant.encrypt_secret(payload.pppoe_password, context="customer_pw")
                if payload.pppoe_password.strip()
                else ""
            ),
            service_type=payload.service_type,
            router=router,
            sms_group_name=payload.sms_group_name.strip(),
            address=payload.address.strip(),
            latitude=payload.latitude,
            longitude=payload.longitude,
            ip_address=payload.ip_address.strip(),
            mac_address=payload.mac_address.strip(),
            custom_attributes_json=payload.custom_attributes,
        )
    except IntegrityError:
        raise HttpError(409, f"Customer username '{payload.username}' already exists.")

    sub = None
    if payload.activate_plan_id:
        plan = ServicePlan.objects.select_related("router").filter(id=payload.activate_plan_id, deleted_at__isnull=True).first()
        if not plan:
            raise HttpError(404, "Activation plan not found.")
        sub = _create_activation_internal(
            request=request,
            customer=customer,
            plan=plan,
            payment_method=PaymentMethod.MANUAL,
            pay_from_balance=False,
            expiry_at_midnight=False,
        )

    record_audit(request, action="billing.customer_created", target_type="customer", target_id=str(customer.id))
    return Status(201, _serialize_customer(customer, sub))


@billing_router.patch("/customers/{customer_id}", response=CustomerOut)
def update_customer(request: HttpRequest, customer_id: str, payload: CustomerUpdateIn) -> CustomerOut:
    assert_permission(request, "customers")
    tenant = request.tenant  # type: ignore[attr-defined]
    c = Customer.objects.select_related("router").filter(id=customer_id, deleted_at__isnull=True).first()
    if not c:
        raise HttpError(404, "Customer not found.")

    data = payload.dict(exclude_unset=True)
    if "router_id" in data:
        rid = data.pop("router_id")
        c.router = Router.objects.filter(id=rid, deleted_at__isnull=True).first() if rid else None
    if "custom_attributes" in data and data["custom_attributes"] is not None:
        c.custom_attributes_json = data.pop("custom_attributes")
    if "password" in data and data["password"]:
        c.password_enc = tenant.encrypt_secret(data.pop("password"), context="customer_pw")
    if "pppoe_password" in data:
        pp = data.pop("pppoe_password") or ""
        c.pppoe_password_enc = tenant.encrypt_secret(pp, context="customer_pw") if pp.strip() else ""
    for k, v in data.items():
        if v is not None:
            setattr(c, k, v)
    c.save()
    return _serialize_customer(c)


@billing_router.patch("/customers/{customer_id}/location", response=CustomerOut)
def update_customer_location(
    request: HttpRequest, customer_id: str, payload: CustomerLocationUpdateIn
) -> CustomerOut:
    """Update a customer's GPS pin & physical address from the User's Location map."""
    assert_permission(request, "customers")
    c = Customer.objects.select_related("router").filter(id=customer_id, deleted_at__isnull=True).first()
    if not c:
        raise HttpError(404, "Customer not found.")

    data = payload.dict(exclude_unset=True)
    if "latitude" in data:
        c.latitude = data["latitude"]
    if "longitude" in data:
        c.longitude = data["longitude"]
    if "address" in data and data["address"] is not None:
        c.address = data["address"].strip()
    c.save(update_fields=["latitude", "longitude", "address", "updated_at"])

    record_audit(
        request,
        action="billing.customer_location_updated",
        target_type="customer",
        target_id=str(c.id),
        diff={"latitude": str(c.latitude), "longitude": str(c.longitude), "address": c.address},
    )
    latest_sub = (
        Subscription.objects.select_related("plan").filter(customer=c).order_by("-created_on").first()
    )
    return _serialize_customer(c, latest_sub)


@billing_router.delete("/customers/{customer_id}", response=MessageOut)
def delete_customer(request: HttpRequest, customer_id: str) -> MessageOut:
    assert_permission(request, "customers")
    actor: User = request.auth  # type: ignore[attr-defined]
    c = Customer.objects.filter(id=customer_id, deleted_at__isnull=True).first()
    if not c:
        raise HttpError(404, "Customer not found.")
    c.is_active = False
    c.deleted_at = timezone.now()
    c.save(update_fields=["is_active", "deleted_at", "updated_at"])

    RecycleBinItem.objects.create(
        tenant_id=actor.tenant_id,
        entity_type="customer",
        entity_id=str(c.id),
        display_name=f"{c.full_name} ({c.username})",
        details_json={"phone": c.phone, "service_type": c.service_type},
        deleted_by=actor,
    )
    record_audit(request, action="billing.customer_soft_deleted", target_type="customer", target_id=str(c.id))
    return MessageOut(detail=f"Customer '{c.username}' moved to Recycle Bin.")


@billing_router.post("/customers/{customer_id}/wallet-adjust", response=WalletLedgerOut)
def adjust_customer_wallet(request: HttpRequest, customer_id: str, payload: WalletAdjustIn) -> WalletLedgerOut:
    """Atomic SELECT FOR UPDATE wallet credit with immutable append-only WalletLedgerEntry."""
    assert_permission(request, "customers")
    if payload.entry_type not in (LedgerEntryType.DEPOSIT, LedgerEntryType.MANUAL_ADJUSTMENT, LedgerEntryType.REFUND):
        raise HttpError(422, "Invalid entry_type.")

    tenant = request.tenant  # type: ignore[attr-defined]
    actor: User = request.auth  # type: ignore[attr-defined]

    with transaction.atomic():
        c = Customer.objects.select_for_update().filter(id=customer_id, deleted_at__isnull=True).first()
        if not c:
            raise HttpError(404, "Customer not found.")
        c.balance = c.balance + payload.amount
        c.save(update_fields=["balance", "updated_at"])
        entry = WalletLedgerEntry.objects.create(
            tenant_id=tenant.id,
            customer=c,
            entry_type=payload.entry_type,
            amount=payload.amount,
            balance_after=c.balance,
            reference=payload.reference or f"WAL-{uuid.uuid4().hex[:6].upper()}",
            note=payload.note,
            actor=actor,
        )

    record_audit(
        request,
        action="billing.wallet_credited",
        target_type="customer",
        target_id=str(c.id),
        diff={"amount": str(payload.amount), "balance_after": str(c.balance)},
    )
    return WalletLedgerOut(
        id=str(entry.id),
        entry_type=entry.entry_type,
        amount=entry.amount,
        balance_after=entry.balance_after,
        reference=entry.reference,
        note=entry.note,
        actor_username=actor.username,
        created_at=entry.created_at,
    )


# =============================================================================
# Block List (`/api/billing/blocked/*`)
# =============================================================================

@billing_router.get("/blocked", response=list[BlockedEntityOut])
def list_blocked(request: HttpRequest, block_type: str = Query(default="")) -> list[BlockedEntityOut]:
    assert_permission(request, "activation")
    qs = BlockedEntity.objects.select_related("blocked_by").all()
    if block_type in (BlockType.MAC, BlockType.PHONE):
        qs = qs.filter(block_type=block_type)
    return [
        BlockedEntityOut(
            id=str(b.id),
            block_type=b.block_type,
            value_normalized=b.value_normalized,
            display_value=b.display_value,
            name=b.name,
            reason=b.reason,
            blocked_by=b.blocked_by.username if b.blocked_by else "system",
            created_at=b.created_at,
        )
        for b in qs[:200]
    ]


@billing_router.post("/blocked", response={201: BlockedEntityOut})
def add_blocked(request: HttpRequest, payload: BlockCreateIn):
    assert_permission(request, "activation")
    tenant = request.tenant  # type: ignore[attr-defined]
    actor: User = request.auth  # type: ignore[attr-defined]

    try:
        if payload.block_type == BlockType.MAC:
            norm = normalize_mac(payload.value)
            display = norm
        elif payload.block_type == BlockType.PHONE:
            norm = normalize_phone(payload.value)
            display = payload.value.strip()
        else:
            raise HttpError(422, "block_type must be 'mac' or 'phone'.")
    except ValueError as exc:
        raise HttpError(422, str(exc))

    try:
        b = BlockedEntity.objects.create(
            tenant_id=tenant.id,
            block_type=payload.block_type,
            value_normalized=norm,
            display_value=display,
            name=payload.name.strip(),
            reason=payload.reason.strip(),
            blocked_by=actor,
        )
    except IntegrityError:
        raise HttpError(409, f"{display} is already blocked.")

    record_audit(request, action="billing.entity_blocked", target_type=payload.block_type, target_id=norm)
    return Status(
        201,
        BlockedEntityOut(
            id=str(b.id),
            block_type=b.block_type,
            value_normalized=b.value_normalized,
            display_value=b.display_value,
            name=b.name,
            reason=b.reason,
            blocked_by=actor.username,
            created_at=b.created_at,
        ),
    )


@billing_router.delete("/blocked/{block_id}", response=MessageOut)
def remove_blocked(request: HttpRequest, block_id: str) -> MessageOut:
    assert_permission(request, "activation")
    deleted, _ = BlockedEntity.objects.filter(id=block_id).delete()
    if not deleted:
        raise HttpError(404, "Blocked entry not found.")
    return MessageOut(detail="Removed from blocklist.")


# =============================================================================
# Prepaid Activations & Expiry Sweeper (`/api/billing/subscriptions/*`)
# =============================================================================

@billing_router.get("/subscriptions", response=list[SubscriptionOut])
def list_subscriptions(
    request: HttpRequest,
    view: str = Query(default="all"),
    service_type: str = Query(default=""),
    router_id: str = Query(default=""),
    search: str = Query(default=""),
) -> list[SubscriptionOut]:
    assert_permission(request, "activation")
    qs = Subscription.objects.select_related("customer", "plan", "router").all()
    if service_type.strip():
        qs = qs.filter(service_type=service_type.strip())
    if router_id.strip():
        qs = qs.filter(router_id=router_id.strip())
    if search.strip():
        q = search.strip()
        qs = qs.filter(Q(customer__username__icontains=q) | Q(invoice_no__icontains=q))

    if view == "active":
        qs = qs.filter(status=SubscriptionStatus.ACTIVE)
    elif view == "expired":
        qs = qs.filter(status=SubscriptionStatus.EXPIRED)
    elif view == "grace":
        qs = qs.filter(status=SubscriptionStatus.GRACE)
    elif view == "online":
        qs = qs.filter(is_online=True)
    elif view == "offline":
        qs = qs.filter(status=SubscriptionStatus.ACTIVE, is_online=False)
    elif view == "fup":
        qs = qs.filter(fup_triggered=True)
    elif view == "roaming":
        qs = qs.filter(is_roaming=True)

    return [_serialize_sub(s) for s in qs[:200]]


@billing_router.post("/subscriptions/activate", response={201: SubscriptionOut})
def activate_subscription(request: HttpRequest, payload: ActivateIn):
    assert_permission(request, "activation")
    customer = Customer.objects.filter(id=payload.customer_id, deleted_at__isnull=True).first()
    if not customer:
        raise HttpError(404, "Customer not found.")
    plan = ServicePlan.objects.select_related("router").filter(id=payload.plan_id, deleted_at__isnull=True).first()
    if not plan:
        raise HttpError(404, "Plan not found.")
    if payload.payment_method not in {m.value for m in PaymentMethod}:
        raise HttpError(422, "Invalid payment_method.")

    sub = _create_activation_internal(
        request=request,
        customer=customer,
        plan=plan,
        payment_method=payload.payment_method,
        pay_from_balance=payload.pay_from_balance,
        expiry_at_midnight=payload.expiry_at_midnight,
    )
    return Status(201, _serialize_sub(sub))


@billing_router.post("/subscriptions/sync-all", response=MessageOut)
def sync_all_subscriptions(request: HttpRequest) -> MessageOut:
    assert_permission(request, "activation")
    tenant = request.tenant  # type: ignore[attr-defined]
    active_subs = list(Subscription.objects.filter(status__in=[SubscriptionStatus.ACTIVE, SubscriptionStatus.GRACE]))
    tid = str(tenant.id)
    for s in active_subs:
        s.sync_status = SyncStatus.PENDING
        s.save(update_fields=["sync_status", "updated_at"])
        sid = str(s.id)
        transaction.on_commit(lambda sub_id=sid: sync_subscription_to_router.send(tid, sub_id))
    return MessageOut(detail=f"Queued router sync for {len(active_subs)} active subscription(s).")


@billing_router.post("/subscriptions/sweep-expired", response=MessageOut)
def trigger_expiry_sweep(request: HttpRequest, grace_days: int = Query(default=0, ge=0, le=7)) -> MessageOut:
    assert_permission(request, "activation")
    tenant = request.tenant  # type: ignore[attr-defined]
    tid = str(tenant.id)
    transaction.on_commit(lambda: sweep_expired_subscriptions.send(tid, grace_days=grace_days))
    return MessageOut(detail="Expiry sweep queued on router_sync lane.")


@billing_router.post("/subscriptions/{sub_id}/sync", response=MessageOut)
def sync_one_subscription(request: HttpRequest, sub_id: str) -> MessageOut:
    assert_permission(request, "activation")
    tenant = request.tenant  # type: ignore[attr-defined]
    sub = Subscription.objects.filter(id=sub_id).first()
    if not sub:
        raise HttpError(404, "Subscription not found.")
    sub.sync_status = SyncStatus.PENDING
    sub.save(update_fields=["sync_status", "updated_at"])
    tid, sid = str(tenant.id), str(sub.id)
    transaction.on_commit(lambda: sync_subscription_to_router.send(tid, sid))
    return MessageOut(detail="Subscription router sync queued.")


# =============================================================================
# Live Dashboard Metrics Aggregator (`/api/billing/dashboard/metrics`)
# =============================================================================

@billing_router.get("/dashboard/metrics", response=DashboardMetricsOut)
def get_dashboard_metrics(request: HttpRequest, router_id: str = Query(default="")) -> DashboardMetricsOut:
    assert_permission(request, "dashboard")
    now = timezone.now()
    start_today = now.replace(hour=0, minute=0, second=0, microsecond=0)
    end_today = start_today + timedelta(days=1)
    start_month = start_today.replace(day=1)

    sub_qs = Subscription.objects.select_related("customer", "plan", "router").all()
    cust_qs = Customer.objects.filter(deleted_at__isnull=True)
    router_qs = Router.objects.filter(deleted_at__isnull=True)
    plan_qs = ServicePlan.objects.filter(deleted_at__isnull=True)

    if router_id.strip():
        sub_qs = sub_qs.filter(router_id=router_id.strip())
        cust_qs = cust_qs.filter(router_id=router_id.strip())
        router_qs = router_qs.filter(id=router_id.strip())
        plan_qs = plan_qs.filter(router_id=router_id.strip())

    income_today = sub_qs.filter(created_on__gte=start_today).aggregate(s=Sum("amount_paid"))["s"] or Decimal("0.00")
    income_month = sub_qs.filter(created_on__gte=start_month).aggregate(s=Sum("amount_paid"))["s"] or Decimal("0.00")

    routers = list(router_qs)
    hs_online = sum(r.active_hotspot_count for r in routers)
    ppp_online = sum(r.active_pppoe_count for r in routers)
    st_online = sum(r.active_static_count for r in routers)

    expiring_rows = [
        ExpiringRowOut(
            username=s.customer.username,
            plan_name=s.plan.name,
            created_on=s.created_on,
            expires_on=s.expires_on,
        )
        for s in sub_qs.filter(
            status=SubscriptionStatus.ACTIVE,
            expires_on__gte=start_today,
            expires_on__lt=end_today,
        ).order_by("expires_on")[:10]
    ]

    best_raw = (
        sub_qs.filter(created_on__gte=start_month)
        .values("plan__name", "plan__price")
        .annotate(sales=Count("id"), revenue=Sum("amount_paid"))
        .order_by("-revenue")[:5]
    )
    best_plans = [
        BestSellingPlanOut(
            plan_name=row["plan__name"],
            price=row["plan__price"] or Decimal("0.00"),
            sales=row["sales"],
            revenue=row["revenue"] or Decimal("0.00"),
        )
        for row in best_raw
    ]

    recent = [
        RecentActivationOut(
            username=s.customer.username,
            plan_name=s.plan.name,
            amount=s.amount_paid,
            method=s.payment_method,
            created_on=s.created_on,
        )
        for s in sub_qs.order_by("-created_on")[:5]
    ]

    total_customers = cust_qs.count()
    type_counts = cust_qs.values("service_type").annotate(cnt=Count("id")).order_by("-cnt")
    by_service = [
        ServiceTypeBreakdownOut(
            service_type=row["service_type"],
            users=row["cnt"],
            percentage=round((row["cnt"] / total_customers) * 100, 1) if total_customers else 0.0,
        )
        for row in type_counts
    ]

    return DashboardMetricsOut(
        income_today=income_today,
        income_month=income_month,
        active_subscriptions=sub_qs.filter(status=SubscriptionStatus.ACTIVE).count(),
        expired_subscriptions=sub_qs.filter(status=SubscriptionStatus.EXPIRED).count(),
        grace_subscriptions=sub_qs.filter(status=SubscriptionStatus.GRACE).count(),
        total_customers=total_customers,
        total_plans=plan_qs.count(),
        total_routers=len(routers),
        online_routers=sum(1 for r in routers if r.status == RouterStatus.ONLINE),
        hotspot_online=hs_online,
        pppoe_online=ppp_online,
        static_online=st_online,
        total_online=hs_online + ppp_online + st_online,
        expiring_today=expiring_rows,
        best_selling_plans=best_plans,
        recent_activations=recent,
        users_by_service_type=by_service,
    )


# =============================================================================
# Data Usage Analytics (`/api/billing/data-usage*`)
# =============================================================================

def _resolve_usage_window(period: str, date_str: str) -> tuple[str, date, date, date, date]:
    p = period.strip().lower() if period else "daily"
    if p not in ("daily", "weekly", "monthly"):
        p = "daily"
    try:
        anchor = date.fromisoformat(date_str.strip()) if date_str.strip() else timezone.localdate()
    except ValueError:
        anchor = timezone.localdate()

    if p == "daily":
        start_d = end_d = anchor
        prev_start = prev_end = anchor - timedelta(days=1)
    elif p == "weekly":
        start_d = anchor - timedelta(days=6)
        end_d = anchor
        prev_end = start_d - timedelta(days=1)
        prev_start = prev_end - timedelta(days=6)
    else:
        start_d = anchor.replace(day=1)
        end_d = anchor
        prev_end = start_d - timedelta(days=1)
        prev_start = prev_end.replace(day=1)
    return p, start_d, end_d, prev_start, prev_end


def _build_usage_rows(
    *,
    start_d: date,
    end_d: date,
    router_id: str,
    service_type: str,
    search: str,
    sort: str,
) -> tuple[list[DataUsageRowOut], int, int, int]:
    qs = DataUsageDaily.objects.select_related("customer", "router", "plan").filter(
        usage_date__gte=start_d,
        usage_date__lte=end_d,
        customer__deleted_at__isnull=True,
    )
    if router_id.strip():
        qs = qs.filter(router_id=router_id.strip())
    if service_type.strip() in {t.value for t in ServiceType}:
        qs = qs.filter(service_type=service_type.strip())
    if search.strip():
        q = search.strip()
        qs = qs.filter(
            Q(customer__username__icontains=q)
            | Q(customer__full_name__icontains=q)
            | Q(customer__phone__icontains=q)
        )

    # Roll up per-customer across the selected period
    grouped: dict[uuid.UUID, dict] = {}
    for rec in qs[:10000]:
        cid = rec.customer_id
        entry = grouped.get(cid)
        if not entry:
            grouped[cid] = {
                "customer": rec.customer,
                "router_name": rec.router.name if rec.router else (rec.customer.router.name if rec.customer.router_id else ""),
                "service_type": rec.service_type,
                "plan_name": rec.plan.name if rec.plan else "",
                "upload_bytes": int(rec.upload_bytes),
                "download_bytes": int(rec.download_bytes),
                "total_bytes": int(rec.total_bytes),
                "fup_triggered": bool(rec.fup_triggered),
            }
        else:
            entry["upload_bytes"] += int(rec.upload_bytes)
            entry["download_bytes"] += int(rec.download_bytes)
            entry["total_bytes"] += int(rec.total_bytes)
            entry["fup_triggered"] = entry["fup_triggered"] or bool(rec.fup_triggered)
            if not entry["plan_name"] and rec.plan:
                entry["plan_name"] = rec.plan.name

    cust_ids = list(grouped.keys())
    latest_sub: dict[uuid.UUID, Subscription] = {}
    if cust_ids:
        for s in (
            Subscription.objects.select_related("plan")
            .filter(customer_id__in=cust_ids)
            .order_by("customer_id", "-created_on")
        ):
            if s.customer_id not in latest_sub:
                latest_sub[s.customer_id] = s

    rows: list[DataUsageRowOut] = []
    tot_up = 0
    tot_down = 0
    for cid, g in grouped.items():
        c: Customer = g["customer"]
        sub = latest_sub.get(cid)
        tot_up += g["upload_bytes"]
        tot_down += g["download_bytes"]
        rows.append(
            DataUsageRowOut(
                customer_id=str(cid),
                username=c.username,
                full_name=c.full_name,
                router_name=g["router_name"],
                service_type=g["service_type"],
                plan_name=g["plan_name"] or (sub.plan.name if sub else ""),
                upload_bytes=g["upload_bytes"],
                download_bytes=g["download_bytes"],
                total_bytes=g["total_bytes"],
                fup_triggered=g["fup_triggered"] or bool(sub and sub.fup_triggered),
                status=sub.status if sub else "new",
                is_online=bool(sub and sub.is_online),
            )
        )

    sort_key = (sort or "highest").strip().lower()
    if sort_key == "lowest":
        rows.sort(key=lambda r: r.total_bytes)
    elif sort_key == "download":
        rows.sort(key=lambda r: r.download_bytes, reverse=True)
    elif sort_key == "upload":
        rows.sort(key=lambda r: r.upload_bytes, reverse=True)
    elif sort_key == "username":
        rows.sort(key=lambda r: r.username.lower())
    else:
        rows.sort(key=lambda r: r.total_bytes, reverse=True)

    return rows, tot_up, tot_down, tot_up + tot_down


@billing_router.get("/data-usage/export-csv")
def export_data_usage_csv(
    request: HttpRequest,
    period: str = Query(default="daily"),
    date_str: str = Query(default=""),
    router_id: str = Query(default=""),
    service_type: str = Query(default=""),
    search: str = Query(default=""),
    sort: str = Query(default="highest"),
):
    assert_permission(request, "data_usage")
    p, start_d, end_d, _, _ = _resolve_usage_window(period, date_str)
    rows, _, _, _ = _build_usage_rows(
        start_d=start_d,
        end_d=end_d,
        router_id=router_id,
        service_type=service_type,
        search=search,
        sort=sort,
    )
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["Username", "Full Name", "Router", "Service Type", "Plan", "Upload (MB)", "Download (MB)", "Total (MB)", "FUP", "Status"])
    for r in rows[:5000]:
        writer.writerow([
            r.username,
            r.full_name,
            r.router_name,
            r.service_type,
            r.plan_name,
            round(r.upload_bytes / (1024 * 1024), 2),
            round(r.download_bytes / (1024 * 1024), 2),
            round(r.total_bytes / (1024 * 1024), 2),
            "YES" if r.fup_triggered else "NO",
            r.status,
        ])
    resp = HttpResponse(buf.getvalue(), content_type="text/csv")
    resp["Content-Disposition"] = f'attachment; filename="beesync-data-usage-{p}-{end_d.isoformat()}.csv"'
    return resp


@billing_router.get("/data-usage", response=DataUsageSummaryOut)
def get_data_usage(
    request: HttpRequest,
    period: str = Query(default="daily"),
    date_str: str = Query(default=""),
    router_id: str = Query(default=""),
    service_type: str = Query(default=""),
    search: str = Query(default=""),
    sort: str = Query(default="highest"),
) -> DataUsageSummaryOut:
    assert_permission(request, "data_usage")
    p, start_d, end_d, prev_start, prev_end = _resolve_usage_window(period, date_str)
    rows, tot_up, tot_down, tot_bytes = _build_usage_rows(
        start_d=start_d,
        end_d=end_d,
        router_id=router_id,
        service_type=service_type,
        search=search,
        sort=sort,
    )

    prev_qs = DataUsageDaily.objects.filter(
        usage_date__gte=prev_start,
        usage_date__lte=prev_end,
        customer__deleted_at__isnull=True,
    )
    if router_id.strip():
        prev_qs = prev_qs.filter(router_id=router_id.strip())
    if service_type.strip() in {t.value for t in ServiceType}:
        prev_qs = prev_qs.filter(service_type=service_type.strip())
    prev_total = int(prev_qs.aggregate(t=Sum("total_bytes"))["t"] or 0)
    delta_pct = round(((tot_bytes - prev_total) / prev_total) * 100.0, 1) if prev_total > 0 else None

    active_users = len(rows)
    avg_bytes = int(tot_bytes / active_users) if active_users else 0
    top_users = sorted(rows, key=lambda r: r.total_bytes, reverse=True)[:10]

    return DataUsageSummaryOut(
        period=p,
        start_date=start_d,
        end_date=end_d,
        total_upload_bytes=tot_up,
        total_download_bytes=tot_down,
        total_bytes=tot_bytes,
        active_users=active_users,
        avg_bytes_per_user=avg_bytes,
        prev_total_bytes=prev_total,
        delta_pct=delta_pct,
        top_users=top_users,
        rows=rows[:200],
    )


@billing_router.post("/data-usage/record", response={201: DataUsageRowOut})
def record_data_usage(request: HttpRequest, payload: DataUsageRecordIn):
    """Upsert a daily subscriber bandwidth accounting snapshot."""
    assert_permission(request, "data_usage")
    tenant = request.tenant  # type: ignore[attr-defined]
    c = Customer.objects.select_related("router").filter(id=payload.customer_id, deleted_at__isnull=True).first()
    if not c:
        raise HttpError(404, "Customer not found.")

    u_date = payload.usage_date or timezone.localdate()
    sub = Subscription.objects.select_related("plan", "router").filter(customer=c).order_by("-created_on").first()
    total_b = payload.upload_bytes + payload.download_bytes

    rec, _ = DataUsageDaily.objects.update_or_create(
        tenant_id=tenant.id,
        customer=c,
        usage_date=u_date,
        defaults={
            "router": sub.router if sub else c.router,
            "plan": sub.plan if sub else None,
            "service_type": sub.service_type if sub else c.service_type,
            "upload_bytes": payload.upload_bytes,
            "download_bytes": payload.download_bytes,
            "total_bytes": total_b,
            "fup_triggered": payload.fup_triggered,
        },
    )
    if sub and u_date == timezone.localdate():
        sub.daily_data_bytes = total_b
        sub.fup_triggered = sub.fup_triggered or payload.fup_triggered
        sub.save(update_fields=["daily_data_bytes", "fup_triggered", "updated_at"])

    return Status(
        201,
        DataUsageRowOut(
            customer_id=str(c.id),
            username=c.username,
            full_name=c.full_name,
            router_name=rec.router.name if rec.router else "",
            service_type=rec.service_type,
            plan_name=rec.plan.name if rec.plan else "",
            upload_bytes=rec.upload_bytes,
            download_bytes=rec.download_bytes,
            total_bytes=rec.total_bytes,
            fup_triggered=rec.fup_triggered,
            status=sub.status if sub else "new",
            is_online=bool(sub and sub.is_online),
        ),
    )
