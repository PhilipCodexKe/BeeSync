"""
Enable & Force fail-closed PostgreSQL Row-Level Security (RLS) on all 5 Step 2 Network tables.
"""
from django.db import migrations
from apps.tenancy.rls import EnableRLS


class Migration(migrations.Migration):
    dependencies = [
        ("network", "0001_initial"),
    ]

    operations = [
        EnableRLS("network_router"),
        EnableRLS("network_ip_pool"),
        EnableRLS("network_bandwidth_profile"),
        EnableRLS("network_pcq_pool"),
        EnableRLS("network_router_backup"),
    ]
