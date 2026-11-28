"""
Background worker (Dramatiq) queue routing, tenant RLS propagation & Circuit Breaker tests.
"""
from __future__ import annotations

import pytest

from apps.iam.models import AuditLog
from apps.tenancy.rls import tenant_context
from workers.broker import QUEUE_BULK, QUEUE_CRITICAL, broker
from workers.circuit_breaker import CircuitBreaker, CircuitOpenError
from workers.tasks import purge_expired_audit_logs, record_worker_heartbeat


def test_dramatiq_priority_queue_routing_and_tenant_rls(tenants):
    nexova, alpha = tenants

    # Verify strict priority queue assignment
    assert record_worker_heartbeat.queue_name == QUEUE_CRITICAL
    assert purge_expired_audit_logs.queue_name == QUEUE_BULK

    # Verify message enqueues cleanly onto the StubBroker critical queue
    msg = record_worker_heartbeat.send(str(nexova.id), note="step1_check")
    assert msg.queue_name == QUEUE_CRITICAL
    broker.flush_all()

    # Execute actor directly (safe on single-writer SQLite tests as well as Postgres)
    audit_id = record_worker_heartbeat(str(nexova.id), note="step1_check")
    assert audit_id

    # Strictly isolated to Nexova — invisible to Alpha!
    with tenant_context(nexova.id):
        assert AuditLog.objects.filter(id=audit_id, action="worker.heartbeat").count() == 1

    with tenant_context(alpha.id):
        assert AuditLog.objects.filter(action="worker.heartbeat").count() == 0


def test_circuit_breaker_opens_after_3_failures(tenants):
    nexova, _ = tenants
    cb = CircuitBreaker(nexova.id, resource_key="router-14", failure_threshold=3, cooldown_seconds=60)
    assert cb.state() == "CLOSED"

    def dead_router():
        raise TimeoutError("Router unreachable")

    for _ in range(3):
        with pytest.raises(TimeoutError):
            cb.call(dead_router)

    assert cb.state() == "OPEN"
    with pytest.raises(CircuitOpenError):
        cb.call(lambda: "should_not_run")

    # Recovery after probe success
    cb.record_success()
    assert cb.state() == "CLOSED"
    assert cb.call(lambda: "online") == "online"
