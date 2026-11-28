"""
Core Step 1 Dramatiq actors verifying tenant-scoped RLS execution across priority queues.
"""
from __future__ import annotations

import uuid
from datetime import timedelta

import dramatiq
import structlog
from django.utils import timezone

from apps.iam.models import AuditLog
from apps.tenancy.rls import tenant_context
from workers.broker import QUEUE_BULK, QUEUE_CRITICAL

logger = structlog.get_logger(__name__)


@dramatiq.actor(queue_name=QUEUE_CRITICAL, max_retries=3, min_backoff=10_000)
def record_worker_heartbeat(tenant_id: str, note: str = "worker_ok") -> str:
    """Smoke actor proving a background job executes strictly inside PostgreSQL RLS."""
    tid = uuid.UUID(tenant_id)
    with tenant_context(tid):
        entry = AuditLog.objects.create(
            tenant_id=tid,
            actor_username="system_worker",
            action="worker.heartbeat",
            target_type="tenant",
            target_id=str(tid),
            diff_json={"note": note},
        )
        logger.info("worker_heartbeat_recorded", audit_id=str(entry.id))
        return str(entry.id)


@dramatiq.actor(queue_name=QUEUE_BULK, max_retries=2, min_backoff=30_000)
def purge_expired_audit_logs(tenant_id: str, keep_days: int = 90) -> int:
    """Tenant-scoped log retention cleanup running on the low-priority bulk queue."""
    tid = uuid.UUID(tenant_id)
    cutoff = timezone.now() - timedelta(days=max(7, keep_days))
    with tenant_context(tid):
        deleted, _ = AuditLog.objects.filter(created_at__lt=cutoff).delete()
        logger.info("audit_logs_purged", deleted=deleted, keep_days=keep_days)
        return deleted
