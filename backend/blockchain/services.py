"""
The blockchain service — the ONLY place in Django that talks to the smart contract.

WHY DOES THIS FILE EXIST?
    The FYP guide says plainly: "Do not scatter web3.py code across views." If twenty views
    each built their own Web3 connection, then changing the RPC URL, handling a dropped
    connection, or reacting to a contract change would mean editing twenty files — and
    missing one. Everything funnels through here instead.

WHAT DOES DJANGO DO WITH THE CONTRACT, AND WHAT DOESN'T IT DO?
    Django READS. It never sends a user's transaction, because it does not hold anyone's
    private key — MetaMask does, and the user signs in their own browser. So this file has
    plenty of `.call()` and no user-facing `.transact()`.

    (The one exception is the administrative `authorize_issuer` command, which uses one of
    Ganache's own unlocked accounts. Even that needs no stored private key.)

WHY DOES DJANGO READ THE CHAIN AT ALL, WHEN SQLITE HAS THE SAME DATA?
    Because SQLite is a convenience copy and the chain is the truth. A database row can be
    edited by anyone with server access; a contract's state cannot. So every security
    decision — "does this verifier have access?", "is this the real hash?" — is answered by
    this file, never by a database query.

THE TRANSLATION THIS FILE OWNS
    Django works with SHA-256 hashes as 64-character hex STRINGS ("8f3a...92bc").
    The contract stores them as bytes32 — 32 raw BYTES.
    Converting between the two, consistently, in one place, is one of this module's jobs.
"""

import json
import logging
from pathlib import Path

from django.conf import settings
from web3 import Web3
from web3.exceptions import ContractLogicError, Web3RPCError

from .exceptions import (
    BlockchainError,
    BlockchainUnavailable,
    ContractNotConfigured,
    TransactionFailed,
    TransactionNotFound,
)

logger = logging.getLogger(__name__)

# Written by blockchain/compile.py every time the contract is compiled, so it can never
# drift out of date with the Solidity source.
ABI_PATH = Path(__file__).resolve().parent / "abi" / "IdentityManagement.json"


# ---------------------------------------------------------------------------------------
# Conversions between Django's types and the contract's types
# ---------------------------------------------------------------------------------------

def to_bytes32(hex_string):
    """Turn a 64-character SHA-256 hex string into the 32 bytes the contract expects.

        "8f3a...92bc"  ->  b'\\x8f\\x3a...\\x92\\xbc'

    A SHA-256 digest is 256 bits = 32 bytes. Written in hexadecimal each byte takes two
    characters, so the string form is always exactly 64 characters (or 66 with an "0x"
    prefix). Anything else is not a SHA-256 hash, so we reject it here rather than letting a
    confusing error surface from deep inside web3.
    """
    if isinstance(hex_string, bytes):
        return hex_string

    cleaned = hex_string.removeprefix("0x")
    if len(cleaned) != 64:
        raise ValueError(
            f"Expected a 64-character SHA-256 hex string, got {len(cleaned)} characters."
        )

    return bytes.fromhex(cleaned)


def from_bytes32(value):
    """Turn the contract's 32 bytes back into the hex string Django stores and displays."""
    if isinstance(value, str):
        return value.removeprefix("0x")
    return value.hex()


def to_address(address):
    """Convert a wallet address to the checksummed form web3.py requires.

    Ethereum addresses are case-insensitive, but web3.py insists on the EIP-55 "checksummed"
    mixed-case form, where the capitalisation itself encodes a checksum. That is a genuine
    safety feature: a mistyped address almost always fails the checksum instead of silently
    pointing somewhere else.

    We store addresses lowercase (so one wallet is always one account) and convert here, at
    the boundary. Doing it in one place means no caller has to remember.
    """
    return Web3.to_checksum_address(address)


# ---------------------------------------------------------------------------------------
# Connection
# ---------------------------------------------------------------------------------------

# The Web3 object and the contract object are cached at module level, because building them
# on every request would re-read the ABI file and re-parse it for no benefit. Django keeps a
# module loaded for the life of the process, so these are created once.
_w3 = None
_contract = None


def reset_connection():
    """Throw away the cached connection.

    Used by the tests, and useful after redeploying the contract, since CONTRACT_ADDRESS
    changes and the cached object would still point at the old one.
    """
    global _w3, _contract
    _w3 = None
    _contract = None


def get_web3():
    """Return a connected Web3 instance, or raise BlockchainUnavailable."""
    global _w3

    if _w3 is None:
        # A timeout matters: without one, a request to a dead RPC endpoint could hang the
        # Django worker until the browser gives up. Ten seconds is generous for a local node.
        _w3 = Web3(
            Web3.HTTPProvider(settings.BLOCKCHAIN_RPC_URL, request_kwargs={"timeout": 10})
        )

    if not _w3.is_connected():
        _w3 = None  # do not cache a dead connection — Ganache may come back
        raise BlockchainUnavailable(
            detail=f"No response from {settings.BLOCKCHAIN_RPC_URL}"
        )

    return _w3


def get_contract():
    """Return the deployed contract, ready to call.

    Two things must be true, and both are checked with a clear error:
      1. CONTRACT_ADDRESS is set in .env
      2. a contract actually exists at that address on THIS chain
    """
    global _contract

    if _contract is not None:
        return _contract

    if not settings.CONTRACT_ADDRESS:
        raise ContractNotConfigured(
            message="The identity contract has not been deployed yet.",
            detail="CONTRACT_ADDRESS is empty in backend/.env — run blockchain/deploy.py",
        )

    w3 = get_web3()
    address = to_address(settings.CONTRACT_ADDRESS)

    # THIS CHECK CATCHES THE MOST COMMON FAILURE IN THIS PROJECT.
    # Ganache's Quickstart creates a brand-new chain each time it starts, wiping every
    # deployed contract. The address in .env then points at an address holding no code.
    # Calls to it would return empty data and fail in baffling ways, so we detect it here
    # and say exactly what went wrong.
    if w3.eth.get_code(address) in (b"", b"0x"):
        raise ContractNotConfigured(
            detail=(
                f"No contract code at {address} on chain {w3.eth.chain_id}. "
                "Ganache was probably restarted — re-run blockchain/deploy.py."
            )
        )

    abi = json.loads(ABI_PATH.read_text(encoding="utf-8"))
    _contract = w3.eth.contract(address=address, abi=abi)
    return _contract


# ---------------------------------------------------------------------------------------
# Reads — identity
# ---------------------------------------------------------------------------------------

def is_registered(wallet_address):
    """Has this wallet registered an identity on-chain?"""
    return get_contract().functions.isRegistered(to_address(wallet_address)).call()


def get_identity(wallet_address):
    """Read an identity record, or return None if there is none.

    Returns a dict rather than the contract's raw tuple. A tuple would force every caller to
    remember that index 0 is the hash and index 2 is the timestamp — one renamed field and
    every caller breaks silently. Named keys make that impossible.
    """
    document_hash, ipfs_cid, registered_at, exists = (
        get_contract().functions.getIdentity(to_address(wallet_address)).call()
    )

    if not exists:
        return None

    return {
        "document_hash": from_bytes32(document_hash),
        "ipfs_cid": ipfs_cid,
        "registered_at": registered_at,   # a unix timestamp
    }


# ---------------------------------------------------------------------------------------
# Reads — issuers
# ---------------------------------------------------------------------------------------

def is_authorized_issuer(wallet_address):
    """Is this address allowed to issue credentials?

    IMPORTANT: this asks the CONTRACT, not our database. A user row may say role=ISSUER, but
    that is only our application's view. The contract is what actually decides whether an
    issuance transaction will succeed, so this is the answer that matters.
    """
    return get_contract().functions.authorizedIssuers(to_address(wallet_address)).call()


def get_contract_owner():
    """The address that deployed the contract — the only one that can authorize issuers."""
    return get_contract().functions.owner().call()


# ---------------------------------------------------------------------------------------
# Reads — credentials
# ---------------------------------------------------------------------------------------

def get_credential_count(holder_address):
    return get_contract().functions.getCredentialCount(to_address(holder_address)).call()


def get_credential(holder_address, credential_id):
    """Read one anchored credential.

    THE `credential_hash` RETURNED HERE IS THE TRUSTED VALUE. During verification (Phase 10)
    Django downloads the credential from IPFS, computes its SHA-256 afresh, and compares it
    with this. If they differ, the document was modified after it was issued.
    """
    try:
        credential_hash, ipfs_cid, issuer, issued_at, revoked = (
            get_contract()
            .functions.getCredential(to_address(holder_address), credential_id)
            .call()
        )
    except (ContractLogicError, Web3RPCError) as error:
        # The contract's `require(credentialId < length)` failed — there is no such
        # credential. That is a normal "not found", not a server error.
        #
        # TWO exception types are caught because different nodes report a revert
        # differently: web3.py raises ContractLogicError when it can decode the revert
        # itself, but Ganache returns a raw JSON-RPC error that surfaces as Web3RPCError.
        # Catching only one made this function crash against Ganache while looking correct.
        if "does not exist" not in str(error):
            # Some other problem — a dropped connection, say. Do not disguise it as
            # "no such credential", or a real fault would be silently swallowed.
            raise
        return None

    return {
        "credential_hash": from_bytes32(credential_hash),
        "ipfs_cid": ipfs_cid,
        "issuer": issuer.lower(),
        "issued_at": issued_at,
        "revoked": revoked,
    }


def get_credentials(holder_address):
    """Read every credential belonging to a holder, in issuance order."""
    count = get_credential_count(holder_address)

    credentials = []
    for credential_id in range(count):
        credential = get_credential(holder_address, credential_id)
        if credential:
            credential["credential_id"] = credential_id
            credentials.append(credential)

    return credentials


# ---------------------------------------------------------------------------------------
# Reads — access control
# ---------------------------------------------------------------------------------------

def has_access(holder_address, verifier_address):
    """Does this verifier currently have permission to verify this holder?

    THIS IS THE MOST IMPORTANT FUNCTION IN THE FILE.

    It is the first thing Phase 10's verification calls, before fetching anything from IPFS.
    A verifier without permission must learn nothing about the holder — not even whether
    their document is valid.

    One contract call answers three questions at once, because the contract compares an
    expiry timestamp against the current block time:
        never granted -> the stored value is 0    -> false
        revoked       -> set back to 0            -> false
        expired       -> the value is in the past -> false

    Note we do NOT consult the AccessGrant table here. That table is a mirror for the UI; if
    it disagreed with the chain, trusting it would be a security hole.
    """
    return (
        get_contract()
        .functions.hasAccess(to_address(holder_address), to_address(verifier_address))
        .call()
    )


def get_access_expiry(holder_address, verifier_address):
    """When a verifier's access expires, as a unix timestamp. 0 means no access."""
    return (
        get_contract()
        .functions.getAccessExpiry(to_address(holder_address), to_address(verifier_address))
        .call()
    )


# ---------------------------------------------------------------------------------------
# Transactions — inspecting what MetaMask sent
# ---------------------------------------------------------------------------------------

def get_transaction_receipt(tx_hash):
    """Look up a transaction and report whether it succeeded.

    WHY DOES DJANGO CHECK THIS AT ALL?
        MetaMask sends the transaction, and the browser then tells Django "here is the hash,
        please save it". But the browser is not trustworthy — it could send a hash for a
        transaction that failed, or one that never existed.

        So before recording anything, Django looks the transaction up on the chain itself and
        confirms it was actually mined and actually succeeded. Never trust the client for a
        fact the chain can confirm.

    `status` is 1 for success and 0 for a reverted transaction. A reverted transaction is
    still mined and still costs gas — it simply changed nothing. That distinction surprises
    people, and students should be ready to explain it.
    """
    w3 = get_web3()

    try:
        receipt = w3.eth.get_transaction_receipt(tx_hash)
    except Exception as error:
        raise TransactionNotFound(detail=f"{tx_hash}: {error}") from error

    return {
        "transaction_hash": receipt["transactionHash"].hex(),
        "block_number": receipt["blockNumber"],
        "status": receipt["status"],
        "successful": receipt["status"] == 1,
        "gas_used": receipt["gasUsed"],
        "from_address": receipt["from"].lower(),
        "to_address": receipt["to"].lower() if receipt["to"] else None,
    }


def get_event_from_transaction(tx_hash, event_name):
    """Read one event out of a transaction's receipt. Returns its arguments, or None.

    WHY DOES DJANGO NEED THIS?
        Some facts only exist in the transaction's result. When an issuer issues a
        credential, the contract assigns it an index in that holder's list — and the only
        place that index appears is the CredentialIssued event.

        We could instead read the holder's credential count and assume the newest one is
        ours, but that is a guess: if two issuers issued at almost the same moment, the
        newest might be someone else's. Reading the event tells us exactly which credential
        THIS transaction created.

    WHAT IS AN EVENT LOG, TECHNICALLY?
        A record written into the receipt when the contract runs `emit`. It is stored on the
        chain, cannot be altered afterwards, and — importantly — is produced by the CONTRACT,
        not by the caller. So an event is trustworthy in a way that anything the browser
        tells us is not.
    """
    w3 = get_web3()
    contract = get_contract()

    try:
        receipt = w3.eth.get_transaction_receipt(tx_hash)
    except Exception as error:
        raise TransactionNotFound(detail=f"{tx_hash}: {error}") from error

    event = getattr(contract.events, event_name, None)
    if event is None:
        raise BlockchainError(detail=f"The contract has no event called {event_name}")

    # process_receipt walks the receipt's logs and decodes the ones matching this event's
    # signature, using the ABI. Logs from other contracts are ignored.
    logs = event().process_receipt(receipt)

    if not logs:
        return None

    # dict() converts web3's AttributeDict into a plain dictionary, so callers do not need
    # to know anything about web3's own types.
    return dict(logs[0]["args"])


def require_successful_transaction(tx_hash):
    """Confirm a transaction exists and succeeded, or raise. Returns the receipt."""
    receipt = get_transaction_receipt(tx_hash)

    if not receipt["successful"]:
        raise TransactionFailed(
            detail=f"{tx_hash} was mined in block {receipt['block_number']} but reverted"
        )

    return receipt


# ---------------------------------------------------------------------------------------
# Status
# ---------------------------------------------------------------------------------------

def get_network_status():
    """A summary for the UI's "Blockchain Information" panel and the health check.

    This never raises. A status endpoint whose job is to report problems would be useless if
    it crashed when there was a problem — so failures are caught and returned as data.
    """
    status = {
        "connected": False,
        "rpc_url": settings.BLOCKCHAIN_RPC_URL,
        "chain_id": None,
        "block_number": None,
        "contract_address": settings.CONTRACT_ADDRESS or None,
        "contract_deployed": False,
        "error": None,
    }

    try:
        w3 = get_web3()
        status["connected"] = True
        status["chain_id"] = w3.eth.chain_id
        status["block_number"] = w3.eth.block_number

        get_contract()
        status["contract_deployed"] = True
    except (BlockchainUnavailable, ContractNotConfigured) as error:
        # The user-facing sentence goes in the response; the technical reason goes to the log.
        status["error"] = error.message
        logger.warning("Blockchain status check failed: %s", error.detail or error.message)

    return status
