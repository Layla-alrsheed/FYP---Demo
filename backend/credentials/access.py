"""
Access control — Flow C (granting) and Flow E (revoking, Phase 11).

WHY THIS IS THE MOST IMPORTANT PART OF THE PROJECT
    Everything before this proved what an identity IS. This is where the HOLDER decides who
    may look at it. It is the difference between "a database that stores your data securely"
    and "a system where you own your data" — the entire argument of the thesis.

THE GUARANTEE, AND WHY IT IS STRUCTURAL
    The contract stores permissions as accessExpiry[msg.sender][verifier]. Because the
    holder is always msg.sender, there is no way to express "grant access to someone else's
    identity". Not for an administrator, not for our server, not for anyone who compromised
    the database. It is not forbidden — it is unrepresentable.

WHY ACCESS EXPIRES
    A grant carries an expiry timestamp rather than a true/false flag, so it lapses on its
    own even if the holder forgets to revoke it. This is the "selective, time-bounded
    disclosure" described in Chapter 3 of the thesis: the least access, for the least time.

WHY THE DATABASE IS NEVER THE AUTHORITY HERE
    AccessGrant rows exist so the UI can render a table quickly. Verification (Phase 10)
    NEVER reads them — it calls hasAccess() on the contract. If the two ever disagreed,
    trusting the database would be a security hole, because a database row can be edited and
    a contract's state cannot.
"""

import logging
from datetime import datetime, timezone

from django.db import transaction as db_transaction

from accounts.models import User
from blockchain import services as blockchain
from blockchain.exceptions import BlockchainError
from identities.models import Identity
from verification.models import AuditLog

from .models import AccessGrant

logger = logging.getLogger(__name__)

# The durations offered in the UI. A fixed list keeps the demo predictable and stops someone
# granting a thousand-year permission by typing into a free-text box.
DURATION_CHOICES = {
    1: "1 day",
    7: "7 days",
    30: "30 days",
}


class AccessError(Exception):
    """A grant or revocation was refused. `message` is safe to show the user."""

    def __init__(self, message, detail=None):
        self.message = message
        self.detail = detail
        super().__init__(message)


def get_verifiers():
    """Verifiers a holder can grant access to.

    WHY PICK FROM A LIST RATHER THAN TYPING AN ADDRESS?
        Same reason as the issuer's holder list: a wallet address is 42 characters, and one
        wrong character would grant access to an address nobody controls — or, worse, to a
        real address belonging to someone the holder never intended. The grant is recorded
        on-chain, so a mistake is permanent even once it is revoked.
    """
    return User.objects.filter(role=User.Role.VERIFIER).order_by("wallet_address")


def check_can_grant(holder, verifier_address):
    """The checks that run BEFORE the holder is asked to approve a transaction.

    Doing these first means the holder learns about a problem here, rather than after
    approving a MetaMask prompt that then reverts and still costs them gas.
    """
    verifier = User.objects.filter(wallet_address=verifier_address.lower()).first()
    if verifier is None:
        raise AccessError("That verifier does not have an account in the system.")

    if verifier.role != User.Role.VERIFIER:
        raise AccessError("That account is not a verifier.")

    if verifier == holder:
        raise AccessError("You cannot grant access to yourself.")

    # The contract requires the granter to have a registered identity — there would be
    # nothing to give access TO otherwise.
    if not Identity.objects.filter(owner=holder).exists():
        raise AccessError("You need to register your identity before granting access.")

    return verifier


def confirm_grant(holder, verifier_address, transaction_hash):
    """Verify a grant transaction on-chain, then record it.

    FOUR CHECKS, none of which trusts the browser.
    """
    verifier = check_can_grant(holder, verifier_address)

    # ---- 1. Did the transaction succeed? ------------------------------------------------
    try:
        receipt = blockchain.require_successful_transaction(transaction_hash)
    except BlockchainError as error:
        raise AccessError(
            "The blockchain transaction could not be confirmed. Please try again.",
            detail=error.detail,
        ) from error

    # ---- 2. Was it sent by THIS holder? -------------------------------------------------
    # Transactions are public. Without this, anyone could take a grant transaction off the
    # chain and submit it as their own, making our records claim a permission they never gave.
    if receipt["from_address"] != holder.wallet_address.lower():
        raise AccessError(
            "That transaction was not sent from your wallet.",
            detail=f"tx from {receipt['from_address']}, holder is {holder.wallet_address}",
        )

    # ---- 3. What did the contract actually record? ---------------------------------------
    # The expiry comes from the CONTRACT's own event, never from the browser. If we took the
    # duration on trust, a modified frontend could tell us "1 day" while the chain said ten
    # years, and our Access page would show a comforting lie.
    try:
        event = blockchain.get_event_from_transaction(transaction_hash, "AccessGranted")
    except BlockchainError as error:
        raise AccessError(error.message, detail=error.detail) from error

    if event is None:
        raise AccessError(
            "That transaction did not grant access.",
            detail=f"no AccessGranted event in {transaction_hash}",
        )

    if event["holder"].lower() != holder.wallet_address:
        raise AccessError(
            "The access grant on the blockchain belongs to a different holder.",
            detail=f"event holder {event['holder']}",
        )

    if event["verifier"].lower() != verifier.wallet_address:
        raise AccessError(
            "The access grant on the blockchain is for a different verifier.",
            detail=f"event verifier {event['verifier']}, submitted {verifier.wallet_address}",
        )

    # The contract computed this as block.timestamp + duration, so it is the network's view
    # of when access ends, not the browser's claim.
    expires_at = datetime.fromtimestamp(event["expiresAt"], tz=timezone.utc)

    # ---- 4. Is the permission actually live? ----------------------------------------------
    # Reads the resulting STATE rather than the transaction. Even if everything above were
    # somehow forged, this would fail.
    try:
        if not blockchain.has_access(holder.wallet_address, verifier.wallet_address):
            raise AccessError(
                "The access grant is not active on the blockchain.",
                detail="hasAccess() returned False after the grant transaction",
            )
    except BlockchainError as error:
        raise AccessError(error.message, detail=error.detail) from error

    # ---- Save ----------------------------------------------------------------------------
    # update_or_create, not create: the contract lets a holder grant again to the same
    # verifier to extend or shorten the window, overwriting the previous expiry. Our mirror
    # must do the same, or the table would fill with stale duplicate rows.
    with db_transaction.atomic():
        grant, created = AccessGrant.objects.update_or_create(
            holder=holder,
            verifier=verifier,
            defaults={
                "expires_at": expires_at,
                "revoked": False,          # granting again clears an earlier revocation
                "blockchain_tx_hash": transaction_hash,
                "revoked_tx_hash": "",
            },
        )

        AuditLog.record(
            actor=holder,
            target=verifier,
            action=AuditLog.Action.ACCESS_GRANTED,
            detail=f"Access granted to {verifier.short_address} until {expires_at:%d %b %Y}",
            transaction_hash=transaction_hash,
        )

    logger.info(
        "Access %s: %s -> %s until %s",
        "granted" if created else "updated",
        holder.wallet_address, verifier.wallet_address, expires_at,
    )

    return grant


def get_grants_for_holder(holder):
    """Every grant this holder has made, newest first.

    Read from the database because this only feeds a table. The status shown is derived from
    `revoked` and `expires_at` by the model — see AccessGrant.display_status.
    """
    return AccessGrant.objects.filter(holder=holder).select_related("verifier", "holder")


def check_can_revoke(holder, verifier_address):
    """The checks that run BEFORE the holder is asked to approve a revocation."""
    verifier = User.objects.filter(wallet_address=verifier_address.lower()).first()
    if verifier is None:
        raise AccessError("That verifier does not have an account in the system.")

    grant = AccessGrant.objects.filter(holder=holder, verifier=verifier).first()
    if grant is None:
        raise AccessError("You have not granted access to that verifier.")

    if grant.revoked:
        raise AccessError("You have already revoked this verifier's access.")

    return verifier, grant


def confirm_revoke(holder, verifier_address, transaction_hash):
    """Verify a revocation transaction on-chain, then record it — Flow E.

    WHY THIS FLOW MATTERS MORE THAN IT LOOKS
        Granting access is a promise a system can make cheaply. Being able to TAKE IT BACK,
        unilaterally and immediately, is what makes the promise mean anything. A holder needs
        nobody's cooperation to do this — not the verifier's, not an administrator's, not
        ours. The contract keys the permission on msg.sender, so the holder is the only
        address that can withdraw it.

        This is the step the FYP demonstration ends on, and it is the clearest single answer
        to "how is this better than a database?".

    FOUR CHECKS, mirroring the grant flow, none of which trusts the browser.
    """
    verifier, grant = check_can_revoke(holder, verifier_address)

    # ---- 1. Did the transaction succeed? ------------------------------------------------
    try:
        receipt = blockchain.require_successful_transaction(transaction_hash)
    except BlockchainError as error:
        raise AccessError(
            "The blockchain transaction could not be confirmed. Please try again.",
            detail=error.detail,
        ) from error

    # ---- 2. Was it sent by THIS holder? -------------------------------------------------
    # Without this, anyone could take a revocation transaction off the public chain and
    # submit it as their own, making our records show a permission as withdrawn when the
    # holder never withdrew it.
    if receipt["from_address"] != holder.wallet_address.lower():
        raise AccessError(
            "That transaction was not sent from your wallet.",
            detail=f"tx from {receipt['from_address']}, holder is {holder.wallet_address}",
        )

    # ---- 3. What did the contract actually record? ---------------------------------------
    try:
        event = blockchain.get_event_from_transaction(transaction_hash, "AccessRevoked")
    except BlockchainError as error:
        raise AccessError(error.message, detail=error.detail) from error

    if event is None:
        raise AccessError(
            "That transaction did not revoke access.",
            detail=f"no AccessRevoked event in {transaction_hash}",
        )

    if event["verifier"].lower() != verifier.wallet_address:
        raise AccessError(
            "The revocation on the blockchain is for a different verifier.",
            detail=f"event verifier {event['verifier']}, submitted {verifier.wallet_address}",
        )

    # ---- 4. Is the access ACTUALLY gone? --------------------------------------------------
    # THE CHECK THAT MATTERS MOST HERE. Recording a revocation that did not really take
    # effect would show the holder a reassuring "Revoked" while the verifier could still
    # verify them — the worst possible failure for this flow, because the holder would
    # believe they were protected when they were not.
    try:
        if blockchain.has_access(holder.wallet_address, verifier.wallet_address):
            raise AccessError(
                "The access has not actually been revoked on the blockchain.",
                detail="hasAccess() still returns True after the revoke transaction",
            )
    except BlockchainError as error:
        raise AccessError(error.message, detail=error.detail) from error

    # ---- Save ----------------------------------------------------------------------------
    with db_transaction.atomic():
        grant.revoked = True
        grant.revoked_tx_hash = transaction_hash
        grant.save(update_fields=["revoked", "revoked_tx_hash"])

        AuditLog.record(
            actor=holder,
            target=verifier,
            action=AuditLog.Action.ACCESS_REVOKED,
            detail=f"Access revoked from {verifier.short_address}",
            transaction_hash=transaction_hash,
        )

    logger.info(
        "Access revoked: %s -> %s", holder.wallet_address, verifier.wallet_address
    )

    return grant
