"""Serializers for credential issuance."""

import re

from rest_framework import serializers

from .models import AccessGrant, Credential

SHA256_PATTERN = re.compile(r"^(0x)?[a-fA-F0-9]{64}$")
TX_HASH_PATTERN = re.compile(r"^(0x)?[a-fA-F0-9]{64}$")
WALLET_PATTERN = re.compile(r"^0x[a-fA-F0-9]{40}$")

# An Ethereum signature is 65 bytes -> "0x" plus 130 hex characters.
SIGNATURE_PATTERN = re.compile(r"^(0x)?[a-fA-F0-9]{130}$")

# The credential types the system accepts. A fixed list keeps the demo predictable and
# stops the frontend from inventing categories the verification flow cannot render.
CREDENTIAL_TYPES = ["Enrollment Certificate", "Degree Certificate"]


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
        if value not in CREDENTIAL_TYPES:
            raise serializers.ValidationError(
                f"Invalid credential type. Choose one of: {', '.join(CREDENTIAL_TYPES)}"
            )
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

    `status` comes from the blockchain where it can be read, because the thesis requires the
    dashboard to show each credential's CURRENT status and only the chain knows whether the
    issuer has revoked it since.
    """

    holder_address = serializers.CharField(source="holder.wallet_address", read_only=True)
    holder_short = serializers.CharField(source="holder.short_address", read_only=True)
    # The holder's name, so the issuer's own credential list reads "Sara Ahmed" rather than
    # a wall of addresses. Blank until that holder has completed their profile, which is why
    # every template that uses it falls back to the short address.
    holder_name = serializers.CharField(source="holder.display_name", read_only=True)
    issuer_address = serializers.CharField(source="issuer.wallet_address", read_only=True)

    # The status shown is the CHAIN's, not the stored column's. An issuer revokes by sending
    # a transaction straight to the contract, so our row is never told about it — see
    # services.get_revocation_status for why reading the chain is the honest approach.
    status = serializers.SerializerMethodField()
    issuer_short = serializers.CharField(source="issuer.short_address", read_only=True)
    issuer_name = serializers.CharField(source="issuer.display_name", read_only=True)
    issuer_type = serializers.CharField(source="issuer.organization_type_label", read_only=True)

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
            "holder_name",
            "issuer_address",
            "issuer_short",
            "issuer_name",
            "issuer_type",
            "credential_hash",
            "ipfs_cid",
            "blockchain_tx_hash",
        ]
        read_only_fields = fields

    def get_status(self, obj):
        """VALID or REVOKED, from the chain when it is reachable.

        `revocation_status` is supplied by the view. If the chain could not be read, the id
        is absent and we fall back to the stored value rather than showing nothing — the
        page still renders, and verification would catch a stale value anyway.
        """
        on_chain = self.context.get("revocation_status", {})

        if obj.id in on_chain:
            return Credential.Status.REVOKED if on_chain[obj.id] else Credential.Status.VALID

        return obj.status


# ---------------------------------------------------------------------------------------
# Access control (Phase 9)
# ---------------------------------------------------------------------------------------

class VerifierSummarySerializer(serializers.Serializer):
    """A verifier, for the holder's "grant access to" list."""

    wallet_address = serializers.CharField(read_only=True)
    short_address = serializers.CharField(read_only=True)
    display_name = serializers.CharField(read_only=True)
    organization_type_label = serializers.CharField(read_only=True)


class ConfirmGrantSerializer(serializers.Serializer):
    """The browser reporting a completed grant transaction.

    Note what is NOT here: the duration. The holder chooses one in the UI and MetaMask sends
    it to the contract, but Django reads the resulting expiry from the contract's own
    AccessGranted event. Accepting a duration from the browser would let a modified frontend
    tell us "1 day" while the chain recorded ten years.
    """

    verifier_address = serializers.CharField(max_length=42)
    transaction_hash = serializers.CharField(max_length=66)

    def validate_verifier_address(self, value):
        if not WALLET_PATTERN.match(value):
            raise serializers.ValidationError("That is not a valid wallet address.")
        return value.lower()

    def validate_transaction_hash(self, value):
        if not TX_HASH_PATTERN.match(value):
            raise serializers.ValidationError("That is not a valid transaction hash.")
        return f"0x{value.removeprefix('0x').lower()}"


class AccessGrantSerializer(serializers.ModelSerializer):
    """An access grant as shown on the holder's Access page."""

    verifier_address = serializers.CharField(source="verifier.wallet_address", read_only=True)
    verifier_short = serializers.CharField(source="verifier.short_address", read_only=True)
    verifier_name = serializers.CharField(source="verifier.display_name", read_only=True)
    verifier_type = serializers.CharField(
        source="verifier.organization_type_label", read_only=True
    )

    # Computed by the model, so the UI and the admin can never disagree about what
    # "Active", "Expired" or "Revoked" means.
    status = serializers.CharField(source="display_status", read_only=True)
    is_active = serializers.BooleanField(read_only=True)

    class Meta:
        model = AccessGrant
        fields = [
            "id",
            "verifier_address",
            "verifier_short",
            "verifier_name",
            "verifier_type",
            "status",
            "is_active",
            "expires_at",
            "revoked",
            "blockchain_tx_hash",
            "created_at",
        ]
        read_only_fields = fields