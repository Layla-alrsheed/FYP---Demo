from django.contrib import admin

from .models import AuditLog, VerificationRecord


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


@admin.register(VerificationRecord)
class VerificationRecordAdmin(admin.ModelAdmin):
    """Read-only view of verification attempts.

    Useful during the FYP defense: you can show that failures are recorded alongside
    successes, which is what makes the history evidence rather than advertising.
    """

    list_display = ("created_at", "verifier", "holder", "credential_type", "result")
    list_filter = ("result",)
    search_fields = ("verifier__wallet_address", "holder__wallet_address")
    readonly_fields = (
        "verifier", "holder", "credential", "credential_type", "result", "reason", "created_at",
    )

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False
