"""
The Django admin configuration for users.

WHY THIS FILE MATTERS IN THIS PROJECT
    We decided that ROLES ARE ASSIGNED BY THE ADMIN. When a new wallet authenticates for the
    first time it is created with the role UNASSIGNED and can do nothing. A staff member
    opens http://127.0.0.1:8000/admin/, finds the wallet, and sets it to Holder, Issuer or
    Verifier. This screen is that control panel.

    Django gives us the whole admin interface for free — we only describe which columns to
    show and which fields are editable.

ADDED FEATURE — ROLE REQUESTS
    The user now CHOOSES the role they are asking for, and the administrator decides whether
    to grant it. That splits a decision that used to be one step into two:

        the user says   "I am a holder"          (requested_role)
        the admin says  "yes, you are"           (role, via the action below)

    Nothing about the security model changes — the admin still grants the role. What changes
    is that the admin no longer has to guess which role a new wallet wants, and the user can
    see that their request is being looked at rather than waiting in silence.
"""

from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin
from django.utils.translation import ngettext

from .models import AuthNonce, User


@admin.register(User)
class UserAdmin(BaseUserAdmin):
    # The columns in the user list. Putting `role` here means you can see everyone's role at
    # a glance without opening each record.
    #
    # `requested_role` and `role_request_status` are here so the review queue is visible
    # straight from the list page: sort by status and every PENDING wallet is together,
    # which is what the administrator actually needs when sitting down to approve them.
    list_display = (
        "wallet_address", "display_name", "role",
        "requested_role", "role_request_status",
        "organization_type", "profile_completed", "is_staff", "created_at",
    )

    # A dropdown filter in the sidebar, so you can show only Issuers, for example — or now
    # only the requests that are waiting.
    list_filter = (
        "role",
        "role_request_status",
        "organization_type",
        "profile_completed",
        "is_staff",
        "is_active",
    )

    search_fields = ("wallet_address", "display_name", "organization_name")
    ordering = ("-created_at",)

    # `role` is editable straight from the list page — no need to open the record.
    # This is the fastest path when preparing the demo.
    list_editable = ("role",)

    # The actions that appear in the "Action" dropdown above the list. They are the fast
    # path through a review queue: tick the pending rows, pick one action, press Go.
    #
    # The helper methods on the User model do the writing, so the admin action stays a thin
    # wrapper and the same logic is available to a test or a management command.
    actions = ("approve_requests", "reject_requests")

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
            # `requested_role` is shown but read-only: it is the user's own words, and an
            # administrator editing it would be putting words in their mouth. `role` below
            # it is the field that actually decides what the account may do.
            "fields": ("requested_role", "role_request_status", "role"),
            "description": (
                "Holder = owns an identity. Issuer = may issue credentials "
                "(also needs addIssuer() on the smart contract). "
                "Verifier = may request verification. "
                "Use the 'approve' action to grant a requested role in one step."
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

    # Everything the user is not allowed to write themselves. `display_name` is derived by
    # save(); `requested_role` and `role_request_status` belong to the request, and letting
    # an administrator type over them would make the request history meaningless.
    readonly_fields = ("display_name", "requested_role", "role_request_status")

    # Our User has no password field to display, so remove the inherited password widgets.
    filter_horizontal = ()

    # ---------------------------------------------------------------------------------
    # Actions — the role review queue
    # ---------------------------------------------------------------------------------

    @admin.action(description="✅ الموافقة على طلبات الدور المحددة")
    def approve_requests(self, request, queryset):
        """ينقل requested_role إلى role لكل حساب محدد.

        WHY DOES THIS SKIP ROWS THAT ARE NOT PENDING?
            Because the action runs on whatever the administrator ticked, and it is easy to
            tick one row too many. A row with no request has nothing to approve, so the
            method on the model would raise. Counting only the real approvals means the
            confirmation message tells the truth about what happened.
        """
        approved = 0
        skipped = 0

        for user in queryset:
            if user.role_request_status == User.RoleRequestStatus.PENDING:
                user.approve_role_request()
                approved += 1
            else:
                skipped += 1

        if approved:
            self.message_user(
                request,
                ngettext(
                    "تمت الموافقة على %(count)d طلب.",
                    "تمت الموافقة على %(count)d طلبات.",
                    approved,
                ) % {"count": approved},
            )

        if skipped:
            self.message_user(
                request,
                f"تم تجاهل {skipped} حساب لعدم وجود طلب قيد المراجعة.",
                level="warning",
            )

    @admin.action(description="❌ رفض طلبات الدور المحددة")
    def reject_requests(self, request, queryset):
        """يمسح الطلب بدون تغيير role.

        The role is deliberately left alone. A rejected request is not a demotion — it is a
        refusal to promote. If the account already had a role (which should not happen,
        because the endpoint refuses a request from a user who has one) that role survives.
        """
        rejected = 0
        skipped = 0

        for user in queryset:
            if user.role_request_status == User.RoleRequestStatus.PENDING:
                user.reject_role_request()
                rejected += 1
            else:
                skipped += 1

        if rejected:
            self.message_user(
                request,
                ngettext(
                    "تم رفض %(count)d طلب.",
                    "تم رفض %(count)d طلبات.",
                    rejected,
                ) % {"count": rejected},
            )

        if skipped:
            self.message_user(
                request,
                f"تم تجاهل {skipped} حساب لعدم وجود طلب قيد المراجعة.",
                level="warning",
            )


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