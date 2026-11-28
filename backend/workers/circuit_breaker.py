"""
Redis/Cache-backed Per-Router Circuit Breaker.

Prevents offline MikroTik routers from stalling workers or hammering dead VPN tunnels:
- CLOSED    : Normal traffic flows.
- OPEN      : Triggered after `failure_threshold` consecutive failures; immediately
              fast-fails calls for `cooldown_seconds` without opening TCP sockets.
- HALF_OPEN : After cooldown expires, allows a single probe call to recover.
"""
from __future__ import annotations

import time
import uuid
from django.core.cache import cache


class CircuitOpenError(RuntimeError):
    """Raised immediately when a target router's circuit breaker is OPEN."""


class CircuitBreaker:
    def __init__(
        self,
        tenant_id: uuid.UUID,
        resource_key: str,
        failure_threshold: int = 3,
        cooldown_seconds: int = 60,
    ) -> None:
        self.tenant_id = tenant_id
        self.resource_key = resource_key
        self.failure_threshold = failure_threshold
        self.cooldown_seconds = cooldown_seconds
        self._base_key = f"t:{tenant_id}:cb:{resource_key}"

    @property
    def _fail_key(self) -> str:
        return f"{self._base_key}:fails"

    @property
    def _open_until_key(self) -> str:
        return f"{self._base_key}:open_until"

    def state(self) -> str:
        open_until = cache.get(self._open_until_key)
        if open_until and time.time() < float(open_until):
            return "OPEN"
        if open_until:
            return "HALF_OPEN"
        return "CLOSED"

    def allow_request(self) -> bool:
        return self.state() != "OPEN"

    def record_success(self) -> None:
        cache.delete_many([self._fail_key, self._open_until_key])

    def record_failure(self) -> str:
        fails = int(cache.get(self._fail_key) or 0) + 1
        cache.set(self._fail_key, fails, timeout=self.cooldown_seconds * 5)
        if fails >= self.failure_threshold:
            open_until = time.time() + self.cooldown_seconds
            cache.set(self._open_until_key, open_until, timeout=self.cooldown_seconds + 30)
            return "OPEN"
        return "CLOSED"

    def call(self, fn, *args, **kwargs):
        if not self.allow_request():
            raise CircuitOpenError(
                f"Circuit breaker OPEN for '{self.resource_key}' — skipping unreachable target."
            )
        try:
            result = fn(*args, **kwargs)
        except Exception:
            self.record_failure()
            raise
        self.record_success()
        return result
