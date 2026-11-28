"""
Step 3 Dramatiq background actors for non-blocking subscriber provisioning & expiry sweeps:
- `sync_subscription_to_router` (queue: critical)    -> provisions Hotspot/PPPoE user on MikroTik
- `disconnect_expired_subscriber` (queue: critical)  -> kicks expired user off MikroTik
- `sweep_expired_subscriptions` (queue: router_sync) -> transitions active -> grace / expired
"""
from __future__ import annotations

import uuid
from datetime import timedelta
import dramatiq
import structlog
from django.utils import timezone

from apps.billing.models import ServiceType, Subscription, SubscriptionStatus
from apps.network.models import SyncStatus
from apps.tenancy.models import Tenant
from apps.tenancy.rls import tenant_context
from router_service.transport import execute_with_circuit_breaker, get_transport
from workers.broker import QUEUE_CRITICAL, QUEUE_ROUTER_SYNC
from workers.network_tasks import _build_conn_config

logger = structlog.get_logger(__name__)


@dramatiq.actor(queue_name=QUEUE_CRITICAL, max_retries=5, min_backoff=10_000)
def sync_subscription_to_router(tenant_id: str, subscription_id: str) -> dict:
    tid = uuid.UUID(tenant_id)
    tenant = Tenant.objects.get(id=tid)
    with tenant_context(tid):
        sub = (
            Subscription.objects.select_related("customer", "plan", "router")
            .filter(id=subscription_id)
            .first()
        )
        if not sub:
            return {"status": "missing"}

        customer = sub.customer
        enc_pw = (
            customer.pppoe_password_enc
            if (sub.service_type == ServiceType.PPPOE and customer.pppoe_password_enc)
            else customer.password_enc
        )
        password = tenant.decrypt_secret(enc_pw, context="customer_pw") if enc_pw else ""

        cfg = _build_conn_config(tenant, sub.router)
        transport = get_transport(cfg.transport_mode)
        try:
            execute_with_circuit_breaker(
                cfg,
                transport.provision_subscriber,
                username=customer.username,
                password=password,
                service_type=sub.service_type,
                profile_name=sub.plan.name,
            )
            sub.sync_status = SyncStatus.SYNCED
            sub.last_sync_error = ""
            sub.save(update_fields=["sync_status", "last_sync_error", "updated_at"])
            return {"status": "synced", "username": customer.username}
        except Exception as exc:
            sub.sync_status = SyncStatus.FAILED
            sub.last_sync_error = str(exc)[:250]
            sub.save(update_fields=["sync_status", "last_sync_error", "updated_at"])
            logger.warning("subscription_sync_failed", sub_id=subscription_id, error=str(exc))
            return {"status": "failed", "error": str(exc)}


@dramatiq.actor(queue_name=QUEUE_CRITICAL, max_retries=4, min_backoff=10_000)
def disconnect_expired_subscriber(tenant_id: str, subscription_id: str) -> dict:
    tid = uuid.UUID(tenant_id)
    tenant = Tenant.objects.get(id=tid)
    with tenant_context(tid):
        sub = (
            Subscription.objects.select_related("customer", "router")
            .filter(id=subscription_id)
            .first()
        )
        if not sub:
            return {"status": "missing"}
        cfg = _build_conn_config(tenant, sub.router)
        transport = get_transport(cfg.transport_mode)
        try:
            execute_with_circuit_breaker(
                cfg,
                transport.disconnect_subscriber,
                username=sub.customer.username,
                service_type=sub.service_type,
            )
            sub.is_online = False
            sub.disconnection_reason = "Subscription expired"
            sub.save(update_fields=["is_online", "disconnection_reason", "updated_at"])
            return {"status": "disconnected"}
        except Exception as exc:
            logger.warning("disconnect_failed", sub_id=subscription_id, error=str(exc))
            return {"status": "failed", "error": str(exc)}


@dramatiq.actor(queue_name=QUEUE_ROUTER_SYNC, max_retries=2, min_backoff=30_000)
def sweep_expired_subscriptions(tenant_id: str, grace_days: int = 0) -> dict:
    """
    Periodic expiry sweeper:
    - Active subscriptions past `expires_on`:
      - PPPoE/Static with `grace_days > 0` transition into `GRACE` (preserving original_due_date).
      - Otherwise transition immediately to `EXPIRED` and disconnect on router.
    - Grace subscriptions past `grace_ends_on` transition to `EXPIRED` and disconnect.
    """
    tid = uuid.UUID(tenant_id)
    now = timezone.now()
    moved_to_grace = 0
    expired_ids: list[str] = []

    with tenant_context(tid):
        due_active = list(
            Subscription.objects.filter(
                status=SubscriptionStatus.ACTIVE,
                expires_on__lte=now,
            )
        )
        for sub in due_active:
            if grace_days > 0 and sub.service_type in (ServiceType.PPPOE, ServiceType.STATIC):
                sub.status = SubscriptionStatus.GRACE
                sub.original_due_date = sub.original_due_date or sub.expires_on
                sub.grace_ends_on = sub.expires_on + timedelta(days=grace_days)
                sub.save(update_fields=["status", "original_due_date", "grace_ends_on", "updated_at"])
                moved_to_grace += 1
            else:
                sub.status = SubscriptionStatus.EXPIRED
                sub.save(update_fields=["status", "updated_at"])
                expired_ids.append(str(sub.id))

        due_grace = list(
            Subscription.objects.filter(
                status=SubscriptionStatus.GRACE,
                grace_ends_on__lte=now,
            )
        )
        for sub in due_grace:
            sub.status = SubscriptionStatus.EXPIRED
            sub.save(update_fields=["status", "updated_at"])
            expired_ids.append(str(sub.id))

    for sid in expired_ids:
        disconnect_expired_subscriber.send(tenant_id, sid)

    return {"moved_to_grace": moved_to_grace, "expired": len(expired_ids)}
