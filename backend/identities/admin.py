from django.contrib import admin

from .models import Identity


@admin.register(Identity)
class IdentityAdmin(admin.ModelAdmin):
    list_display = ("owner", "document_type", "short_hash", "ipfs_cid", "created_at")
    search_fields = ("owner__wallet_address", "document_hash", "ipfs_cid")
    readonly_fields = ("document_hash", "ipfs_cid", "blockchain_tx_hash", "created_at")

    @admin.display(description="Document hash")
    def short_hash(self, obj):
        """Show a shortened hash so the table stays readable.

        A full SHA-256 is 64 characters and would stretch the column across the screen.
        """
        return f"{obj.document_hash[:8]}...{obj.document_hash[-4:]}" if obj.document_hash else "—"
