"""Serializers for credential issuance."""

import re

from rest_framework import serializers

from .models import Credential

SHA256_PATTERN = re.compile(r"^(0x)?[a-fA-F0-9]{64}$")
TX_HASH_PATTERN = re.compile(r"^(0x)?[a-fA-F0-9]{64}$")
WALLET_PATTERN = re.compile(r"^0x[a-fA-F0-9]{40}$")

# An Ethereum signature is 65 bytes -> "0x" plus 130 hex characters.
SIGNATURE_PATTERN = re.compile(r"^(0x)?[a-fA-F0-9]{130}$")


class HolderSummarySerializer(serializers.Serializer):
    """A registered holder, for the issuer's selection list."""

    wallet_address = serializers.CharField(read_only=True)
    short_address = serializers.CharField(read_only=True)
    display_name = serializers.CharField(read_only=True)


class PrepareCredentialSerializer(serializers.Serializer):
    """Step 1: what the issuer filled in."""

    holder_address = serializers.CharField(max_length=42)
    credential_type = serializers.CharField(max_length=50)
    # JSONField lets each credential type carry different fields without new columns.
    credential_data = serializers.JSONField(required=False, default=dict)

    def validate_holder_address(self, value):
        if not WALLET_PATTERN.match(value):
            raise serializers.ValidationError("That is not a valid wallet address.")
        return value.lower()

    def validate_credential_type(self, value):
        value = value.strip()
        if not value:
            raise serializers.ValidationError("A credential type is required.")
        return value

    def validate_credential_data(self, value):
        # Must be an object, because the credential document nests it under "data".
        if value is None:
            return {}
        if not isinstance(value, dict):
            raise serializers.ValidationError("Credential information must be a set of fields.")
        return value


class ConfirmIssuanceSerializer(serializers.Serializer):
    """Step 3: the browser reporting what MetaMask did.

    EVERY FIELD IS A CLAIM. These validators check only the SHAPE. Whether the claims are
    TRUE is settled in services.py, against the chain and the signature.
    """

    holder_address = serializers.CharField(max_length=42)
    credential_type = serializers.CharField(max_length=50)
    credential_data = serializers.JSONField(required=False, default=dict)
    credential_hash = serializers.CharField(max_length=66)
    ipfs_cid = serializers.CharField(max_length=100)
    signature = serializers.CharField(max_length=200)
    transaction_hash = serializers.CharField(max_length=66)

    def validate_holder_address(self, value):
        if not WALLET_PATTERN.match(value):
            raise serializers.ValidationError("That is not a valid wallet address.")
        return value.lower()

    def validate_credential_hash(self, value):
        if not SHA256_PATTERN.match(value):
            raise serializers.ValidationError("That is not a valid credential hash.")
        return value.removeprefix("0x").lower()

    def validate_transaction_hash(self, value):
        if not TX_HASH_PATTERN.match(value):
            raise serializers.ValidationError("That is not a valid transaction hash.")
        return f"0x{value.removeprefix('0x').lower()}"

    def validate_signature(self, value):
        value = value.strip()
        if not SIGNATURE_PATTERN.match(value):
            raise serializers.ValidationError("That is not a valid signature.")
        return value if value.startswith("0x") else f"0x{value}"

    def validate_ipfs_cid(self, value):
        value = value.strip()
        if not value:
            raise serializers.ValidationError("An IPFS CID is required.")
        return value


class CredentialSerializer(serializers.ModelSerializer):
    """A credential as shown in the UI.

    The wallet addresses are pulled up from the related users so the frontend does not need
    extra requests to render a table.
    """

    holder_address = serializers.CharField(source="holder.wallet_address", read_only=True)
    holder_short = serializers.CharField(source="holder.short_address", read_only=True)
    issuer_address = serializers.CharField(source="issuer.wallet_address", read_only=True)
    issuer_short = serializers.CharField(source="issuer.short_address", read_only=True)
    issuer_name = serializers.CharField(source="issuer.display_name", read_only=True)

    class Meta:
        model = Credential
        fields = [
            "id",
            "credential_type",
            "credential_data",
            "status",
            "issued_at",
            "holder_address",
            "holder_short",
            "issuer_address",
            "issuer_short",
            "issuer_name",
            "credential_hash",
            "ipfs_cid",
            "blockchain_tx_hash",
        ]
        read_only_fields = fields
