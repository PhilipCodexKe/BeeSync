"""
Step 5 Test Suite — Vouchers + Agent Float, IP/TV Binding + Troubleshooter,
Outage Compensation, Loyalty Points Redemption, 1-Click Diagnostics & Recycle Bin Restore.
"""
from __future__ import annotations

from datetime import timedelta
from decimal import Decimal
from django.test import Client
from django.utils import timezone

from apps.billing.models import Customer, Subscription
from apps.growth.models import Voucher, VoucherStatus
from apps.tenancy.rls import tenant_context


def _setup_env(host: str, password: str) -> tuple[Client, str, str, str]:
    c = Client()
    assert c.post("/api/auth/login", data={"username": "admin", "password": password}, content_type="application/json", HTTP_HOST=host).status_code == 200
    assert c.post("/api/auth/step-up", data={"password": password}, content_type="application/json", HTTP_HOST=host).status_code == 200
    rid = c.post(
        "/api/network/routers",
        data={"name": "Growth-MT", "ip_address": "10.70.0.1", "transport_mode": "mock", "tunnel_type": "direct", "api_password": "StrongPassword123"},
        content_type="application/json",
        HTTP_HOST=host,
    ).json()["id"]
    pid = c.post(
        "/api/billing/plans",
        data={"name": "Daily 50", "service_type": "hotspot", "price": "50.00", "validity_value": 24, "validity_unit": "hrs", "router_id": rid},
        content_type="application/json",
        HTTP_HOST=host,
    ).json()["id"]
    cid = c.post(
        "/api/billing/customers",
        data={"username": "loyal_user", "full_name": "Loyal User", "phone": "0712111333", "password": "pass1234", "router_id": rid},
        content_type="application/json",
        HTTP_HOST=host,
    ).json()["id"]
    return c, rid, pid, cid


def test_vouchers_agent_float_and_redemption(tenants, nexova_users):
    nexova, _ = tenants
    c, _, plan_id, cust_id = _setup_env("nexova.localhost", "SuperSecretPassword123!")

    # Create Voucher Agent & top up float Ksh 500 with 10% commission
    agent = c.post(
        "/api/iam/users",
        data={"username": "agent_kiosk", "full_name": "Kiosk Reseller", "password": "AgentPassword123!", "role": "agent"},
        content_type="application/json",
        HTTP_HOST="nexova.localhost",
    ).json()
    topup = c.post(
        f"/api/growth/agents/{agent['id']}/top-up",
        data={"amount": "500.00", "commission_pct": "10.00"},
        content_type="application/json",
        HTTP_HOST="nexova.localhost",
    )
    assert topup.status_code == 200
    assert Decimal(topup.json()["float_balance"]) == Decimal("500.00")

    # Generate 5 vouchers of Ksh 50 (= 250 gross, 10% comm = 25, net cost = 225 -> float left 275!)
    gen = c.post(
        "/api/growth/vouchers/generate",
        data={"plan_id": plan_id, "quantity": 5, "voucher_format": "uppercase", "prefix": "BS-", "code_length": 6, "agent_user_id": agent["id"]},
        content_type="application/json",
        HTTP_HOST="nexova.localhost",
    )
    assert gen.status_code == 201
    code = gen.json()[0]["code"]
    assert code.startswith("BS-")

    # Print HTML cards works
    pr = c.get("/api/growth/vouchers/print-html?per_line=3", HTTP_HOST="nexova.localhost")
    assert pr.status_code == 200 and code in pr.content.decode()

    # Redeem voucher -> marks USED & creates active Subscription!
    red = c.post(
        "/api/growth/vouchers/redeem",
        data={"code": code, "customer_id": cust_id},
        content_type="application/json",
        HTTP_HOST="nexova.localhost",
    )
    assert red.status_code == 200
    with tenant_context(nexova.id):
        assert Voucher.objects.get(code=code).status == VoucherStatus.USED
        assert Subscription.objects.filter(customer_id=cust_id).count() == 1


def test_tv_binding_compensation_loyalty_diagnostics_and_recycle_restore(tenants, nexova_users):
    nexova, _ = tenants
    c, rid, pid, cid = _setup_env("nexova.localhost", "SuperSecretPassword123!")

    # 1. TV Binding + 4-Check Troubleshooter
    b = c.post(
        "/api/growth/bindings",
        data={"router_id": rid, "customer_id": cid, "device_name": "Living Room TV", "mac_address": "aa-bb-cc-11-22-33", "download_rate": "5M", "upload_rate": "5M"},
        content_type="application/json",
        HTTP_HOST="nexova.localhost",
    )
    assert b.status_code == 201
    tr = c.post(
        "/api/growth/bindings/troubleshoot",
        data={"router_id": rid, "mac_address": "aabbcc112233"},
        content_type="application/json",
        HTTP_HOST="nexova.localhost",
    )
    assert tr.status_code == 200 and all(chk["passed"] for chk in tr.json())

    # 2. Outage Compensation extends active subscription by 120 mins
    sub = c.post(
        "/api/billing/subscriptions/activate",
        data={"customer_id": cid, "plan_id": pid},
        content_type="application/json",
        HTTP_HOST="nexova.localhost",
    ).json()
    orig_exp = sub["expires_on"]
    now = timezone.now()
    comp = c.post(
        "/api/growth/compensate/apply",
        data={
            "outage_start": (now - timedelta(hours=1)).isoformat(),
            "outage_end": (now + timedelta(hours=1)).isoformat(),
            "add_minutes": 120,
            "reason": "Fiber cut",
            "notify_sms": True,
        },
        content_type="application/json",
        HTTP_HOST="nexova.localhost",
    )
    assert comp.status_code == 200
    with tenant_context(nexova.id):
        assert Subscription.objects.get(id=sub["id"]).expires_on.isoformat() != orig_exp

    # 3. Loyalty Points: award 15 pts -> redeem 10-pt reward -> generates LOY- voucher!
    rew = c.post(
        "/api/growth/loyalty/rewards",
        data={"router_id": rid, "plan_id": pid, "threshold_points": 10},
        content_type="application/json",
        HTTP_HOST="nexova.localhost",
    ).json()
    assert c.post("/api/growth/loyalty/award", data={"customer_id": cid, "points": 15, "spend_amount": "1500.00"}, content_type="application/json", HTTP_HOST="nexova.localhost").status_code == 200
    v_out = c.post("/api/growth/loyalty/redeem", data={"customer_id": cid, "reward_id": rew["id"]}, content_type="application/json", HTTP_HOST="nexova.localhost")
    assert v_out.status_code == 200 and v_out.json()["code"].startswith("LOY-")

    # 4. 1-Click Diagnostic Runner
    diag = c.post(
        "/api/growth/diagnostics/run",
        data={"router_id": rid, "tool_key": "hotspot_tunneling", "apply_fix": True},
        content_type="application/json",
        HTTP_HOST="nexova.localhost",
    )
    assert diag.status_code == 200 and diag.json()["overall_ok"] is True

    # 5. Recycle Bin Restore restores soft-deleted customer!
    assert c.delete(f"/api/billing/customers/{cid}", HTTP_HOST="nexova.localhost").status_code == 200
    bin_items = c.get("/api/iam/recycle-bin?entity_type=customer", HTTP_HOST="nexova.localhost").json()
    assert len(bin_items) == 1
    assert c.post(f"/api/iam/recycle-bin/{bin_items[0]['id']}/restore", HTTP_HOST="nexova.localhost").status_code == 200
    with tenant_context(nexova.id):
        assert Customer.objects.get(id=cid).deleted_at is None
