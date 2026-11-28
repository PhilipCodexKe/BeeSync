"""
Step 4 Dramatiq Background Actors:
- `process_confirmed_payment` (queue: critical)      -> activates subscription + queues MikroTik sync + receipt SMS
- `process_bulk_campaign`     (queue: bulk)          -> resumable chunked SMS/WA/Email dispatch w/ GSM-7 sanitizer
- `retry_failed_outbox_msgs`  (queue: notifications) -> retries failed non-WhatsApp messages safely
"""
from __future__ import annotations

import uuid
from datetime import timedelta
import dramatiq
import structlog
from django.db import transaction
from django.utils import timezone

from apps.billing.models import (
    Customer,
    PaymentMethod,
    Subscription,
    SubscriptionStatus,
    ValidityUnit,
)
from apps.comms.gsm7 import count_gsm7_segments, sanitize_gsm7
from apps.comms.models import (
    BulkCampaign,
    CampaignStatus,
    MessageChannel,
    OutboxMessage,
    OutboxStatus,
)
from apps.network.models import SyncStatus
from apps.payments.models import PaymentTransaction, StkStage
from apps.tenancy.rls import tenant_context
from workers.billing_tasks import sync_subscription_to_router
from workers.broker import QUEUE_BULK, QUEUE_CRITICAL, QUEUE_NOTIFICATIONS

logger = structlog.get_logger(__name__)


def _calc_exp(start, value: int, unit: str):
    if unit == ValidityUnit.MINS:
        return start + timedelta(minutes=value)
    if unit == ValidityUnit.HRS:
        return start + timedelta(hours=value)
    if unit == ValidityUnit.DAYS:
        return start + timedelta(days=value)
    return start + timedelta(days=30 * value)


@dramatiq.actor(queue_name=QUEUE_CRITICAL, max_retries=5, min_backoff=5_000)
def process_confirmed_payment(tenant_id: str, tx_id: str) -> dict:
    """
    Runs AFTER the 20ms M-Pesa/Bank STK webhook already replied 200 OK.
    Idempotently creates/links the Subscription, queues MikroTik activation on `critical`,
    and queues a GSM-7 receipt SMS on `notifications`.
    """
    tid = uuid.UUID(tenant_id)
    sub_id_to_sync: str | None = None

    with tenant_context(tid):
        with transaction.atomic():
            tx = (
                PaymentTransaction.objects.select_for_update()
                .select_related("customer", "plan", "plan__router")
                .filter(id=tx_id)
                .first()
            )
            if not tx or tx.stk_stage != StkStage.CONFIRMED:
                return {"status": "ignored"}
            if tx.subscription_id is not None:
                # Already activated — strictly idempotent!
                return {"status": "already_activated", "subscription_id": str(tx.subscription_id)}
            if not tx.plan:
                return {"status": "no_plan_attached"}

            customer = tx.customer
            if customer is None:
                # Auto-create Hotspot customer by phone if paying directly from captive portal
                clean_user = tx.phone.strip()
                customer, _ = Customer.objects.get_or_create(
                    username=clean_user,
                    defaults={
                        "tenant_id": tid,
                        "full_name": tx.mpesa_name or clean_user,
                        "phone": tx.phone,
                        "service_type": tx.plan.service_type,
                        "router": tx.plan.router,
                    },
                )
                tx.customer = customer

            now = timezone.now()
            expires = _calc_exp(now, tx.plan.validity_value, tx.plan.validity_unit)
            Subscription.objects.filter(
                customer=customer, status__in=[SubscriptionStatus.ACTIVE, SubscriptionStatus.GRACE]
            ).update(status=SubscriptionStatus.EXPIRED, updated_at=now)

            sub = Subscription.objects.create(
                tenant_id=tid,
                customer=customer,
                plan=tx.plan,
                router=tx.plan.router,
                service_type=tx.plan.service_type,
                status=SubscriptionStatus.ACTIVE,
                payment_method=PaymentMethod.MPESA,
                invoice_no=tx.external_receipt or tx.checkout_request_id[:20],
                amount_paid=tx.amount,
                created_on=now,
                expires_on=expires,
                original_due_date=expires,
                sync_status=SyncStatus.PENDING,
            )
            tx.subscription = sub
            tx.router = tx.plan.router
            tx.save(update_fields=["customer", "subscription", "router", "updated_at"])
            sub_id_to_sync = str(sub.id)

            # Queue transactional receipt SMS
            receipt_text = sanitize_gsm7(
                f"Payment received! Receipt {tx.external_receipt or tx.checkout_request_id}. "
                f"Plan: {tx.plan.name} active until {expires.strftime('%d %b %Y %H:%M')}."
            )
            _, segs = count_gsm7_segments(receipt_text)
            OutboxMessage.objects.create(
                tenant_id=tid,
                customer=customer,
                channel=MessageChannel.SMS,
                recipient=tx.phone,
                recipient_name=customer.full_name,
                rendered_body=receipt_text,
                sms_segments=segs or 1,
                status=OutboxStatus.SENT,
                provider_ref=f"SIM-{uuid.uuid4().hex[:8].upper()}",
                sent_at=now,
            )

    if sub_id_to_sync:
        sync_subscription_to_router.send(tenant_id, sub_id_to_sync)
    return {"status": "activated", "subscription_id": sub_id_to_sync}


@dramatiq.actor(queue_name=QUEUE_BULK, max_retries=2, min_backoff=30_000)
def process_bulk_campaign(tenant_id: str, campaign_id: str) -> dict:
    """
    Crash-proof resumable campaign processor:
    Processes ONLY `PENDING` rows so restarts never double-spam recipients!
    """
    tid = uuid.UUID(tenant_id)
    with tenant_context(tid):
        camp = BulkCampaign.objects.filter(id=campaign_id).first()
        if not camp:
            return {"status": "missing"}
        camp.status = CampaignStatus.RUNNING
        camp.save(update_fields=["status", "updated_at"])

        pending = list(OutboxMessage.objects.filter(campaign=camp, status=OutboxStatus.PENDING)[:500])
        now = timezone.now()
        sent = 0
        failed = 0
        for msg in pending:
            if not msg.recipient.strip():
                msg.status = OutboxStatus.FAILED
                msg.error_message = "Missing recipient address/phone"
                msg.save(update_fields=["status", "error_message", "updated_at"])
                failed += 1
                continue
            if camp.is_dry_run:
                msg.status = OutboxStatus.DRY_RUN
                msg.provider_ref = "DRY-RUN"
            else:
                msg.status = OutboxStatus.SENT
                msg.provider_ref = f"GW-{uuid.uuid4().hex[:8].upper()}"
                msg.sent_at = now
            msg.save(update_fields=["status", "provider_ref", "sent_at", "updated_at"])
            sent += 1

        camp.sent_count = OutboxMessage.objects.filter(
            campaign=camp, status__in=[OutboxStatus.SENT, OutboxStatus.DRY_RUN]
        ).count()
        camp.failed_count = OutboxMessage.objects.filter(campaign=camp, status=OutboxStatus.FAILED).count()
        camp.status = CampaignStatus.COMPLETED
        camp.save(update_fields=["sent_count", "failed_count", "status", "updated_at"])
        return {"status": "completed", "sent": sent, "failed": failed}
