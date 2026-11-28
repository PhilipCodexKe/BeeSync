"""
Multi-tenant core models: Tenant registry and abstract TenantAwareModel.
"""
from __future__ import annotations

import uuid
from django.db import models

from apps.tenancy.crypto import (
    decrypt_for_tenant,
    encrypt_for_tenant,
    generate_wrapped_tenant_dek,
)
from apps.tenancy.rls import get_current_tenant_id


class Tenant(models.Model):
    """
    Global tenant registry (NOT RLS-scoped; resolved by Host/subdomain before RLS activates).
    Stores a per-tenant AES-256-GCM wrapped DEK for encrypting router, M-Pesa, and OLT secrets.
    """

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    slug = models.SlugField(max_length=63, unique=True, db_index=True)
    name = models.CharField(max_length=150)
    custom_domain = models.CharField(max_length=255, unique=True, null=True, blank=True)
    is_active = models.BooleanField(default=True, db_index=True)

    # Localization & branding defaults
    currency_code = models.CharField(max_length=12, default="Ksh.")
    country_phone_code = models.CharField(max_length=8, default="254")
    timezone = models.CharField(max_length=64, default="Africa/Nairobi")
    branding_json = models.JSONField(default=dict, blank=True)

    # Per-tenant Data Encryption Key wrapped by BEESYNC_MASTER_KEK
    dek_encrypted = models.BinaryField(editable=False)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "tenancy_tenant"
        ordering = ["slug"]

    def save(self, *args, **kwargs) -> None:
        if not self.dek_encrypted:
            self.dek_encrypted = generate_wrapped_tenant_dek(self.id)
        super().save(*args, **kwargs)

    def encrypt_secret(self, plaintext: str, context: str = "secret") -> str:
        return encrypt_for_tenant(self.id, bytes(self.dek_encrypted), plaintext, context=context)

    def decrypt_secret(self, token: str, context: str = "secret") -> str:
        return decrypt_for_tenant(self.id, bytes(self.dek_encrypted), token, context=context)

    def __str__(self) -> str:
        return f"{self.name} ({self.slug})"


class TenantQuerySet(models.QuerySet):
    def for_current_tenant(self):
        tid = get_current_tenant_id()
        if tid is None:
            # Fail-closed defense-in-depth (mirrors PostgreSQL RLS!)
            return self.none()
        return self.filter(tenant_id=tid)


class TenantManager(models.Manager):
    """
    Application-layer defense-in-depth manager.
    Automatically scopes queries to the active tenant_id (fail-closed if unset),
    backing up PostgreSQL's kernel-level RLS policy.
    """

    def get_queryset(self):
        qs = TenantQuerySet(self.model, using=self._db)
        tid = get_current_tenant_id()
        if tid is None:
            return qs.none()
        return qs.filter(tenant_id=tid)


class TenantAwareModel(models.Model):
    """
    Abstract base for EVERY tenant-owned model in BeeSync.
    All subclasses MUST also register EnableRLS(table_name) in their migration.
    """

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    tenant_id = models.UUIDField(db_index=True, editable=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    objects = TenantManager()
    unscoped = models.Manager()

    class Meta:
        abstract = True

    def save(self, *args, **kwargs) -> None:
        if not self.tenant_id:
            tid = get_current_tenant_id()
            if tid is None:
                raise RuntimeError(
                    f"Cannot save {self.__class__.__name__} without an active tenant_context."
                )
            self.tenant_id = tid
        super().save(*args, **kwargs)
