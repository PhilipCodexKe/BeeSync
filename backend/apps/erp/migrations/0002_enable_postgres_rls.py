"""Enable & Force PostgreSQL RLS on all 9 Step 6 ERP/CRM/GIS/AI tables."""
from django.db import migrations
from apps.tenancy.rls import EnableRLS


class Migration(migrations.Migration):
    dependencies = [("erp", "0001_initial")]
    operations = [
        EnableRLS("erp_inventory_item"),
        EnableRLS("erp_stock_movement"),
        EnableRLS("erp_pos_sale"),
        EnableRLS("erp_expense"),
        EnableRLS("erp_cash_drawer"),
        EnableRLS("erp_lead"),
        EnableRLS("erp_support_ticket"),
        EnableRLS("erp_fiber_node"),
        EnableRLS("erp_ai_config"),
    ]
