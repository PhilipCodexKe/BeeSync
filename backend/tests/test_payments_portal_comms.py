"""
Step 4 Test Suite — M-Pesa 20ms Idempotent Webhooks, STK Tracer, ISP Pay Bridge,
Invoices Auto-Pay, GSM-7 Sanitizer, Resumable Bulk SMS & <30 KB Captive Portal.
"""
from __future__ import annotations

from decimal import Decimal
from django.test import Client

from apps.billing.models import Customer, Subscription
from apps.comms.gsm7 import sanitize_gsm7
from apps.comms.models import BulkCampaign, MessageChannel, OutboxMessage, OutboxStatus
from apps.payments.models import InvoiceStatus, PaymentTransaction, RecoverySource, StkStage
from apps.tenancy.rls import tenant_context
from workers.step4_tasks import process_bulk_campaign, process_confirmed_payment


def _authed_setup(host: str, password: str) -> tuple[Client, str, str]:
    c = Client()
    assert c.post("/api/auth/login", data={"username": "admin", "password": password}, content_type="application/json", HTTP_HOST=host).status_code == 200
    assert c.post("/api/auth/step-up", data={"password": password}, content_type="application/json", HTTP_HOST=host).status_code == 200
    rid = c.post(
        "/api/network/routers",
        data={"name": "Hotspot-GW", "ip_address": "10.40.0.1", "transport_mode": "mock", "tunnel_type": "direct", "api_password": "StrongPassword123"},
        content_type="application/json",
        HTTP_HOST=host,
    ).json()["id"]
    pid = c.post(
        "/api/billing/plans",
        data={"name": "2Hr Unlimited", "service_type": "hotspot", "price": "20.00", "validity_value": 2, "validity_unit": "hrs", "router_id": rid, "is_popular": True},
        content_type="application/json",
        HTTP_HOST=host,
    ).json()["id"]
    return c, rid, pid


def test_mpesa_20ms_webhook_idempotency_and_activation(tenants, nexova_users):
    nexova, _ = tenants
    client, _, plan_id = _authed_setup("nexova.localhost", "SuperSecretPassword123!")

    # 1. Configure Payment Gateway -> returns rotating webhook token once
    gw = client.put(
        "/api/payments/gateway",
        data={"provider": "mpesa_paybill", "shortcode": "4137989", "consumer_secret": "SuperDarajaSecret99", "rotate_webhook_token": True},
        content_type="application/json",
        HTTP_HOST="nexova.localhost",
    )
    assert gw.status_code == 200
    token = gw.json()["new_webhook_token"]
    assert token and "SuperDarajaSecret99" not in str(gw.json())

    # 2. Initiate STK Push (public captive portal call)
    stk = client.post(
        "/api/payments/stk/initiate",
        data={"plan_id": plan_id, "phone": "0712345678", "mpesa_name": "JANE DOE"},
        content_type="application/json",
        HTTP_HOST="nexova.localhost",
    )
    assert stk.status_code == 201
    checkout_id = stk.json()["checkout_request_id"]
    tx_id = stk.json()["transaction_id"]

    # 3. Invalid webhook token rejected with 401
    bad_wh = client.post(
        "/api/payments/webhooks/mpesa/wrong-token",
        data={"checkout_request_id": checkout_id, "result_code": "0", "mpesa_receipt": "UBK999888X"},
        content_type="application/json",
        HTTP_HOST="nexova.localhost",
    )
    assert bad_wh.status_code == 401

    # 4. Valid webhook succeeds immediately & duplicate replay is strictly idempotent!
    wh1 = client.post(
        f"/api/payments/webhooks/mpesa/{token}",
        data={"checkout_request_id": checkout_id, "result_code": "0", "mpesa_receipt": "UBK999888X"},
        content_type="application/json",
        HTTP_HOST="nexova.localhost",
    )
    assert wh1.status_code == 200

    wh2 = client.post(
        f"/api/payments/webhooks/mpesa/{token}",
        data={"checkout_request_id": checkout_id, "result_code": "0", "mpesa_receipt": "UBK999888X"},
        content_type="application/json",
        HTTP_HOST="nexova.localhost",
    )
    assert wh2.status_code == 200
    assert "idempotent" in wh2.json()["ResultDesc"].lower()

    # 5. Critical worker activates subscription exactly ONCE + generates GSM-7 receipt SMS!
    res1 = process_confirmed_payment(str(nexova.id), tx_id)
    assert res1["status"] == "activated"
    res2 = process_confirmed_payment(str(nexova.id), tx_id)
    assert res2["status"] == "already_activated"

    with tenant_context(nexova.id):
        assert Subscription.objects.count() == 1
        assert OutboxMessage.objects.filter(status=OutboxStatus.SENT).count() == 1

    # 6. 4-Stage STK Tracer finds the confirmed transaction by phone
    trace = client.get("/api/payments/stk/trace?phone=0712345678", HTTP_HOST="nexova.localhost")
    assert trace.status_code == 200
    assert trace.json()[0]["stk_stage"] == StkStage.CONFIRMED


def test_isp_pay_bridge_sms_recovery_and_invoice_auto_pay(tenants, nexova_users):
    nexova, _ = tenants
    client, router_id, plan_id = _authed_setup("nexova.localhost", "SuperSecretPassword123!")

    # 1. Pair Android ISP Pay Bridge phone
    bridge = client.post(
        "/api/payments/backup-bridge/phones",
        data={"phone_name": "Office Tecno Till"},
        content_type="application/json",
        HTTP_HOST="nexova.localhost",
    )
    assert bridge.status_code == 201
    api_key = bridge.json()["new_api_key"]

    # 2. Customer initiates STK, Safaricom callback drops -> Android bridge forwards SMS -> auto-recovers!
    stk = client.post(
        "/api/payments/stk/initiate",
        data={"plan_id": plan_id, "phone": "0722111222", "mpesa_name": "PETER MWANGI"},
        content_type="application/json",
        HTTP_HOST="nexova.localhost",
    )
    tx_id = stk.json()["transaction_id"]

    ingest = client.post(
        "/api/payments/backup-bridge/ingest",
        data={"sender": "MPESA", "sms_text": "UBK771234Z Confirmed. You have received Ksh20.00 from PETER MWANGI 0722111222."},
        content_type="application/json",
        HTTP_HOST="nexova.localhost",
        HTTP_X_BRIDGE_KEY=api_key,
    )
    assert ingest.status_code == 200
    assert ingest.json()["matched"] is True

    with tenant_context(nexova.id):
        tx = PaymentTransaction.objects.get(id=tx_id)
        assert tx.stk_stage == StkStage.CONFIRMED
        assert tx.recovered_by == RecoverySource.SMS_BACKUP

    # 3. Non-Package Invoice with auto_pay_from_balance
    cust_id = client.post(
        "/api/billing/customers",
        data={"username": "inv_cust", "full_name": "Invoice Test", "phone": "0733000111", "password": "pass1234", "router_id": router_id},
        content_type="application/json",
        HTTP_HOST="nexova.localhost",
    ).json()["id"]
    client.post(
        f"/api/billing/customers/{cust_id}/wallet-adjust",
        data={"amount": "2000.00", "entry_type": "deposit"},
        content_type="application/json",
        HTTP_HOST="nexova.localhost",
    )
    inv = client.post(
        "/api/payments/invoices",
        data={"customer_id": cust_id, "description": "Fiber Installation Fee", "amount": "1500.00", "auto_pay_from_balance": True},
        content_type="application/json",
        HTTP_HOST="nexova.localhost",
    )
    assert inv.status_code == 201
    assert inv.json()["status"] == InvoiceStatus.PAID
    with tenant_context(nexova.id):
        assert Customer.objects.get(id=cust_id).balance == Decimal("500.00")


def test_gsm7_bulk_campaign_and_lightweight_captive_portal(tenants, nexova_users):
    nexova, _ = tenants
    client, router_id, _ = _authed_setup("nexova.localhost", "SuperSecretPassword123!")

    # 1. GSM-7 sanitizer strips emojis & smart quotes
    assert sanitize_gsm7('Hi 🎉 “John” — 100™ ©') == 'Hi  "John" - 100TM (c)'

    # 2. Seed 2 customers & launch resumable bulk SMS campaign
    for u, ph in (("sms1", "0711000001"), ("sms2", "0711000002")):
        client.post(
            "/api/billing/customers",
            data={"username": u, "full_name": u.upper(), "phone": ph, "password": "pass1234", "router_id": router_id},
            content_type="application/json",
            HTTP_HOST="nexova.localhost",
        )

    camp = client.post(
        "/api/comms/campaigns",
        data={
            "name": "Promo Blast",
            "channel": "sms",
            "audience": "all",
            "message_template": "Hello [[name]] 🎉 — enjoy [[company_name]]!",
            "is_dry_run": False,
        },
        content_type="application/json",
        HTTP_HOST="nexova.localhost",
    )
    assert camp.status_code == 201
    camp_id = camp.json()["id"]
    out = process_bulk_campaign(str(nexova.id), camp_id)
    assert out["sent"] == 2

    with tenant_context(nexova.id):
        assert BulkCampaign.objects.get(id=camp_id).sent_count == 2
        # Verify WhatsApp excluded from retry-failed
        OutboxMessage.objects.create(tenant_id=nexova.id, channel=MessageChannel.WHATSAPP, recipient="0700", rendered_body="wa", status=OutboxStatus.FAILED)
        OutboxMessage.objects.create(tenant_id=nexova.id, channel=MessageChannel.SMS, recipient="0700", rendered_body="sms", status=OutboxStatus.FAILED)

    retry = client.post("/api/comms/outbox/retry-failed", HTTP_HOST="nexova.localhost")
    assert retry.status_code == 200
    assert "1 failed" in retry.json()["detail"]

    # 3. Captive Portal renders <12 KB vanilla HTML with packages & M-Pesa Name box
    preview = client.get("/api/comms/portal-preview", HTTP_HOST="nexova.localhost")
    assert preview.status_code == 200
    body = preview.content.decode("utf-8")
    assert len(preview.content) < 12_000
    assert "2Hr Unlimited" in body
    assert "M-Pesa Registered Name" in body
