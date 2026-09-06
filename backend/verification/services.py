"""
The VerificationService — Flow D.

THIS IS WHERE EVERY PART OF THE PROJECT COMES TOGETHER.

    access control (Phase 9)  ->  is this verifier allowed to look at all?
    IPFS (Phase 6)            ->  fetch the credential as it is stored now
    SHA-256 (Phase 6)         ->  recompute its fingerprint from those exact bytes
    blockchain (Phase 4/5)    ->  read the fingerprint that was anchored at issuance
    signatures (Phase 8)      ->  confirm an authorized issuer really issued it

THE ORDER OF THE CHECKS IS ITSELF A SECURITY DECISION
    Access is checked FIRST, before anything is fetched from IPFS and before we look at any
    credential. A verifier without permission must learn NOTHING — not the holder's document,
    not their CID, not even whether their credential is valid. Checking access last would
    still return the right answer, but it would leak information along the way.

WHERE THE TRUST ACTUALLY SITS
    We do not ask IPFS whether the document is genuine — IPFS just hands over bytes.
    We do not ask our own database — a database row can be edited.
    We take the bytes, judge them ourselves, and compare against a value stored somewhere
    nobody can quietly change.

    That sentence is the whole project. Students should be able to say it unprompted.

WHY DJANGO DOES THE COMPARISON AND NOT THE SMART CONTRACT
    A contract has no network access: it cannot download from IPFS and it cannot hash a
    file. The blockchain's job is to be the tamper-proof place the trusted hash is STORED.
    The thesis's Flow D diagram draws it the other way round, and this is the single most
    likely question in a viva.
"""

import logging

from django.db import transaction as db_transaction

from accounts.models import User
from blockchain import services as blockchain
from blockchain.exceptions import BlockchainError
from credentials.models import Credential
from credentials.services import verify_credential_signature
from ipfs import services as ipfs
from ipfs.exceptions import IPFSError

from .models import AuditLog, VerificationRecord

logger = logging.getLogger(__name__)

Result = VerificationRecord.Result


class VerificationOutcome:
    """The answer returned to the verifier.

    Deliberately NOT an exception, even for failures. "Not verified" is a legitimate result
    of a successful request — the verifier asked a question and got an answer. Raising for it
    would make the frontend treat a working system as broken, and would blur the line between
    "the check failed" and "the check could not be run".
    """

    def __init__(self, result, reason, credential=None, details=None):
        self.result = result
        self.reason = reason          # one sentence, written for a person
        self.credential = credential
        self.details = details or {}  # extra facts to display on a successful result

    @property
    def verified(self):
        return self.result == Result.VERIFIED


def verify(verifier, holder_address, credential_id=None):
    """Run the full verification and return a VerificationOutcome.

    Every path through this function records a VerificationRecord, so the history shows
    refusals as well as successes.
    """
    holder = User.objects.filter(wallet_address=holder_address.lower()).first()

    if holder is None:
        # Deliberately the same wording as "no access". Saying "that wallet is not in the
        # system" would let a verifier probe for which addresses have accounts.
        return _record(
            verifier, holder, None,
            Result.ACCESS_DENIED,
            "You do not currently have permission to verify this identity.",
        )

    # ---- 1. ACCESS: asked first, so a verifier without permission learns nothing ---------
    try:
        # Reads the CONTRACT, never the AccessGrant table. One call answers three questions
        # at once — never granted, revoked, and expired all return false — because the
        # contract compares an expiry timestamp against the current block time.
        has_access = blockchain.has_access(holder.wallet_address, verifier.wallet_address)
    except BlockchainError as error:
        # The chain is unreachable. This is NOT a verification failure — we could not run the
        # check at all, and saying "not verified" would be a false accusation.
        raise VerificationUnavailable(error.message, detail=error.detail) from error

    if not has_access:
        return _record(
            verifier, holder, None,
            Result.ACCESS_DENIED,
            "You do not currently have permission to verify this identity. "
            "The holder must grant you access first.",
        )

    # ---- 2. Which credential are we checking? -------------------------------------------
    credentials = Credential.objects.filter(holder=holder).order_by("-issued_at")

    if credential_id is not None:
        credential = credentials.filter(id=credential_id).first()
    else:
        credential = credentials.first()

    if credential is None:
        return _record(
            verifier, holder, None,
            Result.CREDENTIAL_INVALID,
            "This holder has no credential to verify.",
        )

    # ---- 3. Has the issuer revoked it? ---------------------------------------------------
    # Read from the chain, not from our `status` column. An issuer revokes on-chain, and our
    # database may not have caught up — trusting the local copy could report a revoked
    # credential as valid.
    try:
        on_chain = _find_on_chain_credential(holder.wallet_address, credential.credential_hash)
    except BlockchainError as error:
        raise VerificationUnavailable(error.message, detail=error.detail) from error

    if on_chain is None:
        # The credential exists in our database but has no anchor on this chain. Either it
        # was never anchored, or Ganache was restarted and the history is gone.
        return _record(
            verifier, holder, credential,
            Result.CREDENTIAL_INVALID,
            "This credential is not recorded on the blockchain.",
        )

    if on_chain["revoked"]:
        return _record(
            verifier, holder, credential,
            Result.CREDENTIAL_REVOKED,
            "This credential has been revoked by the issuer.",
        )

    # ---- 4-6. INTEGRITY: fetch, re-hash, compare ------------------------------------------
    try:
        matches, actual_hash = ipfs.verify_document(
            credential.ipfs_cid, on_chain["credential_hash"]
        )
    except IPFSError as error:
        # Storage is unreachable. Again: we could not run the check, so we must not claim
        # the document failed it.
        raise VerificationUnavailable(error.message, detail=error.detail) from error

    if not matches:
        # THE TAMPER DETECTION. The document that came back from storage does not hash to
        # the value anchored when it was issued, so it has changed since.
        logger.warning(
            "Verification failed for %s: hash mismatch (chain=%s, actual=%s)",
            holder.wallet_address, on_chain["credential_hash"][:12], actual_hash[:12],
        )
        return _record(
            verifier, holder, credential,
            Result.NOT_VERIFIED,
            "The document hash does not match the hash stored on the blockchain. "
            "The document may have been modified.",
        )

    # ---- 7. AUTHENTICITY: who issued it? ---------------------------------------------------
    # Integrity alone only proves the document has not changed since somebody wrote it. This
    # is what proves WHO wrote it, and that they were entitled to.
    signer = verify_credential_signature(
        credential.signature,
        holder.wallet_address,
        credential.credential_type,
        credential.credential_hash,
    )

    if signer is None:
        return _record(
            verifier, holder, credential,
            Result.CREDENTIAL_INVALID,
            "The credential signature could not be verified.",
        )

    if signer != on_chain["issuer"]:
        # The signature is real but belongs to a different key than the one the contract
        # records as the issuer — the credential was signed by someone else.
        logger.warning(
            "Verification failed for %s: signer %s != on-chain issuer %s",
            holder.wallet_address, signer, on_chain["issuer"],
        )
        return _record(
            verifier, holder, credential,
            Result.CREDENTIAL_INVALID,
            "The credential was not signed by the issuer recorded on the blockchain.",
        )

    try:
        if not blockchain.is_authorized_issuer(signer):
            # A valid signature from an unauthorized wallet proves who signed, not that they
            # had any right to issue.
            return _record(
                verifier, holder, credential,
                Result.CREDENTIAL_INVALID,
                "The issuer of this credential is not authorized.",
            )
    except BlockchainError as error:
        raise VerificationUnavailable(error.message, detail=error.detail) from error

    # ---- 8. Every check passed --------------------------------------------------------------
    return _record(
        verifier, holder, credential,
        Result.VERIFIED,
        "The identity and credential passed all verification checks.",
        details={
            "credential_hash": credential.credential_hash,
            "issuer_address": on_chain["issuer"],
            "issued_at": credential.issued_at.isoformat(),
            "blockchain_tx_hash": credential.blockchain_tx_hash,
        },
    )


class VerificationUnavailable(Exception):
    """The verification could not be RUN — the chain or storage was unreachable.

    Kept separate from a failed result on purpose. "The blockchain is down" and "this
    document was tampered with" are completely different things, and reporting the first as
    the second would be a false accusation against an innocent document.
    """

    def __init__(self, message, detail=None):
        self.message = message
        self.detail = detail
        super().__init__(message)


def _find_on_chain_credential(holder_address, credential_hash):
    """Find the anchored credential whose hash matches the one we hold.

    WHY SEARCH BY HASH RATHER THAN USE THE DATABASE'S INDEX?
        Our Credential row has no on-chain index stored, and even if it did, matching by hash
        is stronger: it confirms that this exact credential is the one anchored, rather than
        trusting a number we recorded ourselves.
    """
    for entry in blockchain.get_credentials(holder_address):
        if ipfs.hashes_match(entry["credential_hash"], credential_hash):
            return entry
    return None


def _record(verifier, holder, credential, result, reason, details=None):
    """Save the attempt and return the outcome.

    Written for EVERY outcome, including refusals — a rejected verification is evidence too.
    """
    with db_transaction.atomic():
        VerificationRecord.objects.create(
            verifier=verifier,
            holder=holder or verifier,   # holder is None only when the wallet is unknown
            credential=credential,
            credential_type=credential.credential_type if credential else "",
            result=result,
            reason=reason,
        )

        AuditLog.record(
            actor=verifier,
            target=holder,
            action=AuditLog.Action.VERIFICATION_ATTEMPTED,
            detail=f"Verification result: {result}",
        )

    logger.info(
        "Verification by %s of %s -> %s",
        verifier.wallet_address,
        holder.wallet_address if holder else "unknown wallet",
        result,
    )

    return VerificationOutcome(result, reason, credential, details)


def get_verifiable_holders(verifier):
    """Holders who have granted this verifier access, checked against the chain.

    The AccessGrant table narrows the list cheaply, but every entry is then confirmed with
    hasAccess() — so a grant that was revoked or has expired never appears, even if our
    mirror has not caught up.
    """
    from credentials.models import AccessGrant

    holders = []
    grants = AccessGrant.objects.filter(verifier=verifier).select_related("holder")

    for grant in grants:
        try:
            if blockchain.has_access(grant.holder.wallet_address, verifier.wallet_address):
                holders.append(grant.holder)
        except BlockchainError:
            # If the chain is unreachable we show nothing rather than guessing from the
            # database, because guessing here could offer a holder who has revoked access.
            logger.warning("Could not check access for %s", grant.holder.wallet_address)

    return holders


def get_history(verifier):
    """Every verification this verifier has performed, newest first."""
    return (
        VerificationRecord.objects
        .filter(verifier=verifier)
        .select_related("holder", "credential")
    )


# ---------------------------------------------------------------------------------------
# Activity log — Phase 12
# ---------------------------------------------------------------------------------------

def get_activity(user, limit=None):
    """Every recorded action associated with this account.

    WHAT "ASSOCIATED WITH" MEANS, AND WHY IT IS BOTH SIDES
        An audit entry has an actor and, usually, a target. This returns entries where the
        user is EITHER — because both are things the user has a right to know about:

            actor  = things you did      "You granted access to Company B"
            target = things done to you  "Company B verified your identity — VERIFIED"

        The second half is the point of the whole phase. Chapter 1 of the thesis criticises
        centralized identity systems because individuals "have no reliable mechanism to audit
        who has accessed their data". Here they do: every verification attempt against a
        holder appears in the holder's own log, naming who made it and what the answer was —
        even though the holder was not the one who performed it.

    WHY IS THERE NO WAY TO ASK FOR SOMEONE ELSE'S LOG?
        The function takes a user and filters by it; the endpoint passes `request.user`. As
        with every other "my data" endpoint in this project, there is no parameter naming
        whose activity to fetch, so asking for another person's cannot be expressed.
    """
    from django.db.models import Q

    # Q lets us express OR in a database query. select_related fetches the actor and target
    # in the same query, instead of one extra query per row when the serializer reads them.
    entries = (
        AuditLog.objects
        .filter(Q(actor=user) | Q(target=user))
        .select_related("actor", "target")
    )

    return entries[:limit] if limit else entries
