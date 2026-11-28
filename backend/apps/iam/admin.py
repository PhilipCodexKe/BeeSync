from django.contrib import admin
from apps.iam.models import AuditLog, RecycleBinItem, User, UserFavorite, UserSession


@admin.register(User)
class UserAdmin(admin.ModelAdmin):
    list_display = ("username", "full_name", "role", "tenant_id", "is_active", "is_2fa_enabled")
    search_fields = ("username", "full_name", "email")
    list_filter = ("role", "is_active", "is_2fa_enabled")


@admin.register(UserSession)
class UserSessionAdmin(admin.ModelAdmin):
    list_display = ("user", "ip_address", "last_seen_at", "revoked_at")


@admin.register(AuditLog)
class AuditLogAdmin(admin.ModelAdmin):
    list_display = ("created_at", "actor_username", "action", "target_type", "target_id", "ip_address")
    readonly_fields = ("created_at",)


admin.site.register(RecycleBinItem)
admin.site.register(UserFavorite)
