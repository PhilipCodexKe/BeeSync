"""
Tenant public metadata endpoint (branding, currency, timezone — never secrets).
"""
from __future__ import annotations

from django.http import HttpRequest
from ninja import Router, Schema

tenant_router = Router()


class TenantInfoOut(Schema):
    id: str
    slug: str
    name: str
    currency_code: str
    country_phone_code: str
    timezone: str
    branding: dict


@tenant_router.get("/info", response=TenantInfoOut, auth=None)
def get_tenant_info(request: HttpRequest) -> TenantInfoOut:
    tenant = request.tenant  # type: ignore[attr-defined]
    return TenantInfoOut(
        id=str(tenant.id),
        slug=tenant.slug,
        name=tenant.name,
        currency_code=tenant.currency_code,
        country_phone_code=tenant.country_phone_code,
        timezone=tenant.timezone,
        branding=tenant.branding_json or {},
    )
