"""Enable & Force PostgreSQL RLS on all 7 Step 5 Growth tables."""
from django.db import migrations
from apps.tenancy.rls import EnableRLS


class Migration(migrations.Migration):
    dependencies = [("growth", "0001_initial")]
    operations = [
        EnableRLS("growth_voucher_batch"),
        EnableRLS("growth_voucher"),
        EnableRLS("growth_agent_wallet"),
        EnableRLS("growth_ip_binding"),
        EnableRLS("growth_loyalty_config"),
        EnableRLS("growth_loyalty_reward"),
        EnableRLS("growth_loyalty_ledger"),
    ]
