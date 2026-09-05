from django.contrib import admin

from .models import AuditLog


@admin.register(AuditLog)
class AuditLogAdmin(admin.ModelAdmin):
    list_display = ("created_at", "actor", "action", "target", "detail")
    list_filter = ("action",)
    search_fields = ("actor__wallet_address", "detail", "transaction_hash")

    # An audit log that can be edited is not an audit log. Everything is read-only, and
    # adding entries by hand is disabled.
    readonly_fields = ("actor", "target", "action", "detail", "transaction_hash", "created_at")

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False
