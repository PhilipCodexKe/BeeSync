"""
Step 4 Messaging (GSM-7 Bulk SMS/WhatsApp/Email) & Vanilla Captive Portal Generator API.
Mounted at `/api/comms/*`.
"""
from __future__ import annotations

from datetime import datetime
from django.db import transaction
from django.http import HttpRequest, HttpResponse
from ninja import Query, Router as NinjaRouter, Schema, Status
from ninja.errors import HttpError
from pydantic import Field

from apps.billing.models import Customer, ServicePlan, ServiceType, Subscription, SubscriptionStatus
from apps.comms.gsm7 import count_gsm7_segments, render_template_vars, sanitize_gsm7
from apps.comms.models import (
    BulkCampaign,
    CampaignStatus,
    HotspotPortalConfig,
    MessageChannel,
    OutboxMessage,
    OutboxStatus,
)
from apps.comms.portal_renderer import render_captive_portal_html
from apps.iam.auth import record_audit, tenant_session_auth
from apps.iam.models import User
from apps.iam.permissions import assert_permission
from apps.iam.schemas import MessageOut, StrictSchema
from apps.network.models import Router
from workers.step4_tasks import process_bulk_campaign

comms_router = NinjaRouter(auth=tenant_session_auth)


class GsmPreviewIn(StrictSchema):
    text: str = Field(max_length=2000)


class GsmPreviewOut(Schema):
    sanitized: str
    septets: int
    segments: int
    was_modified: bool


class CampaignCreateIn(StrictSchema):
    name: str = Field(min_length=2, max_length=140)
    channel: str = Field(default="sms")
    audience: str = Field(default="all")  # all | active | expired | hotspot | pppoe | static | single
    customer_id: str | None = None
    router_id: str | None = None
    message_template: str = Field(min_length=1, max_length=1600)
    batch_size: int = Field(default=20, ge=5, le=60)
    delay_seconds: int = Field(default=0, ge=0, le=60)
    is_dry_run: bool = False


class CampaignOut(Schema):
    id: str
    name: str
    channel: str
    audience_filter: str
    is_dry_run: bool
    total_count: int
    sent_count: int
    failed_count: int
    status: str
    created_at: datetime


class OutboxOut(Schema):
    id: str
    channel: str
    recipient: str
    recipient_name: str
    rendered_body: str
    sms_segments: int
    status: str
    provider_ref: str
    error_message: str
    sent_at: datetime | None
    created_at: datetime


class OutboxSummaryOut(Schema):
    total: int
    sent: int
    failed: int
    pending: int
    items: list[OutboxOut]


class PortalConfigIn(StrictSchema):
    router_id: str | None = None
    page_title: str = Field(min_length=2, max_length=120)
    tagline: str = Field(min_length=2, max_length=200)
    support_phone: str = Field(default="", max_length=32)
    color_scheme: str = Field(default="blue")
    enable_free_trial: bool = False
    enable_vouchers: bool = True
    enable_tv_binding: bool = True
    enable_loyalty_panel: bool = False
    ask_mpesa_name: bool = True
    package_category_tabs: bool = True
    enable_help_note: bool = False
    help_note: str = Field(default="", max_length=1000)
    enable_faq: bool = True
    faq_json: list[dict] = Field(default_factory=list)
    redirect_url: str = Field(default="", max_length=255)
    instagram_url: str = Field(default="", max_length=255)
    facebook_url: str = Field(default="", max_length=255)
    tiktok_url: str = Field(default="", max_length=255)


class PortalConfigOut(Schema):
    id: str
    router_id: str | None
    page_title: str
    tagline: str
    support_phone: str
    color_scheme: str
    enable_free_trial: bool
    enable_vouchers: bool
    enable_tv_binding: bool
    enable_loyalty_panel: bool
    ask_mpesa_name: bool
    package_category_tabs: bool
    enable_help_note: bool
    help_note: str
    enable_faq: bool
    faq_json: list[dict]
    redirect_url: str
    instagram_url: str
    facebook_url: str
    tiktok_url: str
    rendered_html_bytes: int


# =============================================================================
# 1. GSM-7 Preview, Resumable Bulk Campaigns & Outbox History
# =============================================================================

@comms_router.post("/gsm7-preview", response=GsmPreviewOut)
def preview_gsm7(request: HttpRequest, payload: GsmPreviewIn) -> GsmPreviewOut:
    sanitized = sanitize_gsm7(payload.text)
    septets, segments = count_gsm7_segments(payload.text)
    return GsmPreviewOut(
        sanitized=sanitized,
        septets=septets,
        segments=segments,
        was_modified=(sanitized != payload.text.strip()),
    )


@comms_router.get("/campaigns", response=list[CampaignOut])
def list_campaigns(request: HttpRequest) -> list[CampaignOut]:
    assert_permission(request, "notifications")
    return [
        CampaignOut(
            id=str(c.id),
            name=c.name,
            channel=c.channel,
            audience_filter=c.audience_filter,
            is_dry_run=c.is_dry_run,
            total_count=c.total_count,
            sent_count=c.sent_count,
            failed_count=c.failed_count,
            status=c.status,
            created_at=c.created_at,
        )
        for c in BulkCampaign.objects.all()[:50]
    ]


@comms_router.post("/campaigns", response={201: CampaignOut})
def create_campaign(request: HttpRequest, payload: CampaignCreateIn):
    """
    Non-blocking resumable bulk campaign creator (<50ms response!):
    Materializes per-recipient OutboxMessage rows (PENDING) and dispatches on `bulk` lane.
    """
    assert_permission(request, "notifications")
    if payload.channel not in {c.value for c in MessageChannel}:
        raise HttpError(422, "Invalid channel.")

    tenant = request.tenant  # type: ignore[attr-defined]
    actor: User = request.auth  # type: ignore[attr-defined]

    qs = Customer.objects.filter(deleted_at__isnull=True)
    if payload.router_id:
        qs = qs.filter(router_id=payload.router_id)
    if payload.audience == "single" and payload.customer_id:
        qs = qs.filter(id=payload.customer_id)
    elif payload.audience in ("hotspot", "pppoe", "static"):
        qs = qs.filter(service_type=payload.audience)
    elif payload.audience == "active":
        active_ids = Subscription.objects.filter(status=SubscriptionStatus.ACTIVE).values_list("customer_id", flat=True)
        qs = qs.filter(id__in=active_ids)
    elif payload.audience == "expired":
        exp_ids = Subscription.objects.filter(status=SubscriptionStatus.EXPIRED).values_list("customer_id", flat=True)
        qs = qs.filter(id__in=exp_ids)

    recipients = list(qs[:1000])

    with transaction.atomic():
        camp = BulkCampaign.objects.create(
            tenant_id=tenant.id,
            name=payload.name.strip(),
            channel=payload.channel,
            audience_filter=payload.audience,
            message_template=payload.message_template,
            batch_size=payload.batch_size,
            delay_seconds=payload.delay_seconds,
            is_dry_run=payload.is_dry_run,
            total_count=len(recipients),
            status=CampaignStatus.QUEUED,
            created_by=actor,
        )

        outbox_rows: list[OutboxMessage] = []
        for cust in recipients:
            rendered = render_template_vars(
                payload.message_template,
                {
                    "name": cust.full_name,
                    "user_name": cust.username,
                    "phone": cust.phone,
                    "company_name": tenant.name,
                },
            )
            if payload.channel == MessageChannel.SMS:
                rendered = sanitize_gsm7(rendered)
                _, segs = count_gsm7_segments(rendered)
            else:
                segs = 1
            dest = cust.email if payload.channel == MessageChannel.EMAIL else cust.phone
            outbox_rows.append(
                OutboxMessage(
                    tenant_id=tenant.id,
                    campaign=camp,
                    customer=cust,
                    channel=payload.channel,
                    recipient=dest,
                    recipient_name=cust.full_name,
                    rendered_body=rendered,
                    sms_segments=segs or 1,
                    status=OutboxStatus.PENDING,
                )
            )
        OutboxMessage.objects.bulk_create(outbox_rows)

        tid, cid = str(tenant.id), str(camp.id)
        transaction.on_commit(lambda: process_bulk_campaign.send(tid, cid))

    record_audit(
        request,
        action="comms.campaign_queued",
        target_type="campaign",
        target_id=str(camp.id),
        diff={"channel": camp.channel, "total": camp.total_count, "dry_run": camp.is_dry_run},
    )
    return Status(
        201,
        CampaignOut(
            id=str(camp.id),
            name=camp.name,
            channel=camp.channel,
            audience_filter=camp.audience_filter,
            is_dry_run=camp.is_dry_run,
            total_count=camp.total_count,
            sent_count=camp.sent_count,
            failed_count=camp.failed_count,
            status=camp.status,
            created_at=camp.created_at,
        ),
    )


@comms_router.get("/outbox", response=OutboxSummaryOut)
def list_outbox(
    request: HttpRequest,
    channel: str = Query(default=""),
    status: str = Query(default=""),
) -> OutboxSummaryOut:
    assert_permission(request, "notifications")
    all_qs = OutboxMessage.objects.all()
    filtered = all_qs
    if channel.strip():
        filtered = filtered.filter(channel=channel.strip())
    if status.strip():
        filtered = filtered.filter(status=status.strip())
    return OutboxSummaryOut(
        total=all_qs.count(),
        sent=all_qs.filter(status__in=[OutboxStatus.SENT, OutboxStatus.DRY_RUN]).count(),
        failed=all_qs.filter(status=OutboxStatus.FAILED).count(),
        pending=all_qs.filter(status=OutboxStatus.PENDING).count(),
        items=[
            OutboxOut(
                id=str(m.id),
                channel=m.channel,
                recipient=m.recipient,
                recipient_name=m.recipient_name,
                rendered_body=m.rendered_body,
                sms_segments=m.sms_segments,
                status=m.status,
                provider_ref=m.provider_ref,
                error_message=m.error_message,
                sent_at=m.sent_at,
                created_at=m.created_at,
            )
            for m in filtered[:150]
        ],
    )


@comms_router.post("/outbox/retry-failed", response=MessageOut)
def retry_failed_messages(request: HttpRequest) -> MessageOut:
    """Retry failed non-WhatsApp messages (WhatsApp excluded to avoid account bans)."""
    assert_permission(request, "notifications")
    updated = OutboxMessage.objects.filter(status=OutboxStatus.FAILED).exclude(
        channel=MessageChannel.WHATSAPP
    ).update(status=OutboxStatus.PENDING, error_message="")
    return MessageOut(detail=f"Re-queued {updated} failed non-WhatsApp message(s).")


# =============================================================================
# 2. Captive Portal Settings & Ultra-Lightweight (<12 KB) HTML Generator
# =============================================================================

def _get_or_init_portal_config(tenant) -> HotspotPortalConfig:
    cfg = HotspotPortalConfig.objects.first()
    if cfg is None:
        cfg = HotspotPortalConfig.objects.create(
            tenant_id=tenant.id,
            page_title=f"{tenant.name} WiFi",
            tagline="Instant High-Speed Internet • Pay via M-Pesa",
            faq_json=[
                {"q": "How do I connect after paying?", "a": "Enter your M-Pesa PIN and wait 5 seconds for auto-login."},
                {"q": "Paid but still offline?", "a": "Call support with your M-Pesa confirmation code."},
            ],
        )
    return cfg


def _serialize_portal(tenant, cfg: HotspotPortalConfig) -> PortalConfigOut:
    plans = list(
        ServicePlan.objects.filter(
            service_type=ServiceType.HOTSPOT, is_enabled=True, deleted_at__isnull=True
        )[:20]
    )
    rendered = render_captive_portal_html(tenant, cfg, plans)
    return PortalConfigOut(
        id=str(cfg.id),
        router_id=str(cfg.router_id) if cfg.router_id else None,
        page_title=cfg.page_title,
        tagline=cfg.tagline,
        support_phone=cfg.support_phone,
        color_scheme=cfg.color_scheme,
        enable_free_trial=cfg.enable_free_trial,
        enable_vouchers=cfg.enable_vouchers,
        enable_tv_binding=cfg.enable_tv_binding,
        enable_loyalty_panel=cfg.enable_loyalty_panel,
        ask_mpesa_name=cfg.ask_mpesa_name,
        package_category_tabs=cfg.package_category_tabs,
        enable_help_note=cfg.enable_help_note,
        help_note=cfg.help_note,
        enable_faq=cfg.enable_faq,
        faq_json=cfg.faq_json or [],
        redirect_url=cfg.redirect_url,
        instagram_url=cfg.instagram_url,
        facebook_url=cfg.facebook_url,
        tiktok_url=cfg.tiktok_url,
        rendered_html_bytes=len(rendered.encode("utf-8")),
    )


@comms_router.get("/portal-config", response=PortalConfigOut)
def get_portal_config(request: HttpRequest) -> PortalConfigOut:
    assert_permission(request, "static_pages")
    tenant = request.tenant  # type: ignore[attr-defined]
    return _serialize_portal(tenant, _get_or_init_portal_config(tenant))


@comms_router.put("/portal-config", response=PortalConfigOut)
def save_portal_config(request: HttpRequest, payload: PortalConfigIn) -> PortalConfigOut:
    assert_permission(request, "static_pages")
    tenant = request.tenant  # type: ignore[attr-defined]
    cfg = _get_or_init_portal_config(tenant)
    data = payload.dict()
    rid = data.pop("router_id", None)
    cfg.router = Router.objects.filter(id=rid, deleted_at__isnull=True).first() if rid else None
    for k, v in data.items():
        setattr(cfg, k, v)
    cfg.save()
    record_audit(request, action="comms.portal_config_saved", target_type="portal", target_id=str(cfg.id))
    return _serialize_portal(tenant, cfg)


@comms_router.get("/portal-preview")
def preview_portal_html(request: HttpRequest, download: bool = Query(default=False)):
    """Return the exact <12 KB vanilla HTML captive portal for live iframe preview or download."""
    assert_permission(request, "static_pages")
    tenant = request.tenant  # type: ignore[attr-defined]
    cfg = _get_or_init_portal_config(tenant)
    plan_qs = ServicePlan.objects.filter(
        service_type=ServiceType.HOTSPOT, is_enabled=True, deleted_at__isnull=True
    )
    if cfg.router_id:
        plan_qs = plan_qs.filter(router_id=cfg.router_id)
    html_out = render_captive_portal_html(tenant, cfg, list(plan_qs[:20]))
    resp = HttpResponse(html_out, content_type="text/html; charset=utf-8")
    if download:
        resp["Content-Disposition"] = 'attachment; filename="login.html"'
    return resp
