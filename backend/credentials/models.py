"""
Credential (Flow B) and AccessGrant (Flows C and E).

These two models sit together because they are both about the relationship between two
users: an Issuer giving something to a Holder, and a Holder giving permission to a Verifier.
"""

from django.conf import settings
from django.db import models
from django.utils import timezone


class Credential(models.Model):
    """A verifiable credential issued by an Issuer to a Holder.

    Example: a university (Issuer) issues a "Student ID" credential to Ahmed (Holder).

    WHAT MAKES IT "VERIFIABLE"?
        Two cryptographic facts, both checked during Flow D:

        1. INTEGRITY — the credential's SHA-256 hash is anchored on the blockchain. Re-hash
           the credential later; if the value differs, it was modified.
        2. AUTHENTICITY — the issuer signed that hash with their private key. Recovering the
           signer's address from the signature proves WHO issued it, and that nobody edited
           it after signing.

        Integrity alone is not enough: anyone could publish a document and hash it. The
        signature is what proves it came from an authorized issuer.
    """

    class Status(models.TextChoices):
        VALID = "VALID", "Valid"
        REVOKED = "REVOKED", "Revoked"
        PENDING = "PENDING", "Pending"

    # ForeignKey = "many of these belong to one of those". A holder can have many
    # credentials, and an issuer can issue many, so both are ForeignKeys rather than
    # OneToOne. related_name is the reverse accessor: user.credentials.all() gives the
    # credentials someone holds, user.issued_credentials.all() gives what they issued.
    holder = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="credentials",
    )
    issuer = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="issued_credentials",
    )

    credential_type = models.CharField(max_length=50)      # "Student ID", "Enrollment"...

    # The credential's own content, as JSON (e.g. {"student_number": "44012345"}).
    # JSONField lets each credential type carry different fields without new database
    # columns, which keeps the prototype simple.
    credential_data = models.JSONField(default=dict, blank=True)

    credential_hash = models.CharField(max_length=64)      # SHA-256, hex, always 64 chars
    ipfs_cid = models.CharField(max_length=100)

    # The issuer's signature over credential_hash, produced in MetaMask.
    # An Ethereum signature is 65 bytes → "0x" plus 130 hex characters = 132.
    signature = models.CharField(max_length=132, blank=True)

    status = models.CharField(max_length=16, choices=Status.choices, default=Status.VALID)
    blockchain_tx_hash = models.CharField(max_length=66, blank=True)
    issued_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-issued_at"]
        constraints = [
            # DEFENCE IN DEPTH against a duplicate submission.
            #
            # services.confirm_issuance already refuses a transaction hash it has seen, but
            # two simultaneous requests could both pass that check before either had
            # written. Only the database can make the rule absolute.
            #
            # The condition matters: blockchain_tx_hash is blank on a credential that has not
            # been anchored yet, and a plain unique index would then allow only ONE such row
            # in the whole table. Excluding blanks keeps the constraint to the case it is
            # meant for.
            models.UniqueConstraint(
                fields=["blockchain_tx_hash"],
                condition=~models.Q(blockchain_tx_hash=""),
                name="unique_credential_per_transaction",
            ),
        ]

    def __str__(self):
        return f"{self.credential_type} for {self.holder.wallet_address}"


class AccessGrant(models.Model):
    """Permission for one Verifier to verify one Holder, until a given moment.

    This is the heart of "the user controls their own data". A Verifier cannot verify
    anybody they like — the Holder must first send a blockchain transaction granting them
    access, and the Holder can send another one taking it away.

    IMPORTANT: this table is a MIRROR for the UI. The verification code never trusts it.
    It calls hasAccess() on the smart contract, because the contract is the record an
    attacker cannot edit.
    """

    holder = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="granted_access",
    )
    verifier = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="received_access",
    )

    # The moment the permission stops being valid. Access is time-limited by design: even if
    # the Holder forgets to revoke it, it expires on its own.
    expires_at = models.DateTimeField()

    # Set to True when the Holder revokes early (Flow E).
    revoked = models.BooleanField(default=False)

    blockchain_tx_hash = models.CharField(max_length=66, blank=True)
    revoked_tx_hash = models.CharField(max_length=66, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.holder.wallet_address} → {self.verifier.wallet_address}"

    @property
    def is_active(self):
        """True only if the grant has been neither revoked nor expired.

        Both conditions must hold. Checking only `revoked` would let an old, expired grant
        keep working; checking only the date would ignore an early revocation.
        """
        return not self.revoked and self.expires_at > timezone.now()

    @property
    def display_status(self):
        """The word shown in the Access table: Revoked, Expired, or Active."""
        if self.revoked:
            return "Revoked"
        if self.expires_at <= timezone.now():
            return "Expired"
        return "Active"
