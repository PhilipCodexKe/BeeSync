"""Enable & Force PostgreSQL RLS on all 4 Step 4 Payments tables."""
from django.db import migrations
from apps.tenancy.rls import EnableRLS


class Migration(migrations.Migration):
    dependencies = [("payments", "0001_initial")]
    operations = [
        EnableRLS("payments_gateway_config"),
        EnableRLS("payments_transaction"),
        EnableRLS("payments_invoice"),
        EnableRLS("payments_backup_bridge_phone"),
    ]
