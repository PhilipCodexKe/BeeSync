"""
Enable & Force fail-closed PostgreSQL Row-Level Security (RLS) on all 6 Step 3 Billing tables.
"""
from django.db import migrations
from apps.tenancy.rls import EnableRLS


class Migration(migrations.Migration):
    dependencies = [
        ("billing", "0001_initial"),
    ]

    operations = [
        EnableRLS("billing_service_plan"),
        EnableRLS("billing_fup_profile"),
        EnableRLS("billing_customer"),
        EnableRLS("billing_blocked_entity"),
        EnableRLS("billing_subscription"),
        EnableRLS("billing_wallet_ledger"),
    ]
