"""
Session cookie authentication guard, TOTP 2FA helpers, Step-Up Auth & Audit logger.
"""
from __future__ import annotations

import time
from typing import Any

import pyotp
from django.contrib.sessions.models import Session
from django.http import HttpRequest
from django.utils import timezone
from ninja.errors import HttpError
from ninja.security import SessionAuth

from apps.iam.models import AuditLog, User, UserSession


def get_client_ip(request: HttpRequest) -> str:
    xff = request.META.get("HTTP_X_FORWARDED_FOR")
    if xff:
        return xff.split(",")[0].strip()
    return request.META.get("REMOTE_ADDR", "127.0.0.1")


class TenantSessionAuth(SessionAuth):
    """
    Verifies:
    1. User is authenticated via HttpOnly session cookie.
    2. User belongs to the active request.tenant and is active/not soft-deleted.
    3. The session has not been remotely revoked via 'Log Out All Others'.
    """

    def authenticate(self, request: HttpRequest, key: str | None) -> User | None:
        user = getattr(request, "user", None)
        tenant = getattr(request, "tenant", None)
        if not user or not user.is_authenticated or tenant is None:
            return None
        if user.tenant_id != tenant.id or not user.is_active or user.deleted_at is not None:
            return None

        session_key = request.session.session_key
        if session_key:
            sess = UserSession.objects.filter(session_key=session_key).first()
            if sess and sess.revoked_at is not None:
                request.session.flush()
                return None
            if sess:
                UserSession.objects.filter(pk=sess.pk).update(last_seen_at=timezone.now())
        return user


tenant_session_auth = TenantSessionAuth()


def register_user_session(request: HttpRequest, user: User) -> UserSession:
    if not request.session.session_key:
        request.session.save()
    session_key = request.session.session_key
    ip = get_client_ip(request)
    ua = (request.META.get("HTTP_USER_AGENT") or "")[:255]
    sess, _ = UserSession.objects.update_or_create(
        session_key=session_key,
        defaults={
            "tenant_id": user.tenant_id,
            "user": user,
            "ip_address": ip,
            "user_agent": ua,
            "revoked_at": None,
        },
    )
    return sess


def revoke_session_record(sess: UserSession) -> None:
    sess.revoked_at = timezone.now()
    sess.save(update_fields=["revoked_at", "updated_at"])
    Session.objects.filter(session_key=sess.session_key).delete()


def grant_step_up(request: HttpRequest, ttl_seconds: int = 300) -> int:
    until = int(time.time()) + ttl_seconds
    request.session["step_up_until"] = until
    return until


def require_step_up(request: HttpRequest) -> None:
    """Enforce a fresh 5-minute step-up password/2FA confirmation on sensitive routes."""
    until = int(request.session.get("step_up_until") or 0)
    if time.time() > until:
        raise HttpError(
            403,
            "Step-up authentication required. Confirm your password to perform this sensitive action.",
        )


def generate_totp_secret() -> str:
    return pyotp.random_base32()


def verify_totp_code(secret: str, code: str) -> bool:
    totp = pyotp.TOTP(secret)
    return bool(totp.verify(code.strip(), valid_window=1))


def build_totp_uri(secret: str, username: str, tenant_name: str) -> str:
    return pyotp.TOTP(secret).provisioning_uri(
        name=username,
        issuer_name=f"BeeSync ({tenant_name})",
    )


def record_audit(
    request: HttpRequest,
    action: str,
    target_type: str = "",
    target_id: str = "",
    diff: dict[str, Any] | None = None,
    actor: User | None = None,
) -> AuditLog | None:
    tenant = getattr(request, "tenant", None)
    if tenant is None:
        return None
    resolved_actor = actor
    if resolved_actor is None:
        candidate = getattr(request, "auth", None) or getattr(request, "user", None)
        if isinstance(candidate, User):
            resolved_actor = candidate

    return AuditLog.objects.create(
        tenant_id=tenant.id,
        actor=resolved_actor,
        actor_username=resolved_actor.username if resolved_actor else "anonymous",
        action=action,
        target_type=target_type,
        target_id=str(target_id),
        ip_address=get_client_ip(request),
        request_id=getattr(request, "request_id", "") or "",
        diff_json=diff or {},
    )
