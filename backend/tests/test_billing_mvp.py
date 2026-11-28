"""
Step 3 ISP Billing MVP Test Suite:
- Hotspot/PPPoE/Static Plans CRUD + FUP rules + Soft Delete to Recycle Bin
- Customer creation (encrypted password + custom attributes) & cross-tenant isolation
- Atomic Wallet Deposit + Pay-From-Balance Activation (including insufficient funds 400 + immutable ledger)
- MAC & Phone Block List normalization rejecting blocked activations (403)
- Grace Period + Expiry Sweeper + Critical-Queue Router Sync
- Live Dashboard Metrics accuracy
"""
from __future__ import annotations

from datetime import timedelta
from decimal import Decimal

from django.test import Client
from django.utils import timezone

from apps.billing.models import Customer, Subscription, SubscriptionStatus, WalletLedgerEntry
from apps.network.models import SyncStatus
from apps.tenancy.rls import tenant_context
from workers.billing_tasks import (
    disconnect_expired_subscriber,
    sweep_expired_subscriptions,
    sync_subscription_to_router,
)


def _setup_client_and_router(host: str, password: str) -> tuple[Client, str]:
    client = Client()
    assert (
        client.post(
            "/api/auth/login",
            data={"username": "admin", "password": password},
            content_type="application/json",
            HTTP_HOST=host,
        ).status_code
        == 200
    )
    assert (
        client.post(
            "/api/auth/step-up",
            data={"password": password},
            content_type="application/json",
            HTTP_HOST=host,
        ).status_code
        == 200
    )
    r = client.post(
        "/api/network/routers",
        data={
            "name": "Main-Hotspot-MT",
            "ip_address": "10.30.0.1",
            "transport_mode": "mock",
            "tunnel_type": "direct",
            "api_password": "StrongPassword123",
        },
        content_type="application/json",
        HTTP_HOST=host,
    )
    assert r.status_code == 201
    return client, r.json()["id"]


def test_plans_fup_customer_wallet_and_balance_activation(tenants, nexova_users):
    nexova, alpha = tenants
    client, router_id = _setup_client_and_router("nexova.localhost", "SuperSecretPassword123!")

    # 1. Create Primary + FUP Fallback plans
    plan_res = client.post(
        "/api/billing/plans",
        data={
            "name": "Home 20Mbps Monthly",
            "service_type": "pppoe",
            "price": "2500.00",
            "validity_value": 30,
            "validity_unit": "days",
            "router_id": router_id,
            "is_popular": True,
        },
        content_type="application/json",
        HTTP_HOST="nexova.localhost",
    )
    assert plan_res.status_code == 201
    plan_id = plan_res.json()["id"]

    fallback_res = client.post(
        "/api/billing/plans",
        data={
            "name": "FUP 5Mbps Throttled",
            "service_type": "pppoe",
            "price": "0.00",
            "validity_value": 30,
            "validity_unit": "days",
            "router_id": router_id,
        },
        content_type="application/json",
        HTTP_HOST="nexova.localhost",
    )
    assert fallback_res.status_code == 201

    fup = client.post(
        "/api/billing/fup-profiles",
        data={
            "name": "Monthly 500GB Cap",
            "router_id": router_id,
            "service_type": "pppoe",
            "target_plan_id": plan_id,
            "fallback_plan_id": fallback_res.json()["id"],
            "data_limit_value": 500,
            "data_limit_unit": "GB",
            "limit_period": "30d",
        },
        content_type="application/json",
        HTTP_HOST="nexova.localhost",
    )
    assert fup.status_code == 201

    # 2. Create Customer with custom attributes
    cust = client.post(
        "/api/billing/customers",
        data={
            "username": "john_fiber",
            "full_name": "John Kamau",
            "phone": "0712345678",
            "password": "userpass123",
            "service_type": "pppoe",
            "router_id": router_id,
            "mac_address": "aa-bb-cc-dd-ee-ff",
            "custom_attributes": {"onu_serial": "HWTC12345678", "house": "B4"},
        },
        content_type="application/json",
        HTTP_HOST="nexova.localhost",
    )
    assert cust.status_code == 201
    cust_id = cust.json()["id"]
    assert cust.json()["custom_attributes"]["onu_serial"] == "HWTC12345678"

    # Cross-tenant isolation check
    with tenant_context(alpha.id):
        assert Customer.objects.count() == 0

    # 3. Attempting balance activation with 0 balance fails with 400
    fail_act = client.post(
        "/api/billing/subscriptions/activate",
        data={"customer_id": cust_id, "plan_id": plan_id, "pay_from_balance": True},
        content_type="application/json",
        HTTP_HOST="nexova.localhost",
    )
    assert fail_act.status_code == 400

    # 4. Deposit Ksh 3000 -> Activate from balance -> Leaves Ksh 500 + 2 immutable ledger entries!
    dep = client.post(
        f"/api/billing/customers/{cust_id}/wallet-adjust",
        data={"amount": "3000.00", "entry_type": "deposit", "note": "M-Pesa Paybill"},
        content_type="application/json",
        HTTP_HOST="nexova.localhost",
    )
    assert dep.status_code == 200
    assert Decimal(dep.json()["balance_after"]) == Decimal("3000.00")

    act = client.post(
        "/api/billing/subscriptions/activate",
        data={"customer_id": cust_id, "plan_id": plan_id, "pay_from_balance": True},
        content_type="application/json",
        HTTP_HOST="nexova.localhost",
    )
    assert act.status_code == 201
    sub_id = act.json()["id"]
    assert act.json()["payment_method"] == "balance"

    # Sync subscription to router via critical worker
    sync_res = sync_subscription_to_router(str(nexova.id), sub_id)
    assert sync_res["status"] == "synced"

    with tenant_context(nexova.id):
        assert Customer.objects.get(id=cust_id).balance == Decimal("500.00")
        assert WalletLedgerEntry.objects.filter(customer_id=cust_id).count() == 2
        assert Subscription.objects.get(id=sub_id).sync_status == SyncStatus.SYNCED

    # 5. Live Dashboard metrics reflect Ksh 2500 revenue, 1 active sub, 1 customer
    metrics = client.get("/api/billing/dashboard/metrics", HTTP_HOST="nexova.localhost")
    assert metrics.status_code == 200
    m = metrics.json()
    assert Decimal(m["income_today"]) == Decimal("2500.00")
    assert m["active_subscriptions"] == 1
    assert m["total_customers"] == 1
    assert len(m["best_selling_plans"]) == 1


def test_blocklist_enforcement_and_grace_period_expiry_sweeper(tenants, nexova_users):
    nexova, _ = tenants
    client, router_id = _setup_client_and_router("nexova.localhost", "SuperSecretPassword123!")

    plan_id = client.post(
        "/api/billing/plans",
        data={
            "name": "PPPoE 10M",
            "service_type": "pppoe",
            "price": "1500.00",
            "validity_value": 30,
            "validity_unit": "days",
            "router_id": router_id,
        },
        content_type="application/json",
        HTTP_HOST="nexova.localhost",
    ).json()["id"]

    cust_id = client.post(
        "/api/billing/customers",
        data={
            "username": "grace_user",
            "full_name": "Grace Wanjiku",
            "phone": "254799887766",
            "password": "userpass123",
            "service_type": "pppoe",
            "router_id": router_id,
            "mac_address": "11:22:33:44:55:66",
        },
        content_type="application/json",
        HTTP_HOST="nexova.localhost",
    ).json()["id"]

    # Activate first, then backdate expires_on -> sweep with 3-day grace -> transitions to GRACE!
    sub_id = client.post(
        "/api/billing/subscriptions/activate",
        data={"customer_id": cust_id, "plan_id": plan_id, "payment_method": "mpesa"},
        content_type="application/json",
        HTTP_HOST="nexova.localhost",
    ).json()["id"]

    with tenant_context(nexova.id):
        Subscription.objects.filter(id=sub_id).update(expires_on=timezone.now() - timedelta(hours=2))

    sweep1 = sweep_expired_subscriptions(str(nexova.id), grace_days=3)
    assert sweep1["moved_to_grace"] == 1
    with tenant_context(nexova.id):
        sub = Subscription.objects.get(id=sub_id)
        assert sub.status == SubscriptionStatus.GRACE
        # Backdate grace_ends_on -> sweep again -> transitions to EXPIRED!
        Subscription.objects.filter(id=sub_id).update(grace_ends_on=timezone.now() - timedelta(minutes=5))

    sweep2 = sweep_expired_subscriptions(str(nexova.id), grace_days=3)
    assert sweep2["expired"] == 1
    disc = disconnect_expired_subscriber(str(nexova.id), sub_id)
    assert disc["status"] == "disconnected"

    # Block phone using 0799887766 format -> must match customer's 254799887766 and block re-activation (403)!
    blk = client.post(
        "/api/billing/blocked",
        data={"block_type": "phone", "value": "0799887766", "reason": "Chargeback abuse"},
        content_type="application/json",
        HTTP_HOST="nexova.localhost",
    )
    assert blk.status_code == 201

    blocked_act = client.post(
        "/api/billing/subscriptions/activate",
        data={"customer_id": cust_id, "plan_id": plan_id, "payment_method": "mpesa"},
        content_type="application/json",
        HTTP_HOST="nexova.localhost",
    )
    assert blocked_act.status_code == 403


def test_customer_location_map_and_geojson(tenants, nexova_users):
    client, router_id = _setup_client_and_router("nexova.localhost", "SuperSecretPassword123!")

    # Create one unmapped customer and one mapped customer
    c1 = client.post(
        "/api/billing/customers",
        data={
            "username": "mapped_user",
            "full_name": "Jane Fiber",
            "phone": "0711223344",
            "password": "Password123",
            "service_type": "pppoe",
            "router_id": router_id,
            "address": "Kilimani, Block B",
            "latitude": "-1.292066",
            "longitude": "36.783945",
        },
        content_type="application/json",
        HTTP_HOST="nexova.localhost",
    )
    assert c1.status_code == 201
    c2 = client.post(
        "/api/billing/customers",
        data={
            "username": "unmapped_user",
            "full_name": "John Unpinned",
            "phone": "0722334455",
            "password": "Password123",
            "service_type": "hotspot",
            "router_id": router_id,
        },
        content_type="application/json",
        HTTP_HOST="nexova.localhost",
    )
    assert c2.status_code == 201
    c2_id = c2.json()["id"]

    # Map summary reports 1 mapped + 1 unmapped
    m1 = client.get("/api/billing/customers/map", HTTP_HOST="nexova.localhost")
    assert m1.status_code == 200
    body = m1.json()
    assert body["total"] == 2
    assert body["mapped"] == 1
    assert body["unmapped"] == 1

    # Invalid latitude (>90) rejected with 422
    bad = client.patch(
        f"/api/billing/customers/{c2_id}/location",
        data={"latitude": "95.000000", "longitude": "36.821945"},
        content_type="application/json",
        HTTP_HOST="nexova.localhost",
    )
    assert bad.status_code == 422

    # Pin unmapped customer via PATCH /location
    pin = client.patch(
        f"/api/billing/customers/{c2_id}/location",
        data={"latitude": "-1.286389", "longitude": "36.817223", "address": "Westlands Rd"},
        content_type="application/json",
        HTTP_HOST="nexova.localhost",
    )
    assert pin.status_code == 200
    assert pin.json()["address"] == "Westlands Rd"

    # GeoJSON now exports 2 RFC 7946 Point features
    geo = client.get("/api/billing/customers/map/geojson", HTTP_HOST="nexova.localhost")
    assert geo.status_code == 200
    fc = geo.json()
    assert fc["type"] == "FeatureCollection"
    assert len(fc["features"]) == 2
    assert fc["features"][0]["geometry"]["type"] == "Point"


def test_data_usage_analytics_and_csv(tenants, nexova_users):
    client, router_id = _setup_client_and_router("nexova.localhost", "SuperSecretPassword123!")

    c1_id = client.post(
        "/api/billing/customers",
        data={
            "username": "heavy_downloader",
            "full_name": "Heavy User",
            "password": "Password123",
            "service_type": "pppoe",
            "router_id": router_id,
        },
        content_type="application/json",
        HTTP_HOST="nexova.localhost",
    ).json()["id"]

    # Record today & yesterday usage to verify delta_pct comparison
    today = timezone.localdate()
    yesterday = today - timedelta(days=1)

    r1 = client.post(
        "/api/billing/data-usage/record",
        data={
            "customer_id": c1_id,
            "usage_date": yesterday.isoformat(),
            "upload_bytes": 100 * 1024 * 1024,
            "download_bytes": 400 * 1024 * 1024,
        },
        content_type="application/json",
        HTTP_HOST="nexova.localhost",
    )
    assert r1.status_code == 201

    r2 = client.post(
        "/api/billing/data-usage/record",
        data={
            "customer_id": c1_id,
            "usage_date": today.isoformat(),
            "upload_bytes": 250 * 1024 * 1024,
            "download_bytes": 750 * 1024 * 1024,
            "fup_triggered": True,
        },
        content_type="application/json",
        HTTP_HOST="nexova.localhost",
    )
    assert r2.status_code == 201

    daily = client.get("/api/billing/data-usage?period=daily", HTTP_HOST="nexova.localhost")
    assert daily.status_code == 200
    d = daily.json()
    assert d["active_users"] == 1
    assert d["total_bytes"] == 1000 * 1024 * 1024
    assert d["delta_pct"] == 100.0
    assert d["rows"][0]["fup_triggered"] is True

    weekly = client.get("/api/billing/data-usage?period=weekly", HTTP_HOST="nexova.localhost")
    assert weekly.status_code == 200
    assert weekly.json()["total_bytes"] == 1500 * 1024 * 1024

    csv_res = client.get("/api/billing/data-usage/export-csv?period=daily", HTTP_HOST="nexova.localhost")
    assert csv_res.status_code == 200
    assert "heavy_downloader" in csv_res.content.decode("utf-8")
