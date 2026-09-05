"""
Identity registration — Flow A.

WHY IS REGISTRATION SPLIT INTO TWO REQUESTS?
    Because the signing happens in the user's browser, not on our server.

        1. PREPARE   the file goes to Django, which hashes it and stores it on IPFS
                     -> returns {document_hash, ipfs_cid}
        2. (browser) MetaMask sends registerIdentity(hash, cid); the user approves
        3. CONFIRM   the browser reports the transaction hash; Django checks the chain and
                     saves the record

    Django cannot do step 2 because it has no private key — and it must not have one, or the
    system would no longer be self-sovereign. So the flow has to pause while the user
    approves in MetaMask, and a single HTTP request cannot wait for that.

THE SECURITY IDEA THAT MAKES STEP 3 SAFE
    Everything arriving in step 3 comes from the browser, which is under the user's control
    and can be manipulated. So Django believes none of it. Instead it READS THE CHAIN:

        - did that transaction really get mined, and succeed?
        - was it sent by the wallet claiming it?
        - does the identity now stored on-chain actually contain this hash and CID?

    The last check is the strongest. Even if someone forged all three values, the on-chain
    record would not match, and registration would be refused. The rule to remember: never
    trust the client for a fact the chain can confirm.
"""

import logging

from django.db import transaction

from blockchain import services as blockchain
from blockchain.exceptions import BlockchainError
from ipfs import services as ipfs
from verification.models import AuditLog

from .models import Identity

logger = logging.getLogger(__name__)


class RegistrationError(Exception):
    """Registration was refused. `message` is safe to show the user."""

    def __init__(self, message, detail=None):
        self.message = message
        self.detail = detail
        super().__init__(message)


def prepare_registration(user, document, document_type=""):
    """Step 1: hash the document and store it on IPFS.

    Returns {"document_hash": ..., "ipfs_cid": ..., "document_type": ...}

    NOTHING IS SAVED TO THE DATABASE HERE, and nothing goes on-chain yet. The user has not
    approved anything, so there is no identity to record — only a hash and a CID for them to
    anchor if they choose to continue.

    ORDER MATTERS: the hash is computed from the file we were given, BEFORE it goes to IPFS.
    That is what makes the hash a check on the storage rather than a claim by it.
    """
    if Identity.objects.filter(owner=user).exists():
        raise RegistrationError(
            "You have already registered an identity.",
            detail=f"{user.wallet_address} already has an Identity row",
        )

    # A second guard: the chain is the real authority on whether an identity exists, and our
    # database could be out of step with it (a fresh database against an existing chain, for
    # instance). The contract would reject the transaction anyway — this just fails early
    # with a clear message instead of after an IPFS upload and a MetaMask popup.
    try:
        if blockchain.is_registered(user.wallet_address):
            raise RegistrationError(
                "This wallet already has an identity registered on the blockchain."
            )
    except BlockchainError as error:
        raise RegistrationError(error.message, detail=error.detail) from error

    document_hash = ipfs.calculate_sha256(document)

    # calculate_sha256 rewinds the file, so the upload below reads the whole document.
    # Without that rewind this would silently store an empty file.
    upload = ipfs.upload_file(document, name=getattr(document, "name", "identity-document"))

    logger.info(
        "Prepared registration for %s: hash=%s cid=%s",
        user.wallet_address, document_hash[:12], upload["ipfs_cid"],
    )

    return {
        "document_hash": document_hash,
        "ipfs_cid": upload["ipfs_cid"],
        "document_type": document_type,
    }


def confirm_registration(user, document_hash, ipfs_cid, transaction_hash, document_type=""):
    """Step 3: verify the transaction on-chain, then save the record.

    Returns the created Identity. Raises RegistrationError if anything does not check out.
    """
    if Identity.objects.filter(owner=user).exists():
        raise RegistrationError("You have already registered an identity.")

    # ---- 1. Did the transaction really succeed? -----------------------------------------
    # A transaction that reverted is still mined and still costs gas — it simply changed
    # nothing. Saving a record for one would leave the database claiming an identity that
    # does not exist on-chain.
    try:
        receipt = blockchain.require_successful_transaction(transaction_hash)
    except BlockchainError as error:
        logger.warning("Registration rejected for %s: %s", user.wallet_address, error.detail)
        raise RegistrationError(
            "The blockchain transaction could not be confirmed. Please try again.",
            detail=error.detail,
        ) from error

    # ---- 2. Was it sent by this user's wallet? -------------------------------------------
    # Without this, someone could take another person's transaction hash from the public
    # chain and submit it as their own registration.
    if receipt["from_address"] != user.wallet_address.lower():
        logger.warning(
            "Registration rejected: %s submitted a transaction sent by %s",
            user.wallet_address, receipt["from_address"],
        )
        raise RegistrationError(
            "That transaction was not sent from your wallet.",
            detail=f"tx from {receipt['from_address']}, user is {user.wallet_address}",
        )

    # ---- 3. Does the chain actually hold this hash and CID? -------------------------------
    # THE STRONGEST CHECK. We stop asking about the transaction and simply read the resulting
    # state. Even if every value above were forged, the on-chain identity would not match.
    try:
        on_chain = blockchain.get_identity(user.wallet_address)
    except BlockchainError as error:
        raise RegistrationError(error.message, detail=error.detail) from error

    if on_chain is None:
        raise RegistrationError(
            "No identity was found on the blockchain for your wallet.",
            detail=f"{user.wallet_address} is not registered on-chain after {transaction_hash}",
        )

    if not ipfs.hashes_match(on_chain["document_hash"], document_hash):
        # The document hash sent to us is not the one anchored on-chain. Recording it would
        # make every future verification fail, and look like tampering.
        logger.warning(
            "Registration rejected for %s: hash mismatch (chain=%s, submitted=%s)",
            user.wallet_address, on_chain["document_hash"][:12], document_hash[:12],
        )
        raise RegistrationError(
            "The document does not match the record on the blockchain.",
            detail="submitted hash differs from the anchored hash",
        )

    if on_chain["ipfs_cid"] != ipfs_cid:
        raise RegistrationError(
            "The storage reference does not match the record on the blockchain.",
            detail=f"chain has {on_chain['ipfs_cid']}, submitted {ipfs_cid}",
        )

    # ---- 4. Everything checks out — save it ----------------------------------------------
    # `atomic` makes the Identity row and the audit entry a single all-or-nothing write. If
    # the log failed, we would not want a registration recorded with no trace of it.
    with transaction.atomic():
        identity = Identity.objects.create(
            owner=user,
            document_hash=document_hash,
            ipfs_cid=ipfs_cid,
            document_type=document_type,
            blockchain_tx_hash=transaction_hash,
        )

        AuditLog.record(
            actor=user,
            action=AuditLog.Action.IDENTITY_REGISTERED,
            detail=f"Identity registered ({document_type or 'document'})",
            transaction_hash=transaction_hash,
        )

    logger.info(
        "Identity registered for %s in block %s", user.wallet_address, receipt["block_number"]
    )

    return identity


def get_identity_for(user):
    """The user's identity record, or None.

    Reads the database rather than the chain, because this only feeds the display. Any
    security decision goes through blockchain.services instead.
    """
    return Identity.objects.filter(owner=user).select_related("owner").first()
