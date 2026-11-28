"""
Add TopologyNode table for the Family-Tree Router Topology Canvas + enforce PostgreSQL RLS.
"""
import uuid
import django.db.models.deletion
from django.db import migrations, models
from apps.tenancy.rls import EnableRLS


class Migration(migrations.Migration):
    dependencies = [
        ("network", "0002_enable_postgres_rls"),
    ]

    operations = [
        migrations.CreateModel(
            name="TopologyNode",
            fields=[
                (
                    "id",
                    models.UUIDField(
                        default=uuid.uuid4, editable=False, primary_key=True, serialize=False
                    ),
                ),
                ("tenant_id", models.UUIDField(db_index=True, editable=False)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("name", models.CharField(max_length=120)),
                (
                    "node_type",
                    models.CharField(
                        choices=[
                            ("isp", "ISP Uplink"),
                            ("mikrotik", "MikroTik Router"),
                            ("router", "Sub-Router"),
                            ("switch", "Switch"),
                            ("ap", "Access Point"),
                            ("olt", "OLT / Fiber"),
                        ],
                        default="router",
                        max_length=16,
                    ),
                ),
                ("ip_address", models.CharField(blank=True, default="", max_length=120)),
                ("link_label", models.CharField(blank=True, default="", max_length=64)),
                ("status", models.CharField(default="online", max_length=16)),
                ("sort_order", models.IntegerField(default=0)),
                ("notes", models.CharField(blank=True, default="", max_length=255)),
                (
                    "parent",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.SET_NULL,
                        related_name="children",
                        to="network.topologynode",
                    ),
                ),
                (
                    "router",
                    models.OneToOneField(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.SET_NULL,
                        related_name="topology_node",
                        to="network.router",
                    ),
                ),
            ],
            options={
                "db_table": "network_topology_node",
                "ordering": ["sort_order", "name"],
            },
        ),
        migrations.AddIndex(
            model_name="topologynode",
            index=models.Index(
                fields=["tenant_id", "parent"], name="idx_net_topo_tenant_parent"
            ),
        ),
        EnableRLS("network_topology_node"),
    ]
