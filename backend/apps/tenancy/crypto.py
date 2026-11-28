"""
AES-256-GCM Envelope Encryption with Per-Tenant DEKs and Tenant-Bound AAD.

Security properties:
- Master KEK lives ONLY in environment/KMS (never stored in the database).
- Each Tenant owns a unique 256-bit Data Encryption Key (DEK), stored wrapped by the KEK.
- Every secret (MikroTik password, M-Pesa consumer secret, OLT Telnet password, TOTP secret)
  is encrypted using the tenant's DEK with `tenant_id` bound as Associated Authenticated Data (AAD).
- Copying an encrypted blob from Tenant A to Tenant B physically fails GCM tag verification.
"""
from __future__ import annotations

import base64
import os
import uuid
from functools import lru_cache

from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from django.conf import settings

NONCE_BYTES = 12
KEY_BYTES = 32
FORMAT_VERSION = b"v1:"


@lru_cache(maxsize=1)
def _get_master_kek() -> bytes:
    raw_b64 = getattr(settings, "BEESYNC_MASTER_KEK", "")
    key = base64.b64decode(raw_b64)
    if len(key) != KEY_BYTES:
        raise ValueError(
            f"BEESYNC_MASTER_KEK must decode to exactly {KEY_BYTES} bytes (got {len(key)})."
        )
    return key


def generate_wrapped_tenant_dek(tenant_id: uuid.UUID) -> bytes:
    """Generate a random 256-bit DEK and wrap it with the master KEK bound to tenant_id."""
    dek = os.urandom(KEY_BYTES)
    nonce = os.urandom(NONCE_BYTES)
    aad = f"tenant-dek:{tenant_id}".encode("utf-8")
    ciphertext = AESGCM(_get_master_kek()).encrypt(nonce, dek, aad)
    return FORMAT_VERSION + nonce + ciphertext


def unwrap_tenant_dek(tenant_id: uuid.UUID, wrapped_dek: bytes) -> bytes:
    """Unwrap a tenant's 256-bit DEK using the master KEK and tenant_id AAD."""
    if not wrapped_dek.startswith(FORMAT_VERSION):
        raise ValueError("Unsupported wrapped DEK format version.")
    payload = wrapped_dek[len(FORMAT_VERSION) :]
    nonce, ciphertext = payload[:NONCE_BYTES], payload[NONCE_BYTES:]
    aad = f"tenant-dek:{tenant_id}".encode("utf-8")
    return AESGCM(_get_master_kek()).decrypt(nonce, ciphertext, aad)


def encrypt_for_tenant(
    tenant_id: uuid.UUID,
    wrapped_dek: bytes,
    plaintext: str,
    context: str = "secret",
) -> str:
    """Encrypt a secret string using the tenant's DEK; returns URL-safe base64 ciphertext."""
    dek = unwrap_tenant_dek(tenant_id, wrapped_dek)
    nonce = os.urandom(NONCE_BYTES)
    aad = f"{tenant_id}:{context}".encode("utf-8")
    ct = AESGCM(dek).encrypt(nonce, plaintext.encode("utf-8"), aad)
    return base64.urlsafe_b64encode(FORMAT_VERSION + nonce + ct).decode("ascii")


def decrypt_for_tenant(
    tenant_id: uuid.UUID,
    wrapped_dek: bytes,
    token: str,
    context: str = "secret",
) -> str:
    """Decrypt a tenant-scoped secret token; raises InvalidTag on tampering or wrong tenant."""
    raw = base64.urlsafe_b64decode(token.encode("ascii"))
    if not raw.startswith(FORMAT_VERSION):
        raise ValueError("Unsupported secret ciphertext version.")
    payload = raw[len(FORMAT_VERSION) :]
    nonce, ct = payload[:NONCE_BYTES], payload[NONCE_BYTES:]
    dek = unwrap_tenant_dek(tenant_id, wrapped_dek)
    aad = f"{tenant_id}:{context}".encode("utf-8")
    plaintext = AESGCM(dek).decrypt(nonce, ct, aad)
    return plaintext.decode("utf-8")


def mask_secret(value: str | None) -> str | None:
    """Return a safe masked preview (never leaks full credential)."""
    if not value:
        return None
    if len(value) <= 4:
        return "••••"
    return f"••••{value[-4:]}"
