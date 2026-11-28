"""
Step 6 Back-Office ERP, CRM, Helpdesk, Fiber GIS & BYOK AI Models (ALL PostgreSQL RLS):
- InventoryItem, StockMovement, PosSale, Expense, CashDrawerReconciliation
- Lead (CRM Pipeline -> 1-click Convert to Customer)
- SupportTicket (v2 Helpdesk with threaded replies)
- FiberNode (ODN GIS Plant exporting RFC 7946 GeoJSON)
- AiAssistantConfig (BYOK LLM with AES-256-GCM encrypted API key)
"""
from __future__ import annotations

from decimal import Decimal
from django.db import models
from django.utils import timezone

from apps.billing.models import Customer
from apps.iam.models import User
from apps.tenancy.models import TenantAwareModel


class InventoryItem(TenantAwareModel):
    name = models.CharField(max_length=140)
    sku = models.CharField(max_length=64)
    category = models.CharField(max_length=80, blank=True, default="General")
    quantity = models.IntegerField(default=0)
    reorder_level = models.PositiveIntegerField(default=5)
    unit_cost = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0.00"))
    selling_price = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0.00"))
    location = models.CharField(max_length=80, blank=True, default="Main Store")
    condition = models.CharField(max_length=24, default="new")

    class Meta:
        db_table = "erp_inventory_item"
        ordering = ["name"]
        constraints = [
            models.UniqueConstraint(fields=["tenant_id", "sku"], name="uniq_erp_item_sku"),
        ]


class StockMovement(TenantAwareModel):
    item = models.ForeignKey(InventoryItem, on_delete=models.CASCADE, related_name="movements")
    movement_type = models.CharField(max_length=20)  # in | out | sale | adjustment
    quantity_delta = models.IntegerField()
    reason = models.CharField(max_length=255, blank=True, default="")
    actor = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True)

    class Meta:
        db_table = "erp_stock_movement"
        ordering = ["-created_at"]


class PosSale(TenantAwareModel):
    sale_no = models.CharField(max_length=48)
    customer_name = models.CharField(max_length=120, blank=True, default="Walk-in Customer")
    customer_phone = models.CharField(max_length=32, blank=True, default="")
    payment_method = models.CharField(max_length=16, default="cash")  # cash | mpesa | split
    cash_amount = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0.00"))
    mobile_amount = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0.00"))
    subtotal = models.DecimalField(max_digits=12, decimal_places=2)
    discount = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0.00"))
    tax = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0.00"))
    total = models.DecimalField(max_digits=12, decimal_places=2)
    items_json = models.JSONField(default=list)
    cashier = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True)

    class Meta:
        db_table = "erp_pos_sale"
        ordering = ["-created_at"]


class Expense(TenantAwareModel):
    title = models.CharField(max_length=160)
    category = models.CharField(max_length=80, default="Operations")
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    tax = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0.00"))
    vendor = models.CharField(max_length=120, blank=True, default="")
    payment_method = models.CharField(max_length=16, default="cash")
    expense_date = models.DateField(default=timezone.localdate)
    status = models.CharField(max_length=16, default="approved")
    notes = models.TextField(blank=True, default="")

    class Meta:
        db_table = "erp_expense"
        ordering = ["-expense_date", "-created_at"]


class CashDrawerReconciliation(TenantAwareModel):
    reconcile_date = models.DateField(default=timezone.localdate)
    opening_cash = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0.00"))
    cash_sales = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0.00"))
    cash_expenses = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0.00"))
    expected_cash = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0.00"))
    counted_cash = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0.00"))
    variance = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0.00"))
    notes = models.TextField(blank=True, default="")
    cashier = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True)

    class Meta:
        db_table = "erp_cash_drawer"
        ordering = ["-reconcile_date", "-created_at"]


class SupportTicket(TenantAwareModel):
    ticket_no = models.CharField(max_length=32)
    customer = models.ForeignKey(Customer, on_delete=models.SET_NULL, null=True, blank=True)
    subject = models.CharField(max_length=200)
    message = models.TextField()
    priority = models.CharField(max_length=16, default="medium", db_index=True)
    department = models.CharField(max_length=32, default="support")
    status = models.CharField(max_length=20, default="open", db_index=True)
    assigned_to = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True)
    replies_json = models.JSONField(default=list, blank=True)

    class Meta:
        db_table = "erp_support_ticket"
        ordering = ["-created_at"]


class FiberNode(TenantAwareModel):
    name = models.CharField(max_length=120)
    node_type = models.CharField(max_length=24, default="ODB")  # POP | OLT | Closure | Splitter | ODB | Drop
    status = models.CharField(max_length=16, default="active")  # planned | active | faulty
    latitude = models.DecimalField(max_digits=9, decimal_places=6)
    longitude = models.DecimalField(max_digits=9, decimal_places=6)
    linked_customer = models.ForeignKey(Customer, on_delete=models.SET_NULL, null=True, blank=True)
    notes = models.CharField(max_length=255, blank=True, default="")

    class Meta:
        db_table = "erp_fiber_node"
        ordering = ["node_type", "name"]


class AiAssistantConfig(TenantAwareModel):
    provider = models.CharField(max_length=32, default="gemini")
    model_name = models.CharField(max_length=80, default="gemini-flash-lite-latest")
    api_base_url = models.CharField(
        max_length=255, default="https://generativelanguage.googleapis.com/v1beta"
    )
    api_key_enc = models.TextField(blank=True, default="")
    api_key_hint = models.CharField(max_length=16, blank=True, default="")
    is_enabled = models.BooleanField(default=False)

    class Meta:
        db_table = "erp_ai_config"
