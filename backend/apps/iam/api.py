"""
Django Ninja endpoints for Authentication, 2FA, Step-Up Auth, 48-Permission RBAC Users,
Active Sessions, Immutable Audit Logs, Sidebar Favorites, and Recycle Bin.
"""
from __future__ import annotations

from datetime import datetime
from django.contrib.auth import login as django_login, logout as django_logout
from django.db import IntegrityError
from django.http import HttpRequest
from django.middleware.csrf import get_token
from django.utils import timezone
from ninja import Query, Router, Status
from ninja.errors import HttpError

from apps.iam.auth import (
    build_totp_uri,
    generate_totp_secret,
    get_client_ip,
    grant_step_up,
    record_audit,
    register_user_session,
    revoke_session_record,
    tenant_session_auth,
    verify_totp_code,
)
from apps.iam.models import AuditLog, RecycleBinItem, Role, User, UserFavorite, UserSession
from apps.iam.permissions import (
    PERMISSION_CATALOG,
    ROLE_DEFAULT_PERMISSIONS,
    VALID_PERMISSION_KEYS,
    assert_permission,
    get_effective_permissions,
)
from apps.iam.ratelimit import check_rate_limit, reset_rate_limit
from apps.iam.schemas import (
    AuditLogOut,
    AuditLogPageOut,
    ChangePasswordIn,
    FavoriteIn,
    FavoriteOut,
    LoginIn,
    LoginOut,
    MessageOut,
    PermissionCatalogOut,
    PermissionItemOut,
    RecycleBinItemOut,
    RoleOptionOut,
    SessionOut,
    StepUpIn,
    StepUpOut,
    TwoFactorSetupOut,
    TwoFactorVerifyIn,
    UserCreateIn,
    UserProfileOut,
    UserUpdateIn,
)

auth_router = Router()
iam_router = Router(auth=tenant_session_auth)


def _serialize_user(user: User) -> UserProfileOut:
    return UserProfileOut(
        id=str(user.id),
        username=user.username,
        full_name=user.full_name,
        email=user.email,
        phone=user.phone,
        role=user.role,
        role_label=user.get_role_display(),
        is_active=user.is_active,
        is_2fa_enabled=user.is_2fa_enabled,
        section_permissions=list(user.section_permissions or []),
        effective_permissions=get_effective_permissions(user),
        default_landing_route=user.default_landing_route,
        city=user.city,
        sub_district=user.sub_district,
        ward=user.ward,
        last_login=user.last_login,
        created_at=user.created_at,
    )


def _validate_role_and_permissions(role: str, perms: list[str]) -> list[str]:
    valid_roles = {r.value for r in Role}
    if role not in valid_roles:
        raise HttpError(422, f"Invalid role '{role}'. Must be one of: {sorted(valid_roles)}")
    invalid = [p for p in perms if p not in VALID_PERMISSION_KEYS]
    if invalid:
        raise HttpError(422, f"Unknown permission keys: {invalid}")
    return sorted(set(perms))


# =============================================================================
# Authentication, 2FA & Step-Up Routes (`/api/auth/*`)
# =============================================================================

@auth_router.get("/csrf", response=dict, auth=None)
def get_csrf_token(request: HttpRequest) -> dict:
    """Issue a CSRF cookie/token for the decoupled React SPA."""
    return {"csrfToken": get_token(request)}


@auth_router.post("/login", response=LoginOut, auth=None)
def login_view(request: HttpRequest, payload: LoginIn) -> LoginOut:
    tenant = request.tenant  # type: ignore[attr-defined]
    ip = get_client_ip(request)
    rate_id = f"{ip}:{payload.username.strip().lower()}"

    check_rate_limit(tenant.id, "login", rate_id, limit=5, window_seconds=900)

    user = User.objects.filter(
        username__iexact=payload.username.strip(),
        deleted_at__isnull=True,
    ).first()

    if not user or not user.check_password(payload.password) or not user.is_active:
        record_audit(
            request,
            action="auth.login_failed",
            target_type="user",
            target_id=payload.username.strip(),
            diff={"reason": "invalid_credentials"},
        )
        raise HttpError(401, "Invalid username or password.")

    reset_rate_limit(tenant.id, "login", rate_id)

    # If 2FA is enabled, stash pending user id in session before full login
    if user.is_2fa_enabled and user.totp_secret_enc:
        request.session["pending_2fa_user_id"] = str(user.id)
        request.session["pending_2fa_remember"] = payload.remember_me
        return LoginOut(
            requires_2fa=True,
            user=None,
            detail="Two-factor authentication code required.",
        )

    django_login(request, user, backend="django.contrib.auth.backends.ModelBackend")
    if payload.remember_me:
        request.session.set_expiry(60 * 60 * 24 * 14)  # 14 days
    else:
        request.session.set_expiry(60 * 60 * 12)  # 12 hours

    user.last_login_ip = ip
    user.save(update_fields=["last_login_ip", "updated_at"])
    register_user_session(request, user)
    record_audit(request, action="auth.login", target_type="user", target_id=str(user.id), actor=user)

    return LoginOut(requires_2fa=False, user=_serialize_user(user), detail="Authenticated.")


@auth_router.post("/2fa/verify-login", response=LoginOut, auth=None)
def verify_2fa_login(request: HttpRequest, payload: TwoFactorVerifyIn) -> LoginOut:
    tenant = request.tenant  # type: ignore[attr-defined]
    pending_uid = request.session.get("pending_2fa_user_id")
    if not pending_uid:
        raise HttpError(400, "No pending 2FA challenge found. Please log in again.")

    check_rate_limit(tenant.id, "2fa", f"{get_client_ip(request)}:{pending_uid}", limit=5, window_seconds=300)

    user = User.objects.filter(id=pending_uid, is_active=True, deleted_at__isnull=True).first()
    if not user or not user.totp_secret_enc:
        raise HttpError(401, "Invalid 2FA session.")

    secret = tenant.decrypt_secret(user.totp_secret_enc, context="totp")
    if not verify_totp_code(secret, payload.code):
        record_audit(request, action="auth.2fa_failed", target_type="user", target_id=str(user.id), actor=user)
        raise HttpError(401, "Invalid authenticator code.")

    remember = bool(request.session.pop("pending_2fa_remember", False))
    request.session.pop("pending_2fa_user_id", None)

    django_login(request, user, backend="django.contrib.auth.backends.ModelBackend")
    request.session.set_expiry(60 * 60 * 24 * 14 if remember else 60 * 60 * 12)
    user.last_login_ip = get_client_ip(request)
    user.save(update_fields=["last_login_ip", "updated_at"])
    register_user_session(request, user)
    record_audit(request, action="auth.login_2fa", target_type="user", target_id=str(user.id), actor=user)

    return LoginOut(requires_2fa=False, user=_serialize_user(user), detail="Authenticated with 2FA.")


@auth_router.post("/logout", response=MessageOut, auth=tenant_session_auth)
def logout_view(request: HttpRequest) -> MessageOut:
    user: User = request.auth  # type: ignore[attr-defined]
    sess_key = request.session.session_key
    if sess_key:
        sess = UserSession.objects.filter(session_key=sess_key).first()
        if sess:
            revoke_session_record(sess)
    record_audit(request, action="auth.logout", target_type="user", target_id=str(user.id), actor=user)
    django_logout(request)
    return MessageOut(detail="Signed out cleanly.")


@auth_router.get("/me", response=UserProfileOut, auth=tenant_session_auth)
def me_view(request: HttpRequest) -> UserProfileOut:
    return _serialize_user(request.auth)  # type: ignore[attr-defined]


@auth_router.post("/change-password", response=MessageOut, auth=tenant_session_auth)
def change_password(request: HttpRequest, payload: ChangePasswordIn) -> MessageOut:
    user: User = request.auth  # type: ignore[attr-defined]
    if not user.check_password(payload.current_password):
        raise HttpError(400, "Current password is incorrect.")
    user.set_password(payload.new_password)
    user.save(update_fields=["password", "updated_at"])
    # Refresh session hash so current device stays logged in while others expire
    django_login(request, user, backend="django.contrib.auth.backends.ModelBackend")
    register_user_session(request, user)
    record_audit(request, action="auth.password_changed", target_type="user", target_id=str(user.id), actor=user)
    return MessageOut(detail="Password updated successfully.")


@auth_router.post("/2fa/setup", response=TwoFactorSetupOut, auth=tenant_session_auth)
def setup_2fa(request: HttpRequest) -> TwoFactorSetupOut:
    user: User = request.auth  # type: ignore[attr-defined]
    tenant = request.tenant  # type: ignore[attr-defined]
    secret = generate_totp_secret()
    request.session["pending_totp_secret_enc"] = tenant.encrypt_secret(secret, context="totp")
    return TwoFactorSetupOut(
        secret=secret,
        provisioning_uri=build_totp_uri(secret, user.username, tenant.name),
    )


@auth_router.post("/2fa/confirm", response=MessageOut, auth=tenant_session_auth)
def confirm_2fa(request: HttpRequest, payload: TwoFactorVerifyIn) -> MessageOut:
    user: User = request.auth  # type: ignore[attr-defined]
    tenant = request.tenant  # type: ignore[attr-defined]
    enc = request.session.get("pending_totp_secret_enc")
    if not enc:
        raise HttpError(400, "Start 2FA setup first before confirming.")
    secret = tenant.decrypt_secret(enc, context="totp")
    if not verify_totp_code(secret, payload.code):
        raise HttpError(400, "Invalid TOTP code. Please verify your authenticator app clock.")
    user.totp_secret_enc = enc
    user.is_2fa_enabled = True
    user.save(update_fields=["totp_secret_enc", "is_2fa_enabled", "updated_at"])
    request.session.pop("pending_totp_secret_enc", None)
    record_audit(request, action="auth.2fa_enabled", target_type="user", target_id=str(user.id), actor=user)
    return MessageOut(detail="Two-factor authentication enabled.")


@auth_router.post("/2fa/disable", response=MessageOut, auth=tenant_session_auth)
def disable_2fa(request: HttpRequest, payload: StepUpIn) -> MessageOut:
    user: User = request.auth  # type: ignore[attr-defined]
    if not user.check_password(payload.password):
        raise HttpError(401, "Invalid password.")
    user.is_2fa_enabled = False
    user.totp_secret_enc = ""
    user.save(update_fields=["is_2fa_enabled", "totp_secret_enc", "updated_at"])
    record_audit(request, action="auth.2fa_disabled", target_type="user", target_id=str(user.id), actor=user)
    return MessageOut(detail="Two-factor authentication disabled.")


@auth_router.post("/step-up", response=StepUpOut, auth=tenant_session_auth)
def step_up_auth(request: HttpRequest, payload: StepUpIn) -> StepUpOut:
    """Confirm password (+ optional TOTP) for a 5-minute elevated privilege window."""
    user: User = request.auth  # type: ignore[attr-defined]
    tenant = request.tenant  # type: ignore[attr-defined]
    check_rate_limit(tenant.id, "step_up", f"{get_client_ip(request)}:{user.id}", limit=5, window_seconds=600)

    if not user.check_password(payload.password):
        raise HttpError(401, "Password verification failed.")
    if user.is_2fa_enabled and user.totp_secret_enc:
        if not payload.totp_code:
            raise HttpError(400, "2FA authenticator code is required for step-up verification.")
        secret = tenant.decrypt_secret(user.totp_secret_enc, context="totp")
        if not verify_totp_code(secret, payload.totp_code):
            raise HttpError(401, "Invalid 2FA authenticator code.")

    until = grant_step_up(request, ttl_seconds=300)
    record_audit(request, action="auth.step_up_granted", target_type="user", target_id=str(user.id), actor=user)
    return StepUpOut(valid_until=until)


# =============================================================================
# RBAC Catalog, Staff Users, Sessions, Audit Logs & Favorites (`/api/iam/*`)
# =============================================================================

@iam_router.get("/permissions", response=PermissionCatalogOut)
def get_permission_catalog(request: HttpRequest) -> PermissionCatalogOut:
    roles = [
        RoleOptionOut(
            value=r.value,
            label=r.label,
            default_permissions=sorted(ROLE_DEFAULT_PERMISSIONS.get(r.value, set())),
        )
        for r in Role
    ]
    perms = [PermissionItemOut(key=p.key, label=p.label, group=p.group) for p in PERMISSION_CATALOG]
    return PermissionCatalogOut(roles=roles, permissions=perms)


@iam_router.get("/users", response=list[UserProfileOut])
def list_users(request: HttpRequest, search: str = Query(default="")) -> list[UserProfileOut]:
    assert_permission(request, "user_management")
    qs = User.objects.filter(deleted_at__isnull=True).order_by("-created_at")
    if search.strip():
        q = search.strip()
        qs = qs.filter(username__icontains=q) | qs.filter(full_name__icontains=q)
    return [_serialize_user(u) for u in qs[:200]]


@iam_router.post("/users", response={201: UserProfileOut})
def create_user(request: HttpRequest, payload: UserCreateIn):
    assert_permission(request, "user_management")
    actor: User = request.auth  # type: ignore[attr-defined]
    if payload.role == Role.SUPER_ADMIN and actor.role != Role.SUPER_ADMIN:
        raise HttpError(403, "Only a Super Administrator can create another Super Administrator.")

    perms = _validate_role_and_permissions(payload.role, payload.section_permissions)
    try:
        user = User.objects.create_user(
            username=payload.username,
            password=payload.password,
            full_name=payload.full_name,
            email=payload.email,
            phone=payload.phone,
            city=payload.city,
            sub_district=payload.sub_district,
            ward=payload.ward,
            role=payload.role,
            section_permissions=perms if payload.role != Role.SUPER_ADMIN else [],
            default_landing_route=payload.default_landing_route,
            is_superuser=(payload.role == Role.SUPER_ADMIN),
        )
    except IntegrityError:
        raise HttpError(409, f"Username '{payload.username}' already exists in this workspace.")

    record_audit(
        request,
        action="iam.user_created",
        target_type="user",
        target_id=str(user.id),
        diff={"username": user.username, "role": user.role, "permissions_count": len(perms)},
    )
    return Status(201, _serialize_user(user))


@iam_router.patch("/users/{user_id}", response=UserProfileOut)
def update_user(request: HttpRequest, user_id: str, payload: UserUpdateIn) -> UserProfileOut:
    assert_permission(request, "user_management")
    actor: User = request.auth  # type: ignore[attr-defined]
    user = User.objects.filter(id=user_id, deleted_at__isnull=True).first()
    if not user:
        raise HttpError(404, "User not found.")

    if user.role == Role.SUPER_ADMIN and actor.role != Role.SUPER_ADMIN:
        raise HttpError(403, "Only a Super Administrator can modify a Super Administrator.")

    changed: dict[str, object] = {}
    new_role = payload.role if payload.role is not None else user.role
    if payload.role == Role.SUPER_ADMIN and actor.role != Role.SUPER_ADMIN:
        raise HttpError(403, "Only a Super Administrator can promote a user to Super Administrator.")

    if payload.section_permissions is not None or payload.role is not None:
        perms = _validate_role_and_permissions(
            new_role,
            payload.section_permissions if payload.section_permissions is not None else user.section_permissions,
        )
        user.role = new_role
        user.is_superuser = new_role == Role.SUPER_ADMIN
        user.section_permissions = [] if new_role == Role.SUPER_ADMIN else perms
        changed["role"] = new_role
        changed["permissions_count"] = len(user.section_permissions)

    for field in ("full_name", "email", "phone", "city", "sub_district", "ward", "default_landing_route", "is_active"):
        val = getattr(payload, field)
        if val is not None:
            setattr(user, field, val)
            changed[field] = val

    if payload.password:
        user.set_password(payload.password)
        changed["password"] = "updated"

    user.save()
    record_audit(request, action="iam.user_updated", target_type="user", target_id=str(user.id), diff=changed)
    return _serialize_user(user)


@iam_router.delete("/users/{user_id}", response=MessageOut)
def delete_user(request: HttpRequest, user_id: str) -> MessageOut:
    assert_permission(request, "user_management")
    actor: User = request.auth  # type: ignore[attr-defined]
    if str(actor.id) == user_id:
        raise HttpError(400, "You cannot delete your own active account.")

    user = User.objects.filter(id=user_id, deleted_at__isnull=True).first()
    if not user:
        raise HttpError(404, "User not found.")
    if user.role == Role.SUPER_ADMIN and actor.role != Role.SUPER_ADMIN:
        raise HttpError(403, "Only a Super Administrator can delete a Super Administrator.")

    user.is_active = False
    user.deleted_at = timezone.now()
    user.save(update_fields=["is_active", "deleted_at", "updated_at"])

    # Revoke any active sessions immediately
    for sess in UserSession.objects.filter(user=user, revoked_at__isnull=True):
        revoke_session_record(sess)

    RecycleBinItem.objects.create(
        tenant_id=actor.tenant_id,
        entity_type="admin_user",
        entity_id=str(user.id),
        display_name=f"{user.full_name} ({user.username})",
        details_json={"role": user.role, "email": user.email},
        deleted_by=actor,
    )
    record_audit(
        request,
        action="iam.user_soft_deleted",
        target_type="user",
        target_id=str(user.id),
        diff={"username": user.username},
    )
    return MessageOut(detail=f"User '{user.username}' moved to Recycle Bin.")


# --- Active Sessions ---

@iam_router.get("/sessions", response=list[SessionOut])
def list_sessions(request: HttpRequest) -> list[SessionOut]:
    user: User = request.auth  # type: ignore[attr-defined]
    current_key = request.session.session_key or ""
    qs = UserSession.objects.select_related("user").filter(revoked_at__isnull=True).order_by("-last_seen_at")
    # Non-superadmins only see their own sessions unless they hold user_management
    if user.role != Role.SUPER_ADMIN and "user_management" not in get_effective_permissions(user):
        qs = qs.filter(user=user)
    return [
        SessionOut(
            id=str(s.id),
            session_prefix=s.session_key[:10],
            username=s.user.username,
            ip_address=s.ip_address,
            user_agent=s.user_agent,
            last_seen_at=s.last_seen_at,
            created_at=s.created_at,
            is_current=(s.session_key == current_key),
        )
        for s in qs[:100]
    ]


@iam_router.post("/sessions/logout-others", response=MessageOut)
def logout_other_sessions(request: HttpRequest) -> MessageOut:
    user: User = request.auth  # type: ignore[attr-defined]
    current_key = request.session.session_key or ""
    qs = UserSession.objects.filter(user=user, revoked_at__isnull=True).exclude(session_key=current_key)
    count = 0
    for sess in qs:
        revoke_session_record(sess)
        count += 1
    record_audit(request, action="iam.sessions_logout_others", target_type="user", target_id=str(user.id), diff={"revoked": count})
    return MessageOut(detail=f"Logged out {count} other active session(s).")


@iam_router.delete("/sessions/{session_id}", response=MessageOut)
def revoke_session(request: HttpRequest, session_id: str) -> MessageOut:
    user: User = request.auth  # type: ignore[attr-defined]
    sess = UserSession.objects.filter(id=session_id, revoked_at__isnull=True).first()
    if not sess:
        raise HttpError(404, "Session not found.")
    if sess.user_id != user.id and user.role != Role.SUPER_ADMIN:
        raise HttpError(403, "Cannot revoke another user's session.")
    if sess.session_key == request.session.session_key:
        raise HttpError(400, "Use Logout to end your current session.")
    revoke_session_record(sess)
    record_audit(request, action="iam.session_revoked", target_type="session", target_id=str(sess.id))
    return MessageOut(detail="Session revoked.")


# --- Audit Logs (Cursor-Paginated) ---

@iam_router.get("/audit-logs", response=AuditLogPageOut)
def list_audit_logs(
    request: HttpRequest,
    search: str = Query(default=""),
    action: str = Query(default=""),
    cursor: str = Query(default=""),
    limit: int = Query(default=50, ge=1, le=200),
) -> AuditLogPageOut:
    assert_permission(request, "logs")
    qs = AuditLog.objects.all().order_by("-created_at")
    if search.strip():
        q = search.strip()
        qs = qs.filter(actor_username__icontains=q) | qs.filter(action__icontains=q) | qs.filter(target_id__icontains=q)
    if action.strip():
        qs = qs.filter(action=action.strip())

    total = qs.count()
    if cursor:
        try:
            cursor_dt = datetime.fromisoformat(cursor)
            qs = qs.filter(created_at__lt=cursor_dt)
        except ValueError:
            raise HttpError(400, "Invalid cursor timestamp.")

    rows = list(qs[: limit + 1])
    next_cursor = None
    if len(rows) > limit:
        rows = rows[:limit]
        next_cursor = rows[-1].created_at.isoformat()

    return AuditLogPageOut(
        items=[
            AuditLogOut(
                id=str(r.id),
                actor_username=r.actor_username,
                action=r.action,
                target_type=r.target_type,
                target_id=r.target_id,
                ip_address=r.ip_address,
                request_id=r.request_id,
                diff=r.diff_json or {},
                created_at=r.created_at,
            )
            for r in rows
        ],
        next_cursor=next_cursor,
        total_count=total,
    )


# --- Sidebar Favorites ---

@iam_router.get("/favorites", response=list[FavoriteOut])
def list_favorites(request: HttpRequest) -> list[FavoriteOut]:
    user: User = request.auth  # type: ignore[attr-defined]
    rows = UserFavorite.objects.filter(user=user)
    return [
        FavoriteOut(id=str(f.id), route_key=f.route_key, label=f.label, sort_order=f.sort_order)
        for f in rows
    ]


@iam_router.post("/favorites", response=FavoriteOut)
def add_favorite(request: HttpRequest, payload: FavoriteIn) -> FavoriteOut:
    user: User = request.auth  # type: ignore[attr-defined]
    fav, _ = UserFavorite.objects.get_or_create(
        user=user,
        route_key=payload.route_key,
        defaults={"tenant_id": user.tenant_id, "label": payload.label},
    )
    return FavoriteOut(id=str(fav.id), route_key=fav.route_key, label=fav.label, sort_order=fav.sort_order)


@iam_router.delete("/favorites/{path:route_key}", response=MessageOut)
def remove_favorite(request: HttpRequest, route_key: str) -> MessageOut:
    user: User = request.auth  # type: ignore[attr-defined]
    UserFavorite.objects.filter(user=user, route_key=route_key).delete()
    return MessageOut(detail="Removed from favorites.")


# --- Recycle Bin ---

@iam_router.get("/recycle-bin", response=list[RecycleBinItemOut])
def list_recycle_bin(request: HttpRequest, entity_type: str = Query(default="")) -> list[RecycleBinItemOut]:
    assert_permission(request, "recycle_bin")
    qs = RecycleBinItem.objects.select_related("deleted_by").all()
    if entity_type.strip():
        qs = qs.filter(entity_type=entity_type.strip())
    return [
        RecycleBinItemOut(
            id=str(item.id),
            entity_type=item.entity_type,
            entity_id=item.entity_id,
            display_name=item.display_name,
            details=item.details_json or {},
            deleted_by=item.deleted_by.username if item.deleted_by else "system",
            deleted_at=item.created_at,
        )
        for item in qs[:200]
    ]


@iam_router.post("/recycle-bin/{item_id}/restore", response=MessageOut)
def restore_recycle_bin_item(request: HttpRequest, item_id: str) -> MessageOut:
    """Restore a soft-deleted Admin User, Router, Plan, or Customer from Recycle Bin."""
    assert_permission(request, "recycle_bin")
    item = RecycleBinItem.objects.filter(id=item_id).first()
    if not item:
        raise HttpError(404, "Recycle bin item not found.")

    if item.entity_type == "admin_user":
        User.objects.filter(id=item.entity_id).update(is_active=True, deleted_at=None)
    elif item.entity_type == "router":
        from apps.network.models import Router

        Router.objects.filter(id=item.entity_id).update(is_enabled=True, deleted_at=None)
    elif item.entity_type == "plan":
        from apps.billing.models import ServicePlan

        ServicePlan.objects.filter(id=item.entity_id).update(is_enabled=True, deleted_at=None)
    elif item.entity_type == "customer":
        from apps.billing.models import Customer

        Customer.objects.filter(id=item.entity_id).update(is_active=True, deleted_at=None)

    display = item.display_name
    item.delete()
    record_audit(request, action="iam.recycle_restored", target_type=item.entity_type, target_id=item.entity_id)
    return MessageOut(detail=f"Restored '{display}' successfully.")


@iam_router.delete("/recycle-bin/{item_id}", response=MessageOut)
def purge_recycle_bin_item(request: HttpRequest, item_id: str) -> MessageOut:
    """Permanently purge a Recycle Bin entry (Step-Up Auth protected)."""
    assert_permission(request, "recycle_bin")
    from apps.iam.auth import require_step_up

    require_step_up(request)
    deleted, _ = RecycleBinItem.objects.filter(id=item_id).delete()
    if not deleted:
        raise HttpError(404, "Recycle bin item not found.")
    record_audit(request, action="iam.recycle_purged", target_type="recycle_bin", target_id=item_id)
    return MessageOut(detail="Item permanently removed from Recycle Bin.")
