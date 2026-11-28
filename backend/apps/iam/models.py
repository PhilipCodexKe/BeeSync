"""
Hardened IAM models (all tenant-scoped with PostgreSQL RLS):
- User (Argon2id, 6 roles, 48 granular permissions, encrypted TOTP 2FA)
- UserSession (active device registry supporting 'Log Out All Others')
- AuditLog (immutable append-only security & admin action trail)
- RecycleBinItem (soft-delete recovery across modules)
- UserFavorite (pinned sidebar shortcuts)
"""
from __future__ import annotations

import uuid
from django.contrib.auth.base_user import AbstractBaseUser, BaseUserManager
from django.db import models

from apps.tenancy.models import TenantAwareModel, TenantManager
from apps.tenancy.rls import get_current_tenant_id


class Role(models.TextChoices):
    SUPER_ADMIN = "super_admin", "Super Administrator"
    ADMIN = "admin", "Administrator"
    SALES = "sales", "Sales"
    AGENT = "agent", "Agent"
    TECHNICIAN = "technician", "Technician"
    REPORT_VIEWER = "report_viewer", "Report Viewer"


class TenantUserManager(TenantManager, BaseUserManager):
    def create_user(self, username: str, password: str | None = None, **extra_fields):
        if not username:
            raise ValueError("Username is required.")
        tenant_id = extra_fields.get("tenant_id") or get_current_tenant_id()
        if tenant_id is None:
            raise ValueError("Active tenant_context or tenant_id is required to create a User.")
        extra_fields["tenant_id"] = tenant_id
        user = self.model(username=username.strip(), **extra_fields)
        if password:
            user.set_password(password)
        else:
            user.set_unusable_password()
        user.save(using=self._db)
        return user

    def create_superuser(self, username: str, password: str | None = None, **extra_fields):
        extra_fields.setdefault("role", Role.SUPER_ADMIN)
        extra_fields.setdefault("is_staff", True)
        extra_fields.setdefault("is_superuser", True)
        return self.create_user(username=username, password=password, **extra_fields)


class User(TenantAwareModel, AbstractBaseUser):
    """
    Tenant-scoped administrator/staff user.
    `auth_identifier` = `<tenant_id>:<username_lower>` satisfies global USERNAME_FIELD
    uniqueness while letting every tenant have its own `admin` username!
    """

    username = models.CharField(max_length=80)
    auth_identifier = models.CharField(max_length=160, unique=True, editable=False)
    full_name = models.CharField(max_length=150)
    email = models.EmailField(blank=True, default="")
    phone = models.CharField(max_length=32, blank=True, default="")

    # Optional location metadata (matches ISP Ledger staff profile)
    city = models.CharField(max_length=80, blank=True, default="")
    sub_district = models.CharField(max_length=80, blank=True, default="")
    ward = models.CharField(max_length=80, blank=True, default="")

    # RBAC
    role = models.CharField(max_length=24, choices=Role.choices, default=Role.REPORT_VIEWER)
    section_permissions = models.JSONField(default=list, blank=True)
    default_landing_route = models.CharField(max_length=120, blank=True, default="")

    # Account flags
    is_active = models.BooleanField(default=True)
    is_staff = models.BooleanField(default=False)
    is_superuser = models.BooleanField(default=False)

    # 2FA (TOTP secret encrypted via tenant AES-256-GCM DEK — never plaintext)
    is_2fa_enabled = models.BooleanField(default=False)
    totp_secret_enc = models.TextField(blank=True, default="")
    last_login_ip = models.GenericIPAddressField(null=True, blank=True)

    # Soft delete timestamp
    deleted_at = models.DateTimeField(null=True, blank=True, db_index=True)

    objects = TenantUserManager()
    unscoped = BaseUserManager()

    USERNAME_FIELD = "auth_identifier"
    REQUIRED_FIELDS = ["username", "full_name"]

    class Meta:
        db_table = "iam_user"
        constraints = [
            models.UniqueConstraint(
                fields=["tenant_id", "username"],
                name="uniq_iam_user_tenant_username",
            )
        ]
        indexes = [
            models.Index(fields=["tenant_id", "role"], name="idx_iam_user_tenant_role"),
            models.Index(fields=["tenant_id", "is_active"], name="idx_iam_user_tenant_active"),
        ]

    def save(self, *args, **kwargs) -> None:
        if not self.tenant_id:
            tid = get_current_tenant_id()
            if tid is None:
                raise RuntimeError("Cannot save User without an active tenant_context.")
            self.tenant_id = tid
        self.username = self.username.strip()
        self.auth_identifier = f"{self.tenant_id}:{self.username.lower()}"
        super().save(*args, **kwargs)

    def has_perm(self, perm: str, obj=None) -> bool:
        return self.is_superuser

    def has_module_perms(self, app_label: str) -> bool:
        return self.is_superuser

    def __str__(self) -> str:
        return f"{self.username} ({self.role})"


class UserSession(TenantAwareModel):
    """Active admin session registry powering Active Sessions & 'Log Out All Others'."""

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="sessions")
    session_key = models.CharField(max_length=64, unique=True, db_index=True)
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    user_agent = models.CharField(max_length=255, blank=True, default="")
    last_seen_at = models.DateTimeField(auto_now=True)
    revoked_at = models.DateTimeField(null=True, blank=True, db_index=True)

    class Meta:
        db_table = "iam_user_session"
        indexes = [
            models.Index(fields=["tenant_id", "user", "revoked_at"], name="idx_iam_sess_active"),
        ]


class AuditLog(TenantAwareModel):
    """Immutable append-only security and operational audit trail."""

    actor = models.ForeignKey(
        User, on_delete=models.SET_NULL, null=True, blank=True, related_name="audit_logs"
    )
    actor_username = models.CharField(max_length=80, blank=True, default="")
    action = models.CharField(max_length=80, db_index=True)
    target_type = models.CharField(max_length=64, blank=True, default="")
    target_id = models.CharField(max_length=64, blank=True, default="")
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    request_id = models.CharField(max_length=64, blank=True, default="")
    diff_json = models.JSONField(default=dict, blank=True)

    class Meta:
        db_table = "iam_audit_log"
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["tenant_id", "-created_at"], name="idx_iam_audit_tenant_ts"),
            models.Index(fields=["tenant_id", "action"], name="idx_iam_audit_tenant_act"),
        ]


class RecycleBinItem(TenantAwareModel):
    """Unified soft-delete recovery bin for high-value entities across BeeSync."""

    entity_type = models.CharField(max_length=48, db_index=True)
    entity_id = models.CharField(max_length=64)
    display_name = models.CharField(max_length=200)
    details_json = models.JSONField(default=dict, blank=True)
    deleted_by = models.ForeignKey(
        User, on_delete=models.SET_NULL, null=True, blank=True, related_name="deleted_items"
    )

    class Meta:
        db_table = "iam_recycle_bin"
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["tenant_id", "entity_type"], name="idx_iam_recycle_type"),
        ]


class UserFavorite(TenantAwareModel):
    """User-pinned sidebar favorite routes (Star button on any sidebar link)."""

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="favorites")
    route_key = models.CharField(max_length=120)
    label = models.CharField(max_length=100)
    sort_order = models.PositiveIntegerField(default=0)

    class Meta:
        db_table = "iam_user_favorite"
        ordering = ["sort_order", "created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["tenant_id", "user", "route_key"],
                name="uniq_iam_fav_user_route",
            )
        ]
