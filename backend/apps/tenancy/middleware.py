"""
Request correlation and fail-closed Multi-Tenant RLS Middleware.
"""
from __future__ import annotations

import uuid
from typing import Callable

import structlog
from django.conf import settings
from django.http import HttpRequest, HttpResponse, JsonResponse

from apps.tenancy.models import Tenant
from apps.tenancy.rls import tenant_context

logger = structlog.get_logger(__name__)

# Routes that do not require a tenant context
TENANT_EXEMPT_PREFIXES = (
    "/api/health",
    "/api/openapi.json",
    "/api/docs",
    "/django-admin/",
    "/static/",
)


class RequestCorrelationMiddleware:
    """Attach a unique X-Request-ID to every request and bind it to structured JSON logs."""

    def __init__(self, get_response: Callable[[HttpRequest], HttpResponse]) -> None:
        self.get_response = get_response

    def __call__(self, request: HttpRequest) -> HttpResponse:
        req_id = request.headers.get("X-Request-ID") or uuid.uuid4().hex
        request.request_id = req_id  # type: ignore[attr-defined]
        structlog.contextvars.clear_contextvars()
        structlog.contextvars.bind_contextvars(
            request_id=req_id,
            method=request.method,
            path=request.path,
        )
        response = self.get_response(request)
        response["X-Request-ID"] = req_id
        return response


def resolve_tenant_from_request(request: HttpRequest) -> Tenant | None:
    """
    Resolve active tenant from:
    1. Exact custom_domain match on Host header
    2. Subdomain `<slug>.<BEESYNC_BASE_DOMAIN>` (e.g., `nexova.beesync.com` or `nexova.localhost`)
    3. `X-Tenant-Slug` header ONLY when `BEESYNC_ALLOW_HEADER_TENANT=True` (dev/tests)
    """
    raw_host = request.get_host().split(":")[0].lower().strip()
    base_domain = getattr(settings, "BEESYNC_BASE_DOMAIN", "localhost").lower().strip()

    # 1. Custom domain match
    if raw_host and raw_host not in ("localhost", "127.0.0.1", "testserver", base_domain):
        by_custom = Tenant.objects.filter(custom_domain=raw_host).first()
        if by_custom:
            return by_custom

    # 2. Subdomain match (`<slug>.<base_domain>`)
    suffix = f".{base_domain}"
    if raw_host.endswith(suffix):
        slug = raw_host[: -len(suffix)]
        if slug and "." not in slug:
            return Tenant.objects.filter(slug=slug).first()

    # 3. Dev/test header fallback
    if getattr(settings, "BEESYNC_ALLOW_HEADER_TENANT", False):
        header_slug = (request.headers.get("X-Tenant-Slug") or "").lower().strip()
        if header_slug:
            return Tenant.objects.filter(slug=header_slug).first()

    return None


class TenantRLSMiddleware:
    """
    Resolves the tenant and wraps the entire downstream view execution in
    `tenant_context(tenant.id)`, activating PostgreSQL `SET LOCAL app.current_tenant`.
    """

    def __init__(self, get_response: Callable[[HttpRequest], HttpResponse]) -> None:
        self.get_response = get_response

    def __call__(self, request: HttpRequest) -> HttpResponse:
        request.tenant = None  # type: ignore[attr-defined]

        is_exempt = any(request.path.startswith(p) for p in TENANT_EXEMPT_PREFIXES)
        tenant = resolve_tenant_from_request(request)

        if tenant is None:
            if is_exempt:
                return self.get_response(request)
            return JsonResponse(
                {
                    "error": "tenant_not_found",
                    "detail": "Unknown tenant subdomain. Access via <tenant>.beesync.com.",
                    "request_id": getattr(request, "request_id", None),
                },
                status=404,
            )

        if not tenant.is_active:
            return JsonResponse(
                {
                    "error": "tenant_suspended",
                    "detail": "This tenant workspace is currently suspended.",
                    "request_id": getattr(request, "request_id", None),
                },
                status=403,
            )

        request.tenant = tenant  # type: ignore[attr-defined]
        with tenant_context(tenant.id):
            # Re-bind request.user inside active RLS context if session exists
            if hasattr(request, "session") and "_auth_user_id" in request.session:
                from django.contrib.auth import get_user

                request.user = get_user(request)
                # Ensure session user truly belongs to this tenant!
                if request.user.is_authenticated and getattr(request.user, "tenant_id", None) != tenant.id:
                    request.session.flush()
                    from django.contrib.auth.models import AnonymousUser

                    request.user = AnonymousUser()
            return self.get_response(request)
