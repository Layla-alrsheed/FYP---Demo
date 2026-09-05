"""
Serializers for the accounts app.

WHAT IS A SERIALIZER?
    Django models are Python objects. The API speaks JSON. A serializer is the translator
    between the two:

        User object  ──serializer──►  {"wallet_address": "0x...", "role": "HOLDER"}

    It does two jobs. Going OUT, it decides which fields are exposed — anything not listed
    here simply never reaches the browser. Going IN, it validates the data before we trust
    it.

    That first job matters for security. A model may hold fields the frontend has no
    business seeing; by listing fields explicitly we cannot leak one by accident.
"""

import re

from rest_framework import serializers

from .models import User

# An Ethereum address is "0x" followed by exactly 40 hexadecimal characters.
# Compiling the pattern once at import time is faster than rebuilding it on every request.
WALLET_ADDRESS_PATTERN = re.compile(r"^0x[a-fA-F0-9]{40}$")


def validate_wallet_address(value):
    """Check that a string really looks like an Ethereum address.

    WHY VALIDATE AT ALL? The address arrives from the browser, and anything from the browser
    can be edited by whoever is using it. Checking the shape here means malformed input is
    rejected with a clear 400 error instead of causing a confusing failure deeper in the
    code, inside web3 or the database.

    Note this only proves the string is well-FORMED. It does not prove the sender OWNS that
    address — only the signature check can do that.
    """
    if not value or not WALLET_ADDRESS_PATTERN.match(value):
        raise serializers.ValidationError(
            "Enter a valid Ethereum wallet address (0x followed by 40 hex characters)."
        )
    # Stored lowercase everywhere, so the same wallet is always the same account.
    return value.lower()


class UserSerializer(serializers.ModelSerializer):
    """The user object the frontend receives after logging in.

    `short_address` is a read-only field computed by the model's property. Sending it from
    the server means the shortening rule ("0x71a3...9a92") lives in ONE place rather than
    being re-implemented in JavaScript.
    """

    short_address = serializers.CharField(read_only=True)

    class Meta:
        model = User
        # Only these five fields ever leave the server. Note what is absent: `password`,
        # `is_superuser`, and the permission tables. They are not needed by the UI, so they
        # are not exposed.
        fields = ["id", "wallet_address", "short_address", "role", "display_name"]
        read_only_fields = fields


class NonceRequestSerializer(serializers.Serializer):
    """Validates the query string of GET /api/auth/nonce/?wallet_address=0x..."""

    wallet_address = serializers.CharField(validators=[validate_wallet_address])

    def validate_wallet_address(self, value):
        # DRF calls a validate_<field> method automatically. We reuse the same function so
        # the address is normalised to lowercase here too.
        return validate_wallet_address(value)


class LoginSerializer(serializers.Serializer):
    """Validates the body of POST /api/auth/login/."""

    wallet_address = serializers.CharField()
    # An Ethereum signature is 65 bytes: "0x" plus 130 hex characters = 132 in total.
    signature = serializers.CharField(max_length=200)

    def validate_wallet_address(self, value):
        return validate_wallet_address(value)

    def validate_signature(self, value):
        """Normalise the signature to a 0x-prefixed string.

        Different libraries hand back signatures with or without the "0x" prefix. Rather
        than making every caller get it right, we accept both and normalise here.
        """
        value = value.strip()
        if not value.startswith("0x"):
            value = "0x" + value
        return value
