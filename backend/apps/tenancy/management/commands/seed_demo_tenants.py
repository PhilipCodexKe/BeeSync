"""
Idempotent seeder creating two demo ISP tenants (`nexova` and `alpha`) with
SuperAdmin and Sales accounts to verify multi-tenant RLS & RBAC immediately.
"""
from __future__ import annotations

from django.core.management.base import BaseCommand

from apps.iam.models import Role, User
from apps.tenancy.models import Tenant
from apps.tenancy.rls import tenant_context


DEMO_TENANTS = [
    {
        "slug": "nexova",
        "name": "Nexova Networks",
        "currency_code": "Ksh.",
        "branding_json": {"primary_color": "#007bff", "tagline": "Fast Fiber & Hotspot"},
    },
    {
        "slug": "alpha",
        "name": "Alpha Fiber ISP",
        "currency_code": "Ksh.",
        "branding_json": {"primary_color": "#0ea5e9", "tagline": "Reliable Home Internet"},
    },
]


class Command(BaseCommand):
    help = "Seed two demo ISP tenants (nexova, alpha) with SuperAdmin and Sales users."

    def handle(self, *args, **options) -> None:
        for spec in DEMO_TENANTS:
            tenant, created = Tenant.objects.get_or_create(
                slug=spec["slug"],
                defaults={
                    "name": spec["name"],
                    "currency_code": spec["currency_code"],
                    "branding_json": spec["branding_json"],
                },
            )
            status = "Created" if created else "Exists"
            self.stdout.write(f"[{status}] Tenant: {tenant.slug} ({tenant.id})")

            with tenant_context(tenant.id):
                admin_user, u_created = User.objects.get_or_create(
                    username="admin",
                    defaults={
                        "tenant_id": tenant.id,
                        "full_name": f"{tenant.name} SuperAdmin",
                        "email": f"admin@{tenant.slug}.beesync.local",
                        "phone": "254700000001",
                        "role": Role.SUPER_ADMIN,
                        "is_staff": True,
                        "is_superuser": True,
                    },
                )
                if u_created:
                    admin_user.set_password("BeeSync@2026!")
                    admin_user.save()
                    self.stdout.write(
                        self.style.SUCCESS(
                            f"  -> Created SuperAdmin '{admin_user.username}' (pass: BeeSync@2026!)"
                        )
                    )

                sales_user, s_created = User.objects.get_or_create(
                    username="sales",
                    defaults={
                        "tenant_id": tenant.id,
                        "full_name": f"{tenant.name} Sales Desk",
                        "email": f"sales@{tenant.slug}.beesync.local",
                        "phone": "254700000002",
                        "role": Role.SALES,
                        "section_permissions": [
                            "dashboard",
                            "customers",
                            "activation",
                            "vouchers",
                            "transactions",
                            "leads",
                        ],
                        "default_landing_route": "/transactions/daily",
                    },
                )
                if s_created:
                    sales_user.set_password("BeeSync@2026!")
                    sales_user.save()
                    self.stdout.write(
                        self.style.SUCCESS(
                            f"  -> Created Sales user '{sales_user.username}' (pass: BeeSync@2026!)"
                        )
                    )
