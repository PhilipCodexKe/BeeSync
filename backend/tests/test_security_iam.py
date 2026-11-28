"""
Security hardening tests:
- Argon2id password hashing
- Pydantic extra="forbid" mass-assignment protection
- Brute-force sliding-window rate limiting (429)
- Default-deny RBAC (ReportViewer blocked from user management; SuperAdmin allowed)
- TOTP 2FA setup + login challenge
- Active session revocation ('Log Out All Others')
- Soft-delete moving user to Recycle Bin & writing immutable AuditLog
"""
from __future__ import annotations

import pyotp
from django.test import Client

from apps.iam.models import AuditLog, RecycleBinItem, User
from apps.tenancy.rls import tenant_context


def test_argon2id_password_hashing(tenants, nexova_users):
    admin, _ = nexova_users
    assert admin.password.startswith("argon2$")


def test_extra_fields_forbidden_mass_assignment(tenants, nexova_users):
    client = Client()
    res = client.post(
        "/api/auth/login",
        data={
            "username": "admin",
            "password": "SuperSecretPassword123!",
            "is_superuser": True,  # Malicious extra field
        },
        content_type="application/json",
        HTTP_HOST="nexova.localhost",
    )
    assert res.status_code == 422


def test_login_rate_limiting_returns_429(tenants, nexova_users):
    client = Client()
    for _ in range(5):
        res = client.post(
            "/api/auth/login",
            data={"username": "admin", "password": "WrongPassword!"},
            content_type="application/json",
            HTTP_HOST="nexova.localhost",
        )
        assert res.status_code == 401

    # 6th attempt within 15 minutes must be blocked with 429
    blocked = client.post(
        "/api/auth/login",
        data={"username": "admin", "password": "SuperSecretPassword123!"},
        content_type="application/json",
        HTTP_HOST="nexova.localhost",
    )
    assert blocked.status_code == 429


def test_rbac_default_deny_and_user_lifecycle(tenants, nexova_users):
    nexova, _ = tenants

    # 1. ReportViewer is DENIED user management
    viewer_client = Client()
    r = viewer_client.post(
        "/api/auth/login",
        data={"username": "viewer", "password": "ViewerSecretPassword123!"},
        content_type="application/json",
        HTTP_HOST="nexova.localhost",
    )
    assert r.status_code == 200
    assert viewer_client.get("/api/iam/users", HTTP_HOST="nexova.localhost").status_code == 403

    # 2. SuperAdmin can create, list, and soft-delete a staff user into Recycle Bin
    admin_client = Client()
    assert (
        admin_client.post(
            "/api/auth/login",
            data={"username": "admin", "password": "SuperSecretPassword123!"},
            content_type="application/json",
            HTTP_HOST="nexova.localhost",
        ).status_code
        == 200
    )

    created = admin_client.post(
        "/api/iam/users",
        data={
            "username": "tech1",
            "full_name": "Field Tech One",
            "password": "TechSecretPassword123!",
            "role": "technician",
            "section_permissions": ["dashboard", "network", "fiber_map"],
        },
        content_type="application/json",
        HTTP_HOST="nexova.localhost",
    )
    assert created.status_code == 201
    tech_id = created.json()["id"]
    assert created.json()["effective_permissions"] == ["dashboard", "fiber_map", "network"]

    # Soft delete -> moves to Recycle Bin & logs Audit entry
    deleted = admin_client.delete(f"/api/iam/users/{tech_id}", HTTP_HOST="nexova.localhost")
    assert deleted.status_code == 200

    with tenant_context(nexova.id):
        assert RecycleBinItem.objects.filter(entity_type="admin_user", entity_id=tech_id).exists()
        assert AuditLog.objects.filter(action="iam.user_soft_deleted", target_id=tech_id).exists()


def test_totp_2fa_setup_and_login_flow(tenants, nexova_users):
    client = Client()
    assert (
        client.post(
            "/api/auth/login",
            data={"username": "admin", "password": "SuperSecretPassword123!"},
            content_type="application/json",
            HTTP_HOST="nexova.localhost",
        ).status_code
        == 200
    )

    # Setup & confirm TOTP
    setup = client.post("/api/auth/2fa/setup", HTTP_HOST="nexova.localhost")
    assert setup.status_code == 200
    secret = setup.json()["secret"]

    code = pyotp.TOTP(secret).now()
    confirm = client.post(
        "/api/auth/2fa/confirm",
        data={"code": code},
        content_type="application/json",
        HTTP_HOST="nexova.localhost",
    )
    assert confirm.status_code == 200

    # Logout, then log in again -> must require 2FA challenge
    client.post("/api/auth/logout", HTTP_HOST="nexova.localhost")
    login_res = client.post(
        "/api/auth/login",
        data={"username": "admin", "password": "SuperSecretPassword123!"},
        content_type="application/json",
        HTTP_HOST="nexova.localhost",
    )
    assert login_res.status_code == 200
    assert login_res.json()["requires_2fa"] is True

    # Complete 2FA challenge
    verify_res = client.post(
        "/api/auth/2fa/verify-login",
        data={"code": pyotp.TOTP(secret).now()},
        content_type="application/json",
        HTTP_HOST="nexova.localhost",
    )
    assert verify_res.status_code == 200
    assert verify_res.json()["requires_2fa"] is False
    assert verify_res.json()["user"]["is_2fa_enabled"] is True


def test_logout_other_sessions_revokes_other_device(tenants, nexova_users):
    dev1 = Client()
    dev2 = Client()

    for c in (dev1, dev2):
        assert (
            c.post(
                "/api/auth/login",
                data={"username": "admin", "password": "SuperSecretPassword123!"},
                content_type="application/json",
                HTTP_HOST="nexova.localhost",
            ).status_code
            == 200
        )

    assert dev2.get("/api/auth/me", HTTP_HOST="nexova.localhost").status_code == 200

    # Device 1 revokes all other sessions
    res = dev1.post("/api/iam/sessions/logout-others", HTTP_HOST="nexova.localhost")
    assert res.status_code == 200

    # Device 1 stays authenticated; Device 2 is immediately kicked out!
    assert dev1.get("/api/auth/me", HTTP_HOST="nexova.localhost").status_code == 200
    assert dev2.get("/api/auth/me", HTTP_HOST="nexova.localhost").status_code == 401
