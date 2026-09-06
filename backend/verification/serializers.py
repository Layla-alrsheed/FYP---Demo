"""Serializers for verification."""

import re

from rest_framework import serializers

from .models import AuditLog, VerificationRecord

WALLET_PATTERN = re.compile(r"^0x[a-fA-F0-9]{40}$")


class VerifyRequestSerializer(serializers.Serializer):
    """What the verifier submits.

    `credential_id` is optional — with no credential chosen we verify the holder's most
    recent one, which keeps the common case to a single field. The UI brief is explicit that
    the verifier should not have to navigate through unnecessary steps.
    """

    holder_address = serializers.CharField(max_length=42)
    credential_id = serializers.IntegerField(required=False, allow_null=True)

    def validate_holder_address(self, value):
        if not WALLET_PATTERN.match(value):
            raise serializers.ValidationError("Enter a valid wallet address.")
        return value.lower()


class HolderOptionSerializer(serializers.Serializer):
    """A holder this verifier currently has access to."""

    wallet_address = serializers.CharField(read_only=True)
    short_address = serializers.CharField(read_only=True)
    display_name = serializers.CharField(read_only=True)


class VerificationRecordSerializer(serializers.ModelSerializer):
    """One row of the verification history."""

    holder_address = serializers.CharField(source="holder.wallet_address", read_only=True)
    holder_short = serializers.CharField(source="holder.short_address", read_only=True)
    # The holder's name in the verifier's own history. Blank until the holder completes
    # their profile, so the template falls back to the short address.
    holder_name = serializers.CharField(source="holder.display_name", read_only=True)
    is_verified = serializers.BooleanField(read_only=True)

    class Meta:
        model = VerificationRecord
        fields = [
            "id",
            "holder_address",
            "holder_short",
            "holder_name",
            "credential_type",
            "result",
            "reason",
            "is_verified",
            "created_at",
        ]
        read_only_fields = fields


class ActivitySerializer(serializers.ModelSerializer):
    """One row of the activity log, described from the VIEWER's point of view.

    WHY DOES THE SAME EVENT NEED TWO DESCRIPTIONS?
        Because an audit entry has two sides. When a verifier checks a holder, that single
        event means "you verified this holder" to one of them and "this company verified your
        identity" to the other. Showing the actor's wording to the target would read as
        nonsense — a holder being told "Verification result: VERIFIED" with no indication
        that somebody looked at *them*.

        So the description is computed per request, from `context["user"]`. Doing it on the
        server keeps this logic in one place rather than duplicating a growing if/else in
        React.

    THE POINT OF THIS WHOLE PHASE
        Chapter 1 of the thesis criticises centralized systems because users "have no
        reliable mechanism to audit who has accessed their data". The `target` side of this
        feed is the answer: a holder sees every verification attempt made against them, by
        whom, and when.
    """

    action = serializers.CharField(read_only=True)
    description = serializers.SerializerMethodField()
    actor_address = serializers.SerializerMethodField()
    is_own_action = serializers.SerializerMethodField()

    class Meta:
        model = AuditLog
        fields = [
            "id",
            "action",
            "description",
            "actor_address",
            "is_own_action",
            "transaction_hash",
            "created_at",
        ]
        read_only_fields = fields

    def _viewer(self):
        return self.context.get("user")

    def get_is_own_action(self, obj):
        """True when the viewer performed this action, rather than being its subject.

        The UI uses this to distinguish "something you did" from "something that happened to
        you" — which is the distinction that matters on an audit page.
        """
        viewer = self._viewer()
        return bool(viewer and obj.actor_id == viewer.id)

    def get_actor_address(self, obj):
        return obj.actor.wallet_address if obj.actor else None

    def get_description(self, obj):
        """A sentence written for whoever is reading it."""
        viewer = self._viewer()
        own = bool(viewer and obj.actor_id == viewer.id)

        # A deleted account leaves the log intact but anonymous (SET_NULL), so fall back to
        # a neutral phrase rather than crashing or printing "None".
        actor = obj.actor.display_name or obj.actor.short_address if obj.actor else "A removed account"
        target = obj.target.display_name or obj.target.short_address if obj.target else ""

        if obj.action == AuditLog.Action.IDENTITY_REGISTERED:
            return "You registered your identity" if own else f"{actor} registered an identity"

        if obj.action == AuditLog.Action.CREDENTIAL_ISSUED:
            credential = obj.detail.split(" issued to ")[0] if " issued to " in obj.detail else "a credential"
            return (
                f"You issued {credential} to {target}" if own
                else f"{actor} issued you {credential}"
            )

        if obj.action == AuditLog.Action.ACCESS_GRANTED:
            return (
                f"You granted access to {target}" if own
                else f"{actor} granted you access"
            )

        if obj.action == AuditLog.Action.ACCESS_REVOKED:
            return (
                f"You revoked access from {target}" if own
                else f"{actor} revoked your access"
            )

        if obj.action == AuditLog.Action.VERIFICATION_ATTEMPTED:
            result = obj.detail.replace("Verification result: ", "")
            return (
                f"You verified {target} — {result}" if own
                # THE LINE THAT ANSWERS THE THESIS'S COMPLAINT: the holder is told who
                # looked at their identity, and what the answer was.
                else f"{actor} verified your identity — {result}"
            )

        return obj.detail or obj.action
