"""
Step 4 Messaging & Captive Portal Models (ALL tenant-scoped with PostgreSQL RLS):
- NotificationTemplate : 12 configurable SMS/WhatsApp/Email templates + Renew/Login link toggles
- BulkCampaign         : Parent resumable campaign job (total/sent/failed/dry_run)
- OutboxMessage        : Per-recipient delivery state (PENDING -> SENT | FAILED) for 1-click Retry Failed
- HotspotPortalConfig  : 23 Captive Portal settings generating ultra-lightweight (<12 KB) login.html
"""
from __future__ import annotations

from django.db import models
from apps.billing.models import Customer
from apps.iam.models import User
from apps.network.models import Router
from apps.tenancy.models import TenantAwareModel


class MessageChannel(models.TextChoices):
    SMS = "sms", "SMS"
    WHATSAPP = "whatsapp", "WhatsApp"
    EMAIL = "email", "Email"
    APP_INBOX = "app_inbox", "App Inbox (Free)"


class NotificationTemplate(TenantAwareModel):
    template_key = models.CharField(max_length=48)
    title = models.CharField(max_length=120)
    body = models.TextField()
    is_enabled = models.BooleanField(default=True)
    append_renew_link = models.BooleanField(default=False)
    append_hotspot_login_link = models.BooleanField(default=False)

    class Meta:
        db_table = "comms_notification_template"
        constraints = [
            models.UniqueConstraint(
                fields=["tenant_id", "template_key"],
                name="uniq_comms_tpl_key",
            )
        ]


class CampaignStatus(models.TextChoices):
    QUEUED = "queued", "Queued"
    RUNNING = "running", "Running"
    COMPLETED = "completed", "Completed"
    FAILED = "failed", "Failed"


class BulkCampaign(TenantAwareModel):
    name = models.CharField(max_length=140)
    channel = models.CharField(max_length=16, choices=MessageChannel.choices, default=MessageChannel.SMS)
    audience_filter = models.CharField(max_length=64, default="all")
    message_template = models.TextField()
    batch_size = models.PositiveSmallIntegerField(default=20)
    delay_seconds = models.PositiveSmallIntegerField(default=0)
    is_dry_run = models.BooleanField(default=False)

    total_count = models.PositiveIntegerField(default=0)
    sent_count = models.PositiveIntegerField(default=0)
    failed_count = models.PositiveIntegerField(default=0)
    status = models.CharField(
        max_length=16, choices=CampaignStatus.choices, default=CampaignStatus.QUEUED, db_index=True
    )
    created_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True)

    class Meta:
        db_table = "comms_bulk_campaign"
        ordering = ["-created_at"]


class OutboxStatus(models.TextChoices):
    PENDING = "pending", "Pending"
    SENT = "sent", "Sent"
    FAILED = "failed", "Failed"
    DRY_RUN = "dry_run", "Dry Run (Not Sent)"


class OutboxMessage(TenantAwareModel):
    """Per-recipient outbox row enabling crash-proof resume & 1-click Retry Failed Only."""

    campaign = models.ForeignKey(
        BulkCampaign, on_delete=models.CASCADE, null=True, blank=True, related_name="messages"
    )
    customer = models.ForeignKey(Customer, on_delete=models.SET_NULL, null=True, blank=True)
    channel = models.CharField(max_length=16, choices=MessageChannel.choices, default=MessageChannel.SMS)
    recipient = models.CharField(max_length=120)
    recipient_name = models.CharField(max_length=150, blank=True, default="")
    rendered_body = models.TextField()
    sms_segments = models.PositiveSmallIntegerField(default=1)
    status = models.CharField(
        max_length=16, choices=OutboxStatus.choices, default=OutboxStatus.PENDING, db_index=True
    )
    provider_ref = models.CharField(max_length=80, blank=True, default="")
    error_message = models.CharField(max_length=255, blank=True, default="")
    sent_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "comms_outbox_message"
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["tenant_id", "status", "-created_at"], name="idx_comms_outbox_st"),
            models.Index(fields=["tenant_id", "campaign", "status"], name="idx_comms_outbox_camp"),
        ]


class HotspotPortalConfig(TenantAwareModel):
    """Stores the 23 Captive Portal settings & generates <12 KB vanilla login.html for MikroTik."""

    router = models.ForeignKey(Router, on_delete=models.CASCADE, null=True, blank=True, related_name="portal_configs")
    page_title = models.CharField(max_length=120, default="Fast WiFi Hotspot")
    tagline = models.CharField(max_length=200, default="Instant High-Speed Internet • Pay via M-Pesa")
    support_phone = models.CharField(max_length=32, blank=True, default="0700000000")
    color_scheme = models.CharField(max_length=20, default="blue")

    enable_free_trial = models.BooleanField(default=False)
    enable_vouchers = models.BooleanField(default=True)
    enable_tv_binding = models.BooleanField(default=True)
    enable_loyalty_panel = models.BooleanField(default=False)
    ask_mpesa_name = models.BooleanField(default=True)
    package_category_tabs = models.BooleanField(default=True)

    enable_help_note = models.BooleanField(default=False)
    help_note = models.TextField(blank=True, default="")
    enable_faq = models.BooleanField(default=True)
    faq_json = models.JSONField(default=list, blank=True)

    redirect_url = models.CharField(max_length=255, blank=True, default="")
    instagram_url = models.CharField(max_length=255, blank=True, default="")
    facebook_url = models.CharField(max_length=255, blank=True, default="")
    tiktok_url = models.CharField(max_length=255, blank=True, default="")

    last_uploaded_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "comms_hotspot_portal_config"
        ordering = ["-updated_at"]
