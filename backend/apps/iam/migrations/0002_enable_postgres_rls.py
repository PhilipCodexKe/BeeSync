"""
Enable & Force fail-closed PostgreSQL Row-Level Security (RLS) on every IAM table.
Safe no-op on SQLite; kernel-enforced isolation on PostgreSQL 16 (Supabase or Docker).
"""
from django.db import migrations
from apps.tenancy.rls import EnableRLS


class Migration(migrations.Migration):
    dependencies = [
        ("iam", "0001_initial"),
    ]

    operations = [
        EnableRLS("iam_user"),
        EnableRLS("iam_user_session"),
        EnableRLS("iam_audit_log"),
        EnableRLS("iam_recycle_bin"),
        EnableRLS("iam_user_favorite"),
    ]
