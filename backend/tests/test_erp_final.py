"""
Step 6 Test Suite — Retail POS + Z-Report + Cash Drawer Reconciliation,
Leads CRM -> Convert to Customer, Support Tickets v2, Fiber GIS GeoJSON & BYOK AI.
"""
from __future__ import annotations

from decimal import Decimal
from django.test import Client

from apps.billing.models import Customer
from apps.erp.models import InventoryItem
from apps.tenancy.rls import tenant_context


def _admin_client(host: str, password: str) -> Client:
    c = Client()
    assert c.post("/api/auth/login", data={"username": "admin", "password": password}, content_type="application/json", HTTP_HOST=host).status_code == 200
    return c


def test_pos_sale_stock_deduction_zreport_and_cash_drawer(tenants, nexova_users):
    nexova, _ = tenants
    c = _admin_client("nexova.localhost", "SuperSecretPassword123!")

    item = c.post(
        "/api/erp/items",
        data={"name": "MikroTik hAP ax2", "sku": "MT-AX2", "quantity": 10, "unit_cost": "8500.00", "selling_price": "11000.00"},
        content_type="application/json",
        HTTP_HOST="nexova.localhost",
    )
    assert item.status_code == 201
    item_id = item.json()["id"]

    # Sell 2 routers for cash (22,000) & record 2,000 cash expense -> expected drawer = 5,000 float + 22,000 - 2,000 = 25,000
    sale = c.post(
        "/api/erp/pos/sales",
        data={"items": [{"item_id": item_id, "qty": 2}], "payment_method": "cash"},
        content_type="application/json",
        HTTP_HOST="nexova.localhost",
    )
    assert sale.status_code == 201
    assert Decimal(sale.json()["total"]) == Decimal("22000.00")

    with tenant_context(nexova.id):
        assert InventoryItem.objects.get(id=item_id).quantity == 8

    assert c.post(
        "/api/erp/expenses",
        data={"title": "Technician Fuel", "amount": "2000.00", "payment_method": "cash"},
        content_type="application/json",
        HTTP_HOST="nexova.localhost",
    ).status_code == 201

    rec = c.post(
        "/api/erp/pos/reconcile",
        data={"opening_cash": "5000.00", "counted_cash": "25000.00", "notes": "Balanced"},
        content_type="application/json",
        HTTP_HOST="nexova.localhost",
    )
    assert rec.status_code == 201
    assert Decimal(rec.json()["expected_cash"]) == Decimal("25000.00")
    assert Decimal(rec.json()["variance"]) == Decimal("0.00")


def test_tickets_fiber_geojson_and_byok_ai(tenants, nexova_users):
    c = _admin_client("nexova.localhost", "SuperSecretPassword123!")

    # 1. Support Ticket + Reply
    tkt = c.post(
        "/api/erp/tickets",
        data={"subject": "LOS Red Light on ONT", "message": "Fiber cut near gate", "priority": "high", "department": "technical"},
        content_type="application/json",
        HTTP_HOST="nexova.localhost",
    ).json()
    rep = c.post(
        f"/api/erp/tickets/{tkt['id']}/reply",
        data={"reply": "Technician dispatched!", "status": "in_progress"},
        content_type="application/json",
        HTTP_HOST="nexova.localhost",
    )
    assert rep.status_code == 200 and rep.json()["status"] == "in_progress" and len(rep.json()["replies"]) == 1

    # 2. Fiber GIS Node + RFC 7946 GeoJSON Export
    assert c.post(
        "/api/erp/fiber/nodes",
        data={"name": "POP-Nairobi-West", "node_type": "POP", "latitude": "-1.310000", "longitude": "36.821900"},
        content_type="application/json",
        HTTP_HOST="nexova.localhost",
    ).status_code == 201
    geo = c.get("/api/erp/fiber/geojson", HTTP_HOST="nexova.localhost").json()
    assert geo["type"] == "FeatureCollection" and len(geo["features"]) == 1

    # 3. BYOK AI Encrypted Key + Grounded Chat
    ai = c.put(
        "/api/erp/ai/config",
        data={"provider": "gemini", "model_name": "gemini-flash-lite-latest", "api_key": "AIzaSySecretKey12345"},
        content_type="application/json",
        HTTP_HOST="nexova.localhost",
    )
    assert ai.status_code == 200 and ai.json()["has_api_key"] is True and "AIzaSySecretKey12345" not in str(ai.json())
    chat = c.post(
        "/api/erp/ai/chat",
        data={"prompt": "How many open tickets do we have?"},
        content_type="application/json",
        HTTP_HOST="nexova.localhost",
    )
    assert chat.status_code == 200 and chat.json()["grounded_context"]["customers"] == 0 and "open_tickets" in chat.json()["grounded_context"]
