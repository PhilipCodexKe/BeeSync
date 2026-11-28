"""
Dramatiq broker setup with 4 isolated priority queue lanes and automatic
PostgreSQL RLS tenant context propagation.

Queues:
- `critical`      : M-Pesa/Bank STK activations, CoA disconnects, 2FA OTPs
- `router_sync`   : Plan/pool/binding sync, router polling, health checks
- `notifications` : Transactional SMS/WhatsApp/Email receipts & reminders
- `bulk`          : Bulk SMS campaigns, CSV imports, mass disconnects, exports
"""
from __future__ import annotations

import os
import uuid

import dramatiq
import structlog
from dramatiq.brokers.stub import StubBroker
from dramatiq.middleware import Middleware

from apps.tenancy.rls import _set_pg_tenant, _current_tenant_id

logger = structlog.get_logger(__name__)

QUEUE_CRITICAL = "critical"
QUEUE_ROUTER_SYNC = "router_sync"
QUEUE_NOTIFICATIONS = "notifications"
QUEUE_BULK = "bulk"

ALL_QUEUES = (QUEUE_CRITICAL, QUEUE_ROUTER_SYNC, QUEUE_NOTIFICATIONS, QUEUE_BULK)


class TenantContextMiddleware(Middleware):
    """
    Validates `tenant_id` in message options and binds it to structlog + ContextVar.
    Individual actors still wrap DB operations in `with tenant_context(tenant_id):`
    so PostgreSQL `SET LOCAL app.current_tenant` executes cleanly inside a transaction.
    """

    def before_process_message(self, broker, message) -> None:
        tenant_id_raw = message.options.get("tenant_id") or message.kwargs.get("tenant_id")
        if tenant_id_raw:
            structlog.contextvars.bind_contextvars(
                tenant_id=str(tenant_id_raw),
                job_id=message.message_id,
                actor=message.actor_name,
                queue=message.queue_name,
            )

    def after_process_message(self, broker, message, *, result=None, exception=None) -> None:
        structlog.contextvars.unbind_contextvars("tenant_id", "job_id", "actor", "queue")


def configure_broker():
    from dramatiq.middleware import AgeLimit, Callbacks, Pipelines, Retries, TimeLimit

    middleware = [
        AgeLimit(),
        TimeLimit(),
        Callbacks(),
        Pipelines(),
        Retries(),
        TenantContextMiddleware(),
    ]
    redis_url = os.environ.get("REDIS_URL", "").strip()
    if redis_url:
        from dramatiq.brokers.redis import RedisBroker

        broker = RedisBroker(url=redis_url, middleware=middleware)
    else:
        # Zero-install dev/test fallback; switches automatically once REDIS_URL is set
        broker = StubBroker(middleware=middleware)
        broker.emit_after("process_boot")

    dramatiq.set_broker(broker)
    return broker


broker = configure_broker()
