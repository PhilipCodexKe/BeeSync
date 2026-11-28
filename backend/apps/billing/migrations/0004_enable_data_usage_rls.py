from django.db import migrations

from apps.tenancy.rls import EnableRLS


class Migration(migrations.Migration):
    dependencies = [
        ("billing", "0003_datausagedaily"),
    ]

    operations = [
        EnableRLS("billing_data_usage_daily"),
    ]
