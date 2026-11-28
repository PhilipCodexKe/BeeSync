"""Enable & Force PostgreSQL RLS on all 4 Step 4 Comms & Portal tables."""
from django.db import migrations
from apps.tenancy.rls import EnableRLS


class Migration(migrations.Migration):
    dependencies = [("comms", "0001_initial")]
    operations = [
        EnableRLS("comms_notification_template"),
        EnableRLS("comms_bulk_campaign"),
        EnableRLS("comms_outbox_message"),
        EnableRLS("comms_hotspot_portal_config"),
    ]
