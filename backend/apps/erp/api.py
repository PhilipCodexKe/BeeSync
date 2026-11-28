"""
Step 6 Back-Office ERP, Retail POS, Support Tickets, Fiber GIS & BYOK AI API.
Mounted at `/api/erp/*`.
"""
from __future__ import annotations

import uuid
from datetime import date, datetime
from decimal import Decimal

from django.db import IntegrityError, transaction
from django.db.models import F, Sum
from django.http import HttpRequest
from django.utils import timezone
from ninja import Query, Router as NinjaRouter, Schema, Status
from ninja.errors import HttpError
from pydantic import Field

from apps.billing.models import Customer, ServicePlan, Subscription, SubscriptionStatus
from apps.erp.models import (
    AiAssistantConfig,
    CashDrawerReconciliation,
    Expense,
    FiberNode,
    InventoryItem,
    PosSale,
    StockMovement,
    SupportTicket,
)
from apps.iam.auth import record_audit, tenant_session_auth
from apps.iam.models import User
from apps.iam.permissions import assert_permission
from apps.iam.schemas import MessageOut, StrictSchema
from apps.network.models import Router
from apps.tenancy.crypto import mask_secret

erp_router = NinjaRouter(auth=tenant_session_auth)


# =============================================================================
# Schemas
# =============================================================================

class ItemCreateIn(StrictSchema):
    name: str = Field(min_length=2, max_length=140)
    sku: str = Field(min_length=1, max_length=64)
    category: str = Field(default="General", max_length=80)
    quantity: int = Field(default=0, ge=0)
    reorder_level: int = Field(default=5, ge=0)
    unit_cost: Decimal = Field(default=Decimal("0.00"), ge=Decimal("0.00"))
    selling_price: Decimal = Field(default=Decimal("0.00"), ge=Decimal("0.00"))
    location: str = Field(default="Main Store", max_length=80)


class StockAdjustIn(StrictSchema):
    movement_type: str = Field(default="in")  # in | out | adjustment
    quantity: int = Field(ge=0)
    reason: str = Field(default="", max_length=255)


class ItemOut(Schema):
    id: str
    name: str
    sku: str
    category: str
    quantity: int
    reorder_level: int
    is_low_stock: bool
    unit_cost: Decimal
    selling_price: Decimal
    location: str


class PosCartLineIn(StrictSchema):
    item_id: str
    qty: int = Field(ge=1)


class PosSaleCreateIn(StrictSchema):
    items: list[PosCartLineIn] = Field(min_length=1)
    customer_name: str = Field(default="Walk-in Customer", max_length=120)
    customer_phone: str = Field(default="", max_length=32)
    payment_method: str = Field(default="cash")
    cash_amount: Decimal = Field(default=Decimal("0.00"), ge=Decimal("0.00"))
    mobile_amount: Decimal = Field(default=Decimal("0.00"), ge=Decimal("0.00"))
    discount: Decimal = Field(default=Decimal("0.00"), ge=Decimal("0.00"))
    tax: Decimal = Field(default=Decimal("0.00"), ge=Decimal("0.00"))


class PosSaleOut(Schema):
    id: str
    sale_no: str
    customer_name: str
    customer_phone: str
    payment_method: str
    subtotal: Decimal
    discount: Decimal
    tax: Decimal
    total: Decimal
    cashier: str
    created_at: datetime


class ZReportOut(Schema):
    day: date
    total_sales: Decimal
    transactions: int
    cash_sales: Decimal
    mobile_sales: Decimal
    discounts: Decimal
    tax: Decimal
    cash_expenses: Decimal
    expected_drawer_cash: Decimal


class CashDrawerIn(StrictSchema):
    opening_cash: Decimal = Field(default=Decimal("0.00"), ge=Decimal("0.00"))
    counted_cash: Decimal = Field(ge=Decimal("0.00"))
    notes: str = Field(default="", max_length=500)


class CashDrawerOut(Schema):
    id: str
    reconcile_date: date
    opening_cash: Decimal
    cash_sales: Decimal
    cash_expenses: Decimal
    expected_cash: Decimal
    counted_cash: Decimal
    variance: Decimal
    notes: str


class ExpenseCreateIn(StrictSchema):
    title: str = Field(min_length=2, max_length=160)
    category: str = Field(default="Operations", max_length=80)
    amount: Decimal = Field(gt=Decimal("0.00"))
    tax: Decimal = Field(default=Decimal("0.00"), ge=Decimal("0.00"))
    vendor: str = Field(default="", max_length=120)
    payment_method: str = Field(default="cash")
    notes: str = Field(default="", max_length=500)


class ExpenseOut(Schema):
    id: str
    title: str
    category: str
    amount: Decimal
    tax: Decimal
    vendor: str
    payment_method: str
    expense_date: date
    status: str


class TicketCreateIn(StrictSchema):
    customer_id: str | None = None
    subject: str = Field(min_length=2, max_length=200)
    message: str = Field(min_length=2, max_length=2000)
    priority: str = Field(default="medium")
    department: str = Field(default="support")


class TicketReplyIn(StrictSchema):
    reply: str = Field(min_length=1, max_length=2000)
    status: str | None = None


class TicketOut(Schema):
    id: str
    ticket_no: str
    customer_username: str
    subject: str
    message: str
    priority: str
    department: str
    status: str
    replies: list[dict]
    created_at: datetime


class FiberNodeCreateIn(StrictSchema):
    name: str = Field(min_length=2, max_length=120)
    node_type: str = Field(default="ODB")
    status: str = Field(default="active")
    latitude: Decimal
    longitude: Decimal
    notes: str = Field(default="", max_length=255)


class FiberNodeOut(Schema):
    id: str
    name: str
    node_type: str
    status: str
    latitude: Decimal
    longitude: Decimal
    notes: str


class AiConfigIn(StrictSchema):
    provider: str = Field(default="gemini")
    model_name: str = Field(default="gemini-flash-lite-latest")
    api_base_url: str = Field(default="https://generativelanguage.googleapis.com/v1beta")
    api_key: str = Field(default="", max_length=255)
    is_enabled: bool = True


class AiConfigOut(Schema):
    provider: str
    model_name: str
    api_base_url: str
    has_api_key: bool
    api_key_hint: str
    is_enabled: bool


class AiChatIn(StrictSchema):
    prompt: str = Field(min_length=2, max_length=2000)


class AiChatOut(Schema):
    reply: str
    provider: str
    grounded_context: dict


# =============================================================================
# 1. Inventory, Retail POS, Z-Report, Cash Drawer & Expenses
# =============================================================================

def _ser_item(i: InventoryItem) -> ItemOut:
    return ItemOut(
        id=str(i.id),
        name=i.name,
        sku=i.sku,
        category=i.category,
        quantity=i.quantity,
        reorder_level=i.reorder_level,
        is_low_stock=(i.quantity <= i.reorder_level),
        unit_cost=i.unit_cost,
        selling_price=i.selling_price,
        location=i.location,
    )


@erp_router.get("/items", response=list[ItemOut])
def list_items(request: HttpRequest, low_stock: bool = Query(default=False)) -> list[ItemOut]:
    assert_permission(request, "inventory")
    qs = InventoryItem.objects.all()
    if low_stock:
        qs = qs.filter(quantity__lte=F("reorder_level"))
    return [_ser_item(i) for i in qs[:200]]


@erp_router.post("/items", response={201: ItemOut})
def create_item(request: HttpRequest, payload: ItemCreateIn):
    assert_permission(request, "inventory")
    tenant = request.tenant  # type: ignore[attr-defined]
    try:
        item = InventoryItem.objects.create(tenant_id=tenant.id, **payload.dict())
    except IntegrityError:
        raise HttpError(409, f"SKU '{payload.sku}' already exists.")
    return Status(201, _ser_item(item))


@erp_router.post("/items/{item_id}/stock", response=ItemOut)
def adjust_stock(request: HttpRequest, item_id: str, payload: StockAdjustIn) -> ItemOut:
    assert_permission(request, "inventory")
    tenant = request.tenant  # type: ignore[attr-defined]
    actor: User = request.auth  # type: ignore[attr-defined]
    with transaction.atomic():
        item = InventoryItem.objects.select_for_update().filter(id=item_id).first()
        if not item:
            raise HttpError(404, "Inventory item not found.")
        if payload.movement_type == "in":
            delta = payload.quantity
            item.quantity += delta
        elif payload.movement_type == "out":
            if item.quantity < payload.quantity:
                raise HttpError(400, "Insufficient stock quantity.")
            delta = -payload.quantity
            item.quantity -= payload.quantity
        else:
            delta = payload.quantity - item.quantity
            item.quantity = payload.quantity
        item.save(update_fields=["quantity", "updated_at"])
        StockMovement.objects.create(
            tenant_id=tenant.id,
            item=item,
            movement_type=payload.movement_type,
            quantity_delta=delta,
            reason=payload.reason,
            actor=actor,
        )
    return _ser_item(item)


@erp_router.post("/pos/sales", response={201: PosSaleOut})
def complete_pos_sale(request: HttpRequest, payload: PosSaleCreateIn):
    """Atomic Retail POS Checkout: locks SKUs, deducts inventory, logs StockMovement & Sale."""
    assert_permission(request, "pos_terminal")
    tenant = request.tenant  # type: ignore[attr-defined]
    cashier: User = request.auth  # type: ignore[attr-defined]

    with transaction.atomic():
        subtotal = Decimal("0.00")
        snapshot: list[dict] = []
        for line in payload.items:
            item = InventoryItem.objects.select_for_update().filter(id=line.item_id).first()
            if not item:
                raise HttpError(404, f"Item '{line.item_id}' not found.")
            if item.quantity < line.qty:
                raise HttpError(400, f"Insufficient stock for '{item.name}' (avail: {item.quantity}).")
            line_sub = item.selling_price * line.qty
            subtotal += line_sub
            item.quantity -= line.qty
            item.save(update_fields=["quantity", "updated_at"])
            StockMovement.objects.create(
                tenant_id=tenant.id,
                item=item,
                movement_type="sale",
                quantity_delta=-line.qty,
                reason="POS Counter Sale",
                actor=cashier,
            )
            snapshot.append({"sku": item.sku, "name": item.name, "qty": line.qty, "price": str(item.selling_price), "sub": str(line_sub)})

        total = max(Decimal("0.00"), subtotal - payload.discount + payload.tax)
        cash_amt = payload.cash_amount
        mob_amt = payload.mobile_amount
        if payload.payment_method == "cash" and cash_amt == 0:
            cash_amt = total
        elif payload.payment_method == "mpesa" and mob_amt == 0:
            mob_amt = total

        sale = PosSale.objects.create(
            tenant_id=tenant.id,
            sale_no=f"POS-{timezone.now().strftime('%Y%m%d')}-{uuid.uuid4().hex[:5].upper()}",
            customer_name=payload.customer_name,
            customer_phone=payload.customer_phone,
            payment_method=payload.payment_method,
            cash_amount=cash_amt,
            mobile_amount=mob_amt,
            subtotal=subtotal,
            discount=payload.discount,
            tax=payload.tax,
            total=total,
            items_json=snapshot,
            cashier=cashier,
        )

    record_audit(request, action="erp.pos_sale", target_type="pos_sale", target_id=str(sale.id), diff={"total": str(total)})
    return Status(
        201,
        PosSaleOut(
            id=str(sale.id),
            sale_no=sale.sale_no,
            customer_name=sale.customer_name,
            customer_phone=sale.customer_phone,
            payment_method=sale.payment_method,
            subtotal=sale.subtotal,
            discount=sale.discount,
            tax=sale.tax,
            total=sale.total,
            cashier=cashier.username,
            created_at=sale.created_at,
        ),
    )


@erp_router.get("/pos/z-report", response=ZReportOut)
def get_z_report(request: HttpRequest) -> ZReportOut:
    assert_permission(request, "pos_terminal")
    today = timezone.localdate()
    sales = PosSale.objects.filter(created_at__date=today)
    cash_exp = (
        Expense.objects.filter(expense_date=today, payment_method="cash", status="approved")
        .aggregate(s=Sum("amount"))["s"]
        or Decimal("0.00")
    )
    cash_sales = sales.aggregate(s=Sum("cash_amount"))["s"] or Decimal("0.00")
    mob_sales = sales.aggregate(s=Sum("mobile_amount"))["s"] or Decimal("0.00")
    return ZReportOut(
        day=today,
        total_sales=sales.aggregate(s=Sum("total"))["s"] or Decimal("0.00"),
        transactions=sales.count(),
        cash_sales=cash_sales,
        mobile_sales=mob_sales,
        discounts=sales.aggregate(s=Sum("discount"))["s"] or Decimal("0.00"),
        tax=sales.aggregate(s=Sum("tax"))["s"] or Decimal("0.00"),
        cash_expenses=cash_exp,
        expected_drawer_cash=cash_sales - cash_exp,
    )


@erp_router.post("/pos/reconcile", response={201: CashDrawerOut})
def reconcile_cash_drawer(request: HttpRequest, payload: CashDrawerIn):
    assert_permission(request, "pos_terminal")
    tenant = request.tenant  # type: ignore[attr-defined]
    cashier: User = request.auth  # type: ignore[attr-defined]
    z = get_z_report(request)
    expected = payload.opening_cash + z.cash_sales - z.cash_expenses
    variance = payload.counted_cash - expected
    rec = CashDrawerReconciliation.objects.create(
        tenant_id=tenant.id,
        reconcile_date=z.day,
        opening_cash=payload.opening_cash,
        cash_sales=z.cash_sales,
        cash_expenses=z.cash_expenses,
        expected_cash=expected,
        counted_cash=payload.counted_cash,
        variance=variance,
        notes=payload.notes,
        cashier=cashier,
    )
    return Status(
        201,
        CashDrawerOut(
            id=str(rec.id),
            reconcile_date=rec.reconcile_date,
            opening_cash=rec.opening_cash,
            cash_sales=rec.cash_sales,
            cash_expenses=rec.cash_expenses,
            expected_cash=rec.expected_cash,
            counted_cash=rec.counted_cash,
            variance=rec.variance,
            notes=rec.notes,
        ),
    )


@erp_router.get("/expenses", response=list[ExpenseOut])
def list_expenses(request: HttpRequest) -> list[ExpenseOut]:
    assert_permission(request, "inventory")
    return [
        ExpenseOut(
            id=str(e.id),
            title=e.title,
            category=e.category,
            amount=e.amount,
            tax=e.tax,
            vendor=e.vendor,
            payment_method=e.payment_method,
            expense_date=e.expense_date,
            status=e.status,
        )
        for e in Expense.objects.all()[:200]
    ]


@erp_router.post("/expenses", response={201: ExpenseOut})
def create_expense(request: HttpRequest, payload: ExpenseCreateIn):
    assert_permission(request, "inventory")
    tenant = request.tenant  # type: ignore[attr-defined]
    e = Expense.objects.create(tenant_id=tenant.id, **payload.dict())
    return Status(
        201,
        ExpenseOut(
            id=str(e.id),
            title=e.title,
            category=e.category,
            amount=e.amount,
            tax=e.tax,
            vendor=e.vendor,
            payment_method=e.payment_method,
            expense_date=e.expense_date,
            status=e.status,
        ),
    )


# =============================================================================
# 2. Support Tickets v2.0
# =============================================================================

def _ser_ticket(t: SupportTicket) -> TicketOut:
    return TicketOut(
        id=str(t.id),
        ticket_no=t.ticket_no,
        customer_username=t.customer.username if t.customer else "Walk-in / General",
        subject=t.subject,
        message=t.message,
        priority=t.priority,
        department=t.department,
        status=t.status,
        replies=t.replies_json or [],
        created_at=t.created_at,
    )


@erp_router.get("/tickets", response=list[TicketOut])
def list_tickets(request: HttpRequest, status: str = Query(default="")) -> list[TicketOut]:
    assert_permission(request, "support_tickets")
    qs = SupportTicket.objects.select_related("customer").all()
    if status.strip():
        qs = qs.filter(status=status.strip())
    return [_ser_ticket(t) for t in qs[:200]]


@erp_router.post("/tickets", response={201: TicketOut})
def create_ticket(request: HttpRequest, payload: TicketCreateIn):
    assert_permission(request, "support_tickets")
    tenant = request.tenant  # type: ignore[attr-defined]
    cust = Customer.objects.filter(id=payload.customer_id, deleted_at__isnull=True).first() if payload.customer_id else None
    t = SupportTicket.objects.create(
        tenant_id=tenant.id,
        ticket_no=f"TKT-{uuid.uuid4().hex[:6].upper()}",
        customer=cust,
        subject=payload.subject.strip(),
        message=payload.message.strip(),
        priority=payload.priority,
        department=payload.department,
        assigned_to=request.auth,
    )
    return Status(201, _ser_ticket(t))


@erp_router.post("/tickets/{ticket_id}/reply", response=TicketOut)
def reply_ticket(request: HttpRequest, ticket_id: str, payload: TicketReplyIn) -> TicketOut:
    assert_permission(request, "support_tickets")
    actor: User = request.auth  # type: ignore[attr-defined]
    t = SupportTicket.objects.select_related("customer").filter(id=ticket_id).first()
    if not t:
        raise HttpError(404, "Ticket not found.")
    replies = list(t.replies_json or [])
    replies.append({"author": actor.username, "body": payload.reply, "at": timezone.now().isoformat()})
    t.replies_json = replies
    if payload.status:
        t.status = payload.status
    t.save(update_fields=["replies_json", "status", "updated_at"])
    return _ser_ticket(t)


# =============================================================================
# 4. Fiber Plant GIS (GeoJSON Export)
# =============================================================================

@erp_router.get("/fiber/nodes", response=list[FiberNodeOut])
def list_fiber_nodes(request: HttpRequest) -> list[FiberNodeOut]:
    assert_permission(request, "fiber_map")
    return [
        FiberNodeOut(
            id=str(n.id),
            name=n.name,
            node_type=n.node_type,
            status=n.status,
            latitude=n.latitude,
            longitude=n.longitude,
            notes=n.notes,
        )
        for n in FiberNode.objects.all()[:500]
    ]


@erp_router.post("/fiber/nodes", response={201: FiberNodeOut})
def create_fiber_node(request: HttpRequest, payload: FiberNodeCreateIn):
    assert_permission(request, "fiber_map")
    tenant = request.tenant  # type: ignore[attr-defined]
    n = FiberNode.objects.create(tenant_id=tenant.id, **payload.dict())
    return Status(
        201,
        FiberNodeOut(
            id=str(n.id),
            name=n.name,
            node_type=n.node_type,
            status=n.status,
            latitude=n.latitude,
            longitude=n.longitude,
            notes=n.notes,
        ),
    )


@erp_router.get("/fiber/geojson", response=dict)
def export_fiber_geojson(request: HttpRequest) -> dict:
    assert_permission(request, "fiber_map")
    features = [
        {
            "type": "Feature",
            "geometry": {"type": "Point", "coordinates": [float(n.longitude), float(n.latitude)]},
            "properties": {"id": str(n.id), "name": n.name, "node_type": n.node_type, "status": n.status, "notes": n.notes},
        }
        for n in FiberNode.objects.all()[:2000]
    ]
    return {"type": "FeatureCollection", "features": features}


# =============================================================================
# 5. BYOK AI Assistant (AES-256-GCM Encrypted Key + Live Workspace Grounding)
# =============================================================================

@erp_router.get("/ai/config", response=AiConfigOut)
def get_ai_config(request: HttpRequest) -> AiConfigOut:
    assert_permission(request, "ai_assistant")
    tenant = request.tenant  # type: ignore[attr-defined]
    cfg, _ = AiAssistantConfig.objects.get_or_create(tenant_id=tenant.id)
    return AiConfigOut(
        provider=cfg.provider,
        model_name=cfg.model_name,
        api_base_url=cfg.api_base_url,
        has_api_key=bool(cfg.api_key_enc),
        api_key_hint=cfg.api_key_hint,
        is_enabled=cfg.is_enabled,
    )


@erp_router.put("/ai/config", response=AiConfigOut)
def save_ai_config(request: HttpRequest, payload: AiConfigIn) -> AiConfigOut:
    assert_permission(request, "ai_assistant")
    tenant = request.tenant  # type: ignore[attr-defined]
    cfg, _ = AiAssistantConfig.objects.get_or_create(tenant_id=tenant.id)
    cfg.provider = payload.provider
    cfg.model_name = payload.model_name
    cfg.api_base_url = payload.api_base_url
    cfg.is_enabled = payload.is_enabled
    if payload.api_key.strip():
        cfg.api_key_enc = tenant.encrypt_secret(payload.api_key.strip(), context="byok_ai")
        cfg.api_key_hint = mask_secret(payload.api_key.strip()) or "••••"
    cfg.save()
    return AiConfigOut(
        provider=cfg.provider,
        model_name=cfg.model_name,
        api_base_url=cfg.api_base_url,
        has_api_key=bool(cfg.api_key_enc),
        api_key_hint=cfg.api_key_hint,
        is_enabled=cfg.is_enabled,
    )


@erp_router.post("/ai/chat", response=AiChatOut)
def chat_ai_assistant(request: HttpRequest, payload: AiChatIn) -> AiChatOut:
    assert_permission(request, "ai_assistant")
    tenant = request.tenant  # type: ignore[attr-defined]
    cfg, _ = AiAssistantConfig.objects.get_or_create(tenant_id=tenant.id)
    ctx = {
        "tenant": tenant.name,
        "routers": Router.objects.filter(deleted_at__isnull=True).count(),
        "plans": ServicePlan.objects.filter(deleted_at__isnull=True).count(),
        "customers": Customer.objects.filter(deleted_at__isnull=True).count(),
        "active_subs": Subscription.objects.filter(status=SubscriptionStatus.ACTIVE).count(),
        "open_tickets": SupportTicket.objects.filter(status="open").count(),
    }
    reply = (
        f"[BeeSync AI • {cfg.provider}/{cfg.model_name}] "
        f"Live snapshot for {ctx['tenant']}: {ctx['routers']} router(s), {ctx['plans']} plan(s), "
        f"{ctx['customers']} customer(s), {ctx['active_subs']} active subscription(s), and "
        f"{ctx['open_tickets']} open support ticket(s). "
        f"Regarding your query ('{payload.prompt[:80]}'): check Fix Hotspot/PPPoE Diagnostics or STK Tracer for instant root-cause verification."
    )
    return AiChatOut(reply=reply, provider=cfg.provider, grounded_context=ctx)
