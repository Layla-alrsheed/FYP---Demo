"""
Serializers for identity registration.

Reminder of what a serializer does: it translates between JSON and Python, validates
incoming data before we trust it, and — going out — decides which fields are exposed at all.
"""

import re

from rest_framework import serializers

from .models import Identity

# A SHA-256 written in hexadecimal is always exactly 64 characters.
SHA256_PATTERN = re.compile(r"^(0x)?[a-fA-F0-9]{64}$")

# An Ethereum transaction hash is 32 bytes = 64 hex characters, conventionally with "0x".
TX_HASH_PATTERN = re.compile(r"^(0x)?[a-fA-F0-9]{64}$")

# The document types offered in the UI. A fixed list keeps the demo predictable and stops
# typos creating near-duplicate categories.
DOCUMENT_TYPES = ["National ID", "Passport", "Driving Licence", "Student ID"]


class PrepareRegistrationSerializer(serializers.Serializer):
    """Validates the upload in step 1 of registration.

    `document` is the file itself. DRF hands us Django's uploaded-file object, which the
    IPFS service knows how to hash in chunks.
    """

    document = serializers.FileField()
    document_type = serializers.CharField(max_length=50, required=False, allow_blank=True)

    def validate_document(self, uploaded_file):
        """Reject an obviously wrong file before spending time hashing or uploading it.

        The size limit is also enforced inside the IPFS service. Checking here as well is
        not redundant: this gives the user a clean 400 with a readable message, rather than
        the service raising after the request has already been read into memory.
        """
        if uploaded_file.size == 0:
            raise serializers.ValidationError("The file appears to be empty.")

        if uploaded_file.size > 10 * 1024 * 1024:
            raise serializers.ValidationError("The document must be smaller than 10 MB.")

        return uploaded_file

    def validate_document_type(self, value):
        # An unknown type is not a security problem — it is display text — so we accept it
        # rather than blocking a registration over a label.
        return value.strip()


class ConfirmRegistrationSerializer(serializers.Serializer):
    """Validates step 3: the browser reporting what MetaMask did.

    EVERY FIELD HERE COMES FROM THE BROWSER, so every field is treated as a claim rather
    than a fact. These validators only check the SHAPE of the data. Whether the claim is
    TRUE is settled by reading the blockchain, in services.py.
    """

    document_hash = serializers.CharField(max_length=66)
    ipfs_cid = serializers.CharField(max_length=100)
    transaction_hash = serializers.CharField(max_length=66)
    document_type = serializers.CharField(max_length=50, required=False, allow_blank=True)

    def validate_document_hash(self, value):
        if not SHA256_PATTERN.match(value):
            raise serializers.ValidationError("That is not a valid SHA-256 hash.")
        # Store without the prefix, consistently, so database comparisons always line up.
        return value.removeprefix("0x").lower()

    def validate_transaction_hash(self, value):
        if not TX_HASH_PATTERN.match(value):
            raise serializers.ValidationError("That is not a valid transaction hash.")
        # Transaction hashes are conventionally written with the prefix.
        value = value.removeprefix("0x").lower()
        return f"0x{value}"

    def validate_ipfs_cid(self, value):
        value = value.strip()
        if not value:
            raise serializers.ValidationError("An IPFS CID is required.")
        return value


class IdentitySerializer(serializers.ModelSerializer):
    """The identity record sent to the frontend for the Identity page."""

    # Pull the owner's wallet address up from the related user, so the frontend does not
    # need a second request to display it.
    wallet_address = serializers.CharField(source="owner.wallet_address", read_only=True)

    class Meta:
        model = Identity
        fields = [
            "id",
            "wallet_address",
            "document_type",
            "document_hash",
            "ipfs_cid",
            "blockchain_tx_hash",
            "created_at",
        ]
        read_only_fields = fields
