from django.contrib import admin
from apps.tenancy.models import Tenant


@admin.register(Tenant)
class TenantAdmin(admin.ModelAdmin):
    list_display = ("slug", "name", "custom_domain", "currency_code", "is_active", "created_at")
    search_fields = ("slug", "name", "custom_domain")
    list_filter = ("is_active",)
    readonly_fields = ("id", "created_at", "updated_at")
