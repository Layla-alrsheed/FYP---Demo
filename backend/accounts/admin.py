"""
The Django admin configuration for users.

WHY THIS FILE MATTERS IN THIS PROJECT
    We decided that ROLES ARE ASSIGNED BY THE ADMIN. When a new wallet authenticates for the
    first time it is created with the role UNASSIGNED and can do nothing. A staff member
    opens http://127.0.0.1:8000/admin/, finds the wallet, and sets it to Holder, Issuer or
    Verifier. This screen is that control panel.

    Django gives us the whole admin interface for free — we only describe which columns to
    show and which fields are editable.
"""

from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin

from .models import AuthNonce, User


@admin.register(User)
class UserAdmin(BaseUserAdmin):
    # The columns in the user list. Putting `role` here means you can see everyone's role at
    # a glance without opening each record.
    list_display = (
        "wallet_address", "display_name", "role", "organization_type",
        "profile_completed", "is_staff", "created_at",
    )

    # A dropdown filter in the sidebar, so you can show only Issuers, for example.
    list_filter = ("role", "organization_type", "profile_completed", "is_staff", "is_active")

    search_fields = ("wallet_address", "display_name", "organization_name")
    ordering = ("-created_at",)

    # `role` is editable straight from the list page — no need to open the record.
    # This is the fastest path when preparing the demo.
    list_editable = ("role",)

    # The layout of the edit form. We inherit from Django's UserAdmin, which expects a
    # username and password, so we must redefine these to match our wallet-based model.
    fieldsets = (
        # display_name is read-only because it is DERIVED: models.sync_display_name() rebuilds
        # it from the profile fields on every save, so anything typed here would be
        # overwritten. Editing the name means editing the fields below it.
        (None, {"fields": ("wallet_address", "display_name")}),
        ("Profile", {
            "fields": (
                "first_name", "last_name",
                "organization_name", "organization_type",
                "profile_completed",
            ),
            "description": (
                "Holders have a first and last name. Issuers and Verifiers have an "
                "institution name and a type. The user fills these in themselves after a "
                "role is assigned; correct them here only if they got it wrong. Unticking "
                "'profile completed' makes the setup dialog appear for them again."
            ),
        }),
        ("Role", {
            "fields": ("role",),
            "description": (
                "Holder = owns an identity. Issuer = may issue credentials "
                "(also needs addIssuer() on the smart contract). "
                "Verifier = may request verification."
            ),
        }),
        ("Permissions", {"fields": ("is_active", "is_staff", "is_superuser")}),
    )

    # The form shown when adding a user by hand from the admin.
    add_fieldsets = (
        (None, {
            "classes": ("wide",),
            "fields": ("wallet_address", "display_name", "role"),
        }),
    )

    readonly_fields = ("display_name",)

    # Our User has no password field to display, so remove the inherited password widgets.
    filter_horizontal = ()


@admin.register(AuthNonce)
class AuthNonceAdmin(admin.ModelAdmin):
    """Read-only view of login nonces — useful for demonstrating replay protection.

    During the FYP defense you can open this page and show that a nonce is marked `used`
    immediately after login, which is why the same signature cannot be sent twice.
    """

    list_display = ("wallet_address", "nonce", "used", "created_at")
    list_filter = ("used",)
    readonly_fields = ("wallet_address", "nonce", "used", "created_at")

    def has_add_permission(self, request):
        # Nonces are created by the login flow, never by hand.
        return False
