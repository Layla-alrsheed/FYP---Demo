"""
The Identity model — the result of Flow A (identity registration).

WHAT IS AN "IDENTITY" HERE?
    It is NOT the identity document itself. The document lives on IPFS. This row is the
    metadata about it: the fingerprint of the document (its SHA-256 hash), the IPFS address
    where it is stored (the CID), and the blockchain transaction that anchored those two
    values on-chain.

WHY KEEP A COPY IN SQLITE AT ALL, IF IT IS ON THE BLOCKCHAIN?
    Reading from the blockchain is slow and awkward for things like "show me a list". The
    database is a fast, queryable mirror used for DISPLAY. But for any security decision —
    "is this really the right hash?" — the code reads the contract, never this table. The
    blockchain is the source of truth; this is a convenience copy.
"""

from django.conf import settings
from django.db import models


class Identity(models.Model):
    """One registered identity document, owned by one Holder."""

    # OneToOneField means: one user has at most one identity. Trying to register a second one
    # raises a database error, which is the behaviour we want for this prototype.
    #
    # on_delete=CASCADE means: if the user row is deleted, delete their identity row too.
    #
    # settings.AUTH_USER_MODEL is used instead of importing User directly. That is the
    # standard Django practice — it keeps this app from depending on the accounts app's
    # internals and avoids circular imports.
    owner = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="identity",
    )

    # A SHA-256 digest written in hexadecimal is always exactly 64 characters.
    # This is the fingerprint of the document. If ONE byte of the document changes, this
    # value changes completely — that is what makes tampering detectable.
    document_hash = models.CharField(max_length=64)

    # The IPFS Content Identifier: the address the document can be fetched from.
    # Note that a CID is derived from the content, so it is itself a kind of fingerprint —
    # but we store the SHA-256 separately because that is what the contract anchors and what
    # the verification step recomputes.
    ipfs_cid = models.CharField(max_length=100)

    # Which type of document was uploaded ("National ID", "Passport"...). Display only.
    document_type = models.CharField(max_length=50, blank=True)

    # The hash of the Ethereum transaction that wrote document_hash + ipfs_cid on-chain.
    # This is the receipt: it lets anyone look the registration up on the blockchain.
    blockchain_tx_hash = models.CharField(max_length=66, blank=True)

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name_plural = "identities"
        ordering = ["-created_at"]

    def __str__(self):
        return f"Identity of {self.owner.wallet_address}"
