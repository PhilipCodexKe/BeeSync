from __future__ import annotations

import pytest
from django.core.cache import cache

from apps.iam.models import Role, User
from apps.tenancy.models import Tenant
from apps.tenancy.rls import tenant_context


@pytest.fixture(autouse=True)
def clear_cache_between_tests():
    cache.clear()
    yield
    cache.clear()


@pytest.fixture
def tenants(db):
    nexova = Tenant.objects.create(slug="nexova", name="Nexova Networks")
    alpha = Tenant.objects.create(slug="alpha", name="Alpha Fiber")
    return nexova, alpha


@pytest.fixture
def nexova_users(tenants):
    nexova, _ = tenants
    with tenant_context(nexova.id):
        admin = User.objects.create_user(
            username="admin",
            password="SuperSecretPassword123!",
            full_name="Nexova Admin",
            role=Role.SUPER_ADMIN,
            is_superuser=True,
        )
        viewer = User.objects.create_user(
            username="viewer",
            password="ViewerSecretPassword123!",
            full_name="Nexova Viewer",
            role=Role.REPORT_VIEWER,
        )
    return admin, viewer


@pytest.fixture
def alpha_admin(tenants):
    _, alpha = tenants
    with tenant_context(alpha.id):
        return User.objects.create_user(
            username="admin",
            password="AlphaSecretPassword123!",
            full_name="Alpha Admin",
            role=Role.SUPER_ADMIN,
            is_superuser=True,
        )
