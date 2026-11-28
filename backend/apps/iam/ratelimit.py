"""
Sliding-window rate limiter backed by Redis / Django Cache.
All keys are strictly tenant-prefixed (`t:{tenant_id}:rl:...`).
"""
from __future__ import annotations

import time
import uuid
from django.core.cache import cache
from ninja.errors import HttpError


def check_rate_limit(
    tenant_id: uuid.UUID,
    scope: str,
    identifier: str,
    limit: int = 5,
    window_seconds: int = 900,
) -> None:
    """
    Record an attempt and raise HTTP 429 if the caller exceeds `limit` attempts
    within the last `window_seconds`.
    """
    now = time.time()
    key = f"t:{tenant_id}:rl:{scope}:{identifier.lower()}"
    cutoff = now - window_seconds

    timestamps: list[float] = cache.get(key) or []
    recent = [ts for ts in timestamps if ts > cutoff]

    if len(recent) >= limit:
        retry_after = max(1, int(window_seconds - (now - recent[0])))
        raise HttpError(
            429,
            f"Too many attempts. Please wait {retry_after} seconds before trying again.",
        )

    recent.append(now)
    cache.set(key, recent, timeout=window_seconds)


def reset_rate_limit(tenant_id: uuid.UUID, scope: str, identifier: str) -> None:
    key = f"t:{tenant_id}:rl:{scope}:{identifier.lower()}"
    cache.delete(key)
