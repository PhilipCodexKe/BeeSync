"""
Fortress Multi-Tenant Isolation Tests.

Verifies:
1. ORM fail-closed isolation (unset context returns 0 rows; Tenant A never sees Tenant B).
2. AES-256-GCM envelope encryption cross-tenant AAD rejection.
3. HTTP subdomain isolation (Tenant A session cookie is rejected on Tenant B subdomain).
4. Kernel-level PostgreSQL Row-Level Security (raw SQL isolation) when running on PostgreSQL.
"""
from __future__ import annotations

import pytest
from cryptography.exceptions import InvalidTag
from django.db import connection
from django.test import Client

from apps.iam.models import AuditLog, User
from apps.tenancy.rls import clear_tenant_context, is_postgresql, tenant_context


def test_orm_fail_closed_and_cross_tenant_isolation(tenants, nexova_users, alpha_admin):
    nexova, alpha = tenants

    # 1. Fail-closed when no tenant_context is active
    with clear_tenant_context():
        assert User.objects.count() == 0
        assert AuditLog.objects.count() == 0

    # 2. Nexova sees ONLY Nexova's 2 users
    with tenant_context(nexova.id):
        usernames = sorted(User.objects.values_list("username", flat=True))
        assert usernames == ["admin", "viewer"]
        assert not User.objects.filter(id=alpha_admin.id).exists()

    # 3. Alpha sees ONLY Alpha's 1 user (even though both tenants share username='admin'!)
    with tenant_context(alpha.id):
        usernames = list(User.objects.values_list("username", flat=True))
        assert usernames == ["admin"]
        assert User.objects.get(username="admin").id == alpha_admin.id


def test_envelope_encryption_blocks_cross_tenant_decryption(tenants):
    nexova, alpha = tenants
    secret = "mikrotik-api-super-secret-9988"

    token = nexova.encrypt_secret(secret, context="router_api")
    assert token != secret
    assert nexova.decrypt_secret(token, context="router_api") == secret

    # Wrong context AAD must fail
    with pytest.raises(InvalidTag):
        nexova.decrypt_secret(token, context="mpesa_key")

    # Another tenant attempting to decrypt Tenant A's blob MUST fail
    with pytest.raises(InvalidTag):
        alpha.decrypt_secret(token, context="router_api")


def test_http_session_cannot_cross_tenant_subdomains(tenants, nexova_users, alpha_admin):
    nexova, alpha = tenants
    client = Client()

    # Log in on nexova.localhost
    res = client.post(
        "/api/auth/login",
        data={"username": "admin", "password": "SuperSecretPassword123!"},
        content_type="application/json",
        HTTP_HOST="nexova.localhost",
    )
    assert res.status_code == 200
    assert res.json()["user"]["username"] == "admin"

    # Authenticated on nexova.localhost
    me_nexova = client.get("/api/auth/me", HTTP_HOST="nexova.localhost")
    assert me_nexova.status_code == 200

    # Reusing the exact same cookie on alpha.localhost MUST be rejected & flushed!
    me_alpha = client.get("/api/auth/me", HTTP_HOST="alpha.localhost")
    assert me_alpha.status_code == 401


@pytest.mark.skipif(not is_postgresql(), reason="Kernel raw-SQL RLS test requires PostgreSQL")
def test_postgres_kernel_rls_blocks_raw_sql_leaks(tenants, nexova_users, alpha_admin):
    nexova, alpha = tenants

    with clear_tenant_context():
        with connection.cursor() as cur:
            cur.execute("SELECT COUNT(*) FROM iam_user")
            assert cur.fetchone()[0] == 0

    with tenant_context(nexova.id):
        with connection.cursor() as cur:
            cur.execute("SELECT id FROM iam_user")
            ids = {row[0] for row in cur.fetchall()}
            assert alpha_admin.id not in ids
            assert len(ids) == 2
