"""
Credential issuance — Flow B.

WHAT IS A "VERIFIABLE CREDENTIAL", CONCRETELY?
    A small JSON document ("Ahmed holds Student ID 44012345, issued by the University")
    stored on IPFS, with two cryptographic facts recorded about it:

        INTEGRITY     its SHA-256 is anchored on the blockchain.
                      Re-hash it later; if the value differs, it was modified.

        AUTHENTICITY  the issuer signed that hash with their private key.
                      Recovering the signer's address proves WHO issued it.

    BOTH ARE NECESSARY, and students should be able to explain why neither is enough alone:

      - Integrity without authenticity: anyone could invent a credential, hash it, and
        anchor it. The hash would match perfectly. It would prove the document had not
        changed since the forger wrote it — which is worthless.

      - Authenticity without integrity: we would know the issuer signed *something*, but not
        that the document we are holding is that something.

    Together they answer the only question that matters: "did this specific organization
    issue this specific document, and is this it, unaltered?"

WHY DOES THE ISSUER SIGN IN METAMASK RATHER THAN DJANGO SIGNING FOR THEM?
    Because the signature IS the issuer's authority. If Django held an issuer key and signed
    on their behalf, then anyone who compromised our server could forge credentials from any
    issuer. Keeping the key in MetaMask means an issuer's power never leaves their own device.

THE THREE STEPS
    1. PREPARE   Django builds the credential JSON, hashes it, stores it on IPFS,
                 and returns the exact text the issuer must sign
    2. (browser) MetaMask signs that text, then sends issueCredential(...) on-chain
    3. CONFIRM   Django checks the transaction, the on-chain record, and the signature,
                 then saves
"""

import logging
from datetime import datetime, timezone

from django.db import transaction as db_transaction
from eth_account import Account
from eth_account.messages import encode_defunct

from accounts.models import User
from blockchain import services as blockchain
from blockchain.exceptions import BlockchainError
from identities.models import Identity
from ipfs import services as ipfs
from verification.models import AuditLog

from .models import Credential

logger = logging.getLogger(__name__)


class IssuanceError(Exception):
    """Issuance was refused. `message` is safe to show the user."""

    def __init__(self, message, detail=None):
        self.message = message
        self.detail = detail
        super().__init__(message)


# ---------------------------------------------------------------------------------------
# The signed message
# ---------------------------------------------------------------------------------------

def build_credential_message(holder_address, credential_type, credential_hash):
    """The exact text the issuer signs.

    WHY SIGN A SENTENCE RATHER THAN JUST THE HASH?
        Because MetaMask shows this text to the issuer before they approve. "Sign
        0x8f3a..." tells them nothing; this tells them who they are issuing to and what.
        A signing prompt the signer cannot read is a bad signing prompt.

    WHY MUST IT BE REBUILDABLE FROM STORED FIELDS?
        Verification, months later, has to reconstruct the identical text to check the
        signature. Every part of it therefore comes from data we store — the holder, the
        type, and the hash — and nothing from the moment of signing. If the wording ever
        changed, every previously issued credential would fail to verify, so this function
        must stay stable.

    Binding the holder and type into the signed text also matters: a signature collected for
    one credential cannot be presented as proof for a different one.
    """
    return (
        "Issue credential\n\n"
        f"Holder: {holder_address.lower()}\n"
        f"Type: {credential_type}\n"
        f"Credential hash: {credential_hash}"
    )


def verify_credential_signature(signature, holder_address, credential_type, credential_hash):
    """Recover the address that produced this signature, or None if it cannot be read.

    Same mechanism as wallet login: given the message and the signature, Ethereum lets us
    recover the one address that could have produced it. No secret is transmitted, and
    forging a signature for an address you do not control is computationally infeasible.
    """
    message = build_credential_message(holder_address, credential_type, credential_hash)

    try:
        return Account.recover_message(
            encode_defunct(text=message), signature=signature
        ).lower()
    except Exception as error:
        logger.warning("Could not recover credential signature: %s", error)
        return None


# ---------------------------------------------------------------------------------------
# Step 1 — prepare
# ---------------------------------------------------------------------------------------

def build_credential_document(holder, issuer, credential_type, credential_data):
    """Assemble the JSON that becomes the credential.

    Kept in its own function because BOTH issuance and verification must produce byte-identical
    output. Note there is no random or per-call value in here beyond `issued_at`, which is
    written into the stored file rather than recomputed later.
    """
    return {
        "type": credential_type,
        "holder": holder.wallet_address,
        "issuer": issuer.wallet_address,
        "issued_at": datetime.now(timezone.utc).isoformat(),
        "data": credential_data or {},
    }


def prepare_credential(issuer, holder_address, credential_type, credential_data):
    """Step 1: build the credential, hash it, store it on IPFS.

    Returns {credential_hash, ipfs_cid, signing_message, credential}.

    NOTHING IS SAVED to the database and nothing is anchored yet — the issuer has approved
    nothing so far.
    """
    holder = User.objects.filter(wallet_address=holder_address.lower()).first()
    if holder is None:
        raise IssuanceError("That holder does not have an account in the system.")

    if holder == issuer:
        raise IssuanceError("You cannot issue a credential to yourself.")

    # -- both authorization checks, before doing any work --------------------------------
    try:
        # THE IMPORTANT ONE: the contract's registry, not our database. Our `role` field
        # only decides what the interface offers; this decides whether the transaction will
        # succeed. Checking now means the issuer finds out here rather than after filling in
        # a form and approving a MetaMask prompt that then reverts.
        if not blockchain.is_authorized_issuer(issuer.wallet_address):
            raise IssuanceError(
                "Your wallet is not authorized to issue credentials on the blockchain. "
                "An administrator must authorize it first."
            )

        # A credential must attach to a registered identity — otherwise there is nothing for
        # verification to check it against.
        if not blockchain.is_registered(holder.wallet_address):
            raise IssuanceError(
                "That holder has not registered their identity on the blockchain yet."
            )
    except BlockchainError as error:
        raise IssuanceError(error.message, detail=error.detail) from error

    credential = build_credential_document(holder, issuer, credential_type, credential_data)

    # upload_json serialises with sorted keys and fixed separators, so the same content
    # always produces the same bytes and therefore the same hash. Without that, a credential
    # assembled in a different order would hash differently and fail verification.
    upload = ipfs.upload_json(credential, name=f"{credential_type}-credential.json")

    credential_hash = upload["document_hash"]

    logger.info(
        "Prepared %s credential for %s from issuer %s (hash %s)",
        credential_type, holder.wallet_address, issuer.wallet_address, credential_hash[:12],
    )

    return {
        "credential_hash": credential_hash,
        "ipfs_cid": upload["ipfs_cid"],
        # The exact text MetaMask must sign. Sending it from the server means the frontend
        # cannot accidentally sign something slightly different.
        "signing_message": build_credential_message(
            holder.wallet_address, credential_type, credential_hash
        ),
        "credential": credential,
    }


# ---------------------------------------------------------------------------------------
# Step 3 — confirm
# ---------------------------------------------------------------------------------------

def confirm_issuance(
    issuer, holder_address, credential_type, credential_data,
    credential_hash, ipfs_cid, signature, transaction_hash,
):
    """Step 3: verify everything, then save the credential.

    FIVE CHECKS, each closing a specific hole. All of them read the chain or the
    cryptography — none of them takes the browser's word for anything.
    """
    holder = User.objects.filter(wallet_address=holder_address.lower()).first()
    if holder is None:
        raise IssuanceError("That holder does not have an account in the system.")

    # ---- 0. Has this transaction already been recorded? ----------------------------------
    # FOUND BY THE PHASE 13 SECURITY REVIEW.
    #
    # Every check below asks the CHAIN, and every one of them passes when the same
    # transaction hash is submitted twice — because the chain genuinely does contain that
    # credential. Without this guard a repeated submission created a SECOND database row for
    # one on-chain credential: the holder saw a duplicate, and the issuer's count was wrong.
    #
    # The transaction hash is the right key. One transaction issued one credential, so one
    # transaction may produce at most one row. A database constraint enforces the same rule
    # (see the migration), because two simultaneous requests could both pass this check
    # before either had written anything.
    if Credential.objects.filter(blockchain_tx_hash=transaction_hash).exists():
        raise IssuanceError(
            "This credential has already been recorded.",
            detail=f"{transaction_hash} is already stored against a credential",
        )

    # ---- 1. Did the transaction succeed? -------------------------------------------------
    try:
        receipt = blockchain.require_successful_transaction(transaction_hash)
    except BlockchainError as error:
        raise IssuanceError(
            "The blockchain transaction could not be confirmed. Please try again.",
            detail=error.detail,
        ) from error

    # ---- 2. Was it sent by this issuer's wallet? -----------------------------------------
    # Transactions are public, so without this an issuer could submit somebody else's
    # issuance transaction and have the credential recorded as theirs.
    if receipt["from_address"] != issuer.wallet_address.lower():
        raise IssuanceError(
            "That transaction was not sent from your wallet.",
            detail=f"tx from {receipt['from_address']}, issuer is {issuer.wallet_address}",
        )

    # ---- 3. What did the contract actually record? ---------------------------------------
    # The credential's index comes from the event the CONTRACT emitted, not from the browser.
    try:
        event = blockchain.get_event_from_transaction(transaction_hash, "CredentialIssued")
    except BlockchainError as error:
        raise IssuanceError(error.message, detail=error.detail) from error

    if event is None:
        raise IssuanceError(
            "That transaction did not issue a credential.",
            detail=f"no CredentialIssued event in {transaction_hash}",
        )

    credential_id = event["credentialId"]

    if event["holder"].lower() != holder.wallet_address:
        raise IssuanceError(
            "The credential on the blockchain was issued to a different holder.",
            detail=f"event holder {event['holder']}, submitted {holder.wallet_address}",
        )

    # ---- 4. Does the anchored hash match what we are storing? -----------------------------
    try:
        on_chain = blockchain.get_credential(holder.wallet_address, credential_id)
    except BlockchainError as error:
        raise IssuanceError(error.message, detail=error.detail) from error

    if on_chain is None:
        raise IssuanceError("The credential could not be found on the blockchain.")

    if not ipfs.hashes_match(on_chain["credential_hash"], credential_hash):
        # Storing a hash that differs from the anchored one would make every future
        # verification of this credential fail, and look like tampering.
        raise IssuanceError(
            "The credential does not match the record on the blockchain.",
            detail=f"chain {on_chain['credential_hash'][:12]}, submitted {credential_hash[:12]}",
        )

    if on_chain["ipfs_cid"] != ipfs_cid:
        raise IssuanceError(
            "The storage reference does not match the record on the blockchain.",
            detail=f"chain has {on_chain['ipfs_cid']}, submitted {ipfs_cid}",
        )

    # ---- 5. Is the signature genuine, and from an authorized issuer? -----------------------
    # THIS IS THE AUTHENTICITY CHECK — the part that makes the credential "verifiable".
    signer = verify_credential_signature(
        signature, holder.wallet_address, credential_type, credential_hash
    )

    if signer is None:
        raise IssuanceError("The credential signature could not be read.")

    if signer != issuer.wallet_address.lower():
        # The signature is valid but was produced by a different key. Someone is presenting
        # another party's signature as their own.
        raise IssuanceError(
            "The credential signature does not match your wallet.",
            detail=f"signature recovers to {signer}, issuer is {issuer.wallet_address}",
        )

    # And finally: is that signer actually allowed to issue? A valid signature from an
    # unauthorized wallet proves who signed, not that they had the right to.
    try:
        if not blockchain.is_authorized_issuer(signer):
            raise IssuanceError("Your wallet is not authorized to issue credentials.")
    except BlockchainError as error:
        raise IssuanceError(error.message, detail=error.detail) from error

    # ---- Save --------------------------------------------------------------------------
    with db_transaction.atomic():
        credential = Credential.objects.create(
            holder=holder,
            issuer=issuer,
            credential_type=credential_type,
            credential_data=credential_data or {},
            credential_hash=credential_hash,
            ipfs_cid=ipfs_cid,
            signature=signature,
            blockchain_tx_hash=transaction_hash,
            status=Credential.Status.VALID,
        )

        AuditLog.record(
            actor=issuer,
            target=holder,
            action=AuditLog.Action.CREDENTIAL_ISSUED,
            detail=f"{credential_type} issued to {holder.short_address}",
            transaction_hash=transaction_hash,
        )

    logger.info(
        "Credential %s (%s) issued to %s by %s",
        credential.id, credential_type, holder.wallet_address, issuer.wallet_address,
    )

    return credential


# ---------------------------------------------------------------------------------------
# Queries
# ---------------------------------------------------------------------------------------

def get_registered_holders():
    """Holders who have registered an identity — the list an issuer can issue to.

    WHY DOES THE ISSUER PICK FROM A LIST RATHER THAN TYPING AN ADDRESS?
        A wallet address is 42 characters. One wrong character sends the credential to an
        address nobody controls — permanently, because the anchor is on-chain and cannot be
        edited. Choosing from a list removes that risk entirely.

    Only holders with an Identity row appear, because the contract refuses to issue against
    an unregistered address anyway.
    """
    return (
        User.objects
        .filter(role=User.Role.HOLDER, id__in=Identity.objects.values("owner_id"))
        .order_by("wallet_address")
    )


def get_credentials_for_holder(holder):
    return Credential.objects.filter(holder=holder).select_related("issuer", "holder")


def get_credentials_issued_by(issuer):
    return Credential.objects.filter(issuer=issuer).select_related("issuer", "holder")


def get_revocation_status(credentials):
    """Read each credential's CURRENT revoked state from the blockchain.

    Returns {credential_id: True/False}. Credentials that cannot be found on-chain are
    omitted, and the caller falls back to the stored value.

    WHY THIS EXISTS — A COMPLIANCE GAP FOUND IN THE PHASE 13 REVIEW
        The thesis requires the credential dashboard to show each credential's "current
        status (active or revoked)". Our `status` column was written once at issuance and
        never updated, so a credential the issuer had since revoked ON-CHAIN still displayed
        as Valid to its holder.

        Verification was never fooled — it reads the chain (Phase 10) — but the holder's own
        page was telling them something untrue, which is arguably worse: they would believe
        a credential was good and present it somewhere.

    WHY NOT JUST UPDATE THE DATABASE COLUMN WHEN A REVOCATION HAPPENS?
        Because the issuer revokes by sending a transaction directly to the contract. Our
        server is not involved and gets no notification, so there is no moment at which we
        could reliably write that row. Reading the chain when the list is displayed is the
        honest approach, and it matches the principle used everywhere else in this project:
        for anything that must be true, ask the chain.

    The cost is one contract call per holder, not per credential —
    blockchain.get_credentials() returns the whole list in one go.
    """
    statuses = {}

    # Group by holder so we make one chain call per holder rather than one per credential.
    holders = {credential.holder for credential in credentials}

    for holder in holders:
        try:
            on_chain = blockchain.get_credentials(holder.wallet_address)
        except BlockchainError as error:
            # The chain is unreachable. Report nothing rather than guessing — the caller
            # falls back to the stored value and the page still renders.
            logger.warning(
                "Could not read revocation status for %s: %s",
                holder.wallet_address, error.detail or error.message,
            )
            continue

        by_hash = {entry["credential_hash"].lower(): entry["revoked"] for entry in on_chain}

        for credential in credentials:
            if credential.holder_id != holder.id:
                continue
            revoked = by_hash.get(credential.credential_hash.lower())
            if revoked is not None:
                statuses[credential.id] = revoked

    return statuses
