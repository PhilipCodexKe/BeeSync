"""
Root Django Ninja API — centralized error sanitization, health checks & modular routers.
"""
from __future__ import annotations

import structlog
from django.conf import settings
from django.core.cache import cache
from django.db import connection
from django.http import HttpRequest, HttpResponse
from ninja import NinjaAPI, Schema
from ninja.errors import HttpError, ValidationError

from apps.billing.api import billing_router
from apps.comms.api import comms_router
from apps.erp.api import erp_router
from apps.growth.api import growth_router
from apps.iam.api import auth_router, iam_router
from apps.network.api import network_router
from apps.payments.api import payments_router
from apps.tenancy.api import tenant_router

logger = structlog.get_logger(__name__)

api = NinjaAPI(
    title="BeeSync API",
    version="0.1.0",
    description="Multi-Tenant ISP Billing, RADIUS, Network Automation & Back-Office SaaS API",
    docs_url="/docs" if settings.DEBUG else None,
)


class HealthOut(Schema):
    status: str
    database: str
    database_engine: str
    rls_supported: bool
    cache: str
    tenant_slug: str | None = None


@api.get("/health", response=HealthOut, tags=["System"], auth=None)
def health_check(request: HttpRequest) -> HealthOut:
    """Lightweight health check — touches ONLY PostgreSQL and Cache/Redis."""
    db_status = "ok"
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
    except Exception:
        db_status = "error"

    cache_status = "ok"
    try:
        cache.set("beesync:health", "1", timeout=5)
        if cache.get("beesync:health") != "1":
            cache_status = "degraded"
    except Exception:
        cache_status = "error"

    tenant = getattr(request, "tenant", None)
    engine = connection.vendor
    return HealthOut(
        status="ok" if db_status == "ok" and cache_status == "ok" else "degraded",
        database=db_status,
        database_engine=engine,
        rls_supported=(engine == "postgresql"),
        cache=cache_status,
        tenant_slug=tenant.slug if tenant else None,
    )


@api.exception_handler(HttpError)
def handle_http_error(request: HttpRequest, exc: HttpError) -> HttpResponse:
    return api.create_response(
        request,
        {
            "error": "http_error",
            "detail": exc.message,
            "request_id": getattr(request, "request_id", None),
        },
        status=exc.status_code,
    )


@api.exception_handler(ValidationError)
def handle_validation_error(request: HttpRequest, exc: ValidationError) -> HttpResponse:
    return api.create_response(
        request,
        {
            "error": "validation_error",
            "detail": exc.errors,
            "request_id": getattr(request, "request_id", None),
        },
        status=422,
    )


@api.exception_handler(Exception)
def handle_unexpected_error(request: HttpRequest, exc: Exception) -> HttpResponse:
    """Fortress rule: NEVER leak raw stack traces, SQL, or internal IPs to clients."""
    request_id = getattr(request, "request_id", None)
    logger.exception("unhandled_api_exception", request_id=request_id)
    return api.create_response(
        request,
        {
            "error": "internal_server_error",
            "detail": "An unexpected error occurred. Reference the request_id if contacting support.",
            "request_id": request_id,
        },
        status=500,
    )


# Mount modular domain routers
api.add_router("/tenant", tenant_router, tags=["Tenant"])
api.add_router("/auth", auth_router, tags=["Authentication"])
api.add_router("/iam", iam_router, tags=["IAM & RBAC"])
api.add_router("/network", network_router, tags=["Network & MikroTik"])
api.add_router("/billing", billing_router, tags=["Plans, Customers & Activations"])
api.add_router("/payments", payments_router, tags=["Payments, STK & Invoices"])
api.add_router("/comms", comms_router, tags=["Messaging & Captive Portal"])
api.add_router("/growth", growth_router, tags=["Vouchers, Bindings, Loyalty & Diagnostics"])
api.add_router("/erp", erp_router, tags=["Inventory, POS, CRM, Tickets, Fiber GIS & AI"])
