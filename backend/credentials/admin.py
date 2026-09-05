from django.contrib import admin

from .models import AccessGrant, Credential


@admin.register(Credential)
class CredentialAdmin(admin.ModelAdmin):
    list_display = ("credential_type", "holder", "issuer", "status", "issued_at")
    list_filter = ("status", "credential_type")
    search_fields = ("holder__wallet_address", "issuer__wallet_address", "credential_hash")
    readonly_fields = ("credential_hash", "ipfs_cid", "signature", "blockchain_tx_hash", "issued_at")


@admin.register(AccessGrant)
class AccessGrantAdmin(admin.ModelAdmin):
    list_display = ("holder", "verifier", "display_status", "expires_at", "created_at")
    list_filter = ("revoked",)
    search_fields = ("holder__wallet_address", "verifier__wallet_address")
    readonly_fields = ("blockchain_tx_hash", "revoked_tx_hash", "created_at")

    @admin.display(description="Status")
    def display_status(self, obj):
        # Reuses the same property the UI uses, so the admin and the app never disagree.
        return obj.display_status
