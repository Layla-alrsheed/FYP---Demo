"""Serializers for verification."""

import re

from rest_framework import serializers

from .models import VerificationRecord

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
    is_verified = serializers.BooleanField(read_only=True)

    class Meta:
        model = VerificationRecord
        fields = [
            "id",
            "holder_address",
            "holder_short",
            "credential_type",
            "result",
            "reason",
            "is_verified",
            "created_at",
        ]
        read_only_fields = fields
