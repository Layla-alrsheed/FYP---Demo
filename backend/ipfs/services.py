"""
The IPFS service — hashing documents and storing them off-chain.

THE THREE THINGS STUDENTS MUST NOT CONFUSE
    FILE         the actual bytes of the identity document or credential
    SHA-256 HASH a 64-character fingerprint of those bytes, computed by US
    CID          the address IPFS gives the content once stored

WHY DO WE STORE BOTH A HASH AND A CID, WHEN A CID IS ALSO CONTENT-DERIVED?
    A fair question, and a likely one in a viva. A CID *is* derived from the content, so it
    does detect change. But:

      - the CID is produced by IPFS, using whichever algorithm and chunking settings the
        provider chose. Two different tools can give the same file two different CIDs.
      - the SHA-256 is computed by us, from the raw bytes, with an algorithm we control and
        can recompute anywhere.

    The value anchored on the blockchain is the SHA-256, so verification never has to trust
    IPFS's own accounting. We ask IPFS for the bytes, then judge those bytes ourselves.

THE FLOW THIS FILE IMPLEMENTS

    Document
       |
       v
    SHA-256           <- computed here, BEFORE upload
       |
       v
    IPFS upload
       |
       v
    CID
       |
       v
    CID + hash anchored on the blockchain (by MetaMask, in the browser)

    The order matters. Hashing first, independently of IPFS, is what makes the hash a CHECK
    on the storage rather than a claim by it.

WHY NOT PUT THE DOCUMENT ITSELF ON THE BLOCKCHAIN?
    Because everything on a blockchain is public and permanent, and because storing bulk
    data on Ethereum is enormously expensive. Off-chain storage with an on-chain fingerprint
    gives tamper-evidence without either problem. This is the "hybrid model" the thesis
    describes in Section 2.2.6.
"""

import hashlib
import hmac
import json
import logging
import time

import requests
from django.conf import settings

from .exceptions import (
    DocumentTooLarge,
    IPFSError,
    IPFSNotConfigured,
    IPFSRetrievalFailed,
    IPFSUploadFailed,
)

logger = logging.getLogger(__name__)

PINATA_UPLOAD_URL = "https://api.pinata.cloud/pinning/pinFileToIPFS"
PINATA_AUTH_TEST_URL = "https://api.pinata.cloud/data/testAuthentication"

# Reading a file in pieces rather than all at once. 64 KB is a common choice: big enough
# that we are not making thousands of tiny reads, small enough that memory stays flat no
# matter how large the file is.
CHUNK_SIZE = 64 * 1024

# Matches the upload limits set in settings.py. An identity document should never approach
# this, and refusing early stops someone exhausting the server's memory with a huge file.
MAX_FILE_SIZE = 10 * 1024 * 1024  # 10 MB

# Uploads can be slow; a read timeout stops a stalled connection tying up a Django worker
# forever. The pair is (connect timeout, read timeout).
UPLOAD_TIMEOUT = (10, 60)
DOWNLOAD_TIMEOUT = (10, 30)

# Freshly pinned content can take a moment to become available on a gateway, so retrieval
# retries a few times before giving up. See get_file() for why this matters.
RETRY_ATTEMPTS = 3
RETRY_BACKOFF_SECONDS = 1


# ---------------------------------------------------------------------------------------
# Hashing
# ---------------------------------------------------------------------------------------

def calculate_sha256(file_or_bytes):
    """Compute the SHA-256 of a document and return it as a 64-character hex string.

    THIS IS THE MOST IMPORTANT FUNCTION IN THE PROJECT'S INTEGRITY STORY, so it is worth
    reading line by line.

        sha256 = hashlib.sha256()      create the hashing object
        for chunk in ...:              read the file in pieces
            sha256.update(chunk)       feed each piece into the calculation
        return sha256.hexdigest()      the final fingerprint, as hex text

    WHY READ IN CHUNKS INSTEAD OF file.read()?
        Because file.read() loads the whole document into memory at once. Chunking keeps
        memory use constant whatever the file size. Feeding the pieces in one at a time
        produces exactly the same result as hashing the whole thing — that is a defining
        property of how hash functions work.

    WHAT MAKES THIS USEFUL?
        Change a single byte of the document and the output changes completely — that is the
        avalanche effect described in Section 2.2.4.1 of the thesis. And the function only
        runs one way: you cannot reconstruct the document from its hash. That is why putting
        the hash on a public blockchain does not expose the identity document.

    IMPORTANT DETAIL — THE FILE POINTER.
        Reading a file moves its internal cursor to the end. If we hashed a file and then
        handed it straight to the uploader, the uploader would find nothing left to read and
        would silently upload an EMPTY file. So we rewind afterwards. This is a real bug that
        is easy to write and hard to spot, because nothing raises an error.
    """
    sha256 = hashlib.sha256()

    # Bytes we already hold — used for credential JSON, which we generate ourselves.
    if isinstance(file_or_bytes, (bytes, bytearray)):
        sha256.update(file_or_bytes)
        return sha256.hexdigest()

    file = file_or_bytes

    # Start from the beginning. If something already read this file, its cursor is not at 0
    # and we would hash only the remainder.
    if hasattr(file, "seek"):
        file.seek(0)

    # Django's uploaded files offer .chunks(), which handles both in-memory and
    # temporary-file uploads. Plain file objects only have .read().
    if hasattr(file, "chunks"):
        for chunk in file.chunks(CHUNK_SIZE):
            sha256.update(chunk)
    else:
        while True:
            chunk = file.read(CHUNK_SIZE)
            if not chunk:
                break
            sha256.update(chunk)

    # Rewind so the caller can now upload the same file. See the note above.
    if hasattr(file, "seek"):
        file.seek(0)

    return sha256.hexdigest()


def hashes_match(hash_a, hash_b):
    """Compare two hashes safely.

    Case and any "0x" prefix are ignored, so a hash read back from the blockchain compares
    equal to one we just computed even if the spelling differs.

    `compare_digest` is used instead of `==` because it takes the same amount of time
    whether the values differ at the first character or the last. An ordinary comparison
    returns faster on an early mismatch, and that timing difference can leak information.
    It is close to irrelevant for public hashes like these, but it costs nothing and it is
    the correct habit for comparing security values.
    """
    a = (hash_a or "").removeprefix("0x").lower()
    b = (hash_b or "").removeprefix("0x").lower()

    if not a or not b:
        return False

    return hmac.compare_digest(a, b)


# ---------------------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------------------

def _auth_headers():
    """The Authorization header Pinata expects, or a clear error if it is missing."""
    if not settings.PINATA_JWT:
        raise IPFSNotConfigured(
            detail="PINATA_JWT is empty in backend/.env — add your Pinata API token."
        )

    return {"Authorization": f"Bearer {settings.PINATA_JWT}"}


def is_configured():
    """Whether an API token is present. Does not check that it is valid."""
    return bool(settings.PINATA_JWT)


# ---------------------------------------------------------------------------------------
# Upload
# ---------------------------------------------------------------------------------------

def upload_file(file, name=None):
    """Store a document on IPFS and return its CID.

    Returns {"ipfs_cid": ..., "size": ..., "timestamp": ...}

    WHAT ACTUALLY HAPPENS
        We POST the file to Pinata, which adds it to IPFS and "pins" it — meaning Pinata
        keeps a copy so the content stays retrievable. IPFS replies with the CID, the
        content-derived address anyone can now fetch it from.

    IMPORTANT PRIVACY NOTE FOR THE REPORT
        We upload documents unencrypted (a deliberate scope decision). A CID is not secret
        in any meaningful sense: anyone who learns it can fetch the document from any public
        gateway. This is listed as a known limitation, and it is the honest answer if an
        examiner asks how private the stored documents really are.
    """
    headers = _auth_headers()

    # Read the bytes once and reuse them. requests needs the content anyway, and holding it
    # here means the size check and the upload cannot disagree about what was sent.
    if hasattr(file, "seek"):
        file.seek(0)
    content = file.read() if hasattr(file, "read") else bytes(file)

    if len(content) == 0:
        raise IPFSUploadFailed(
            message="The document appears to be empty.",
            detail="zero-length upload rejected before contacting Pinata",
        )

    if len(content) > MAX_FILE_SIZE:
        raise DocumentTooLarge(
            detail=f"{len(content)} bytes exceeds the {MAX_FILE_SIZE} byte limit"
        )

    filename = name or getattr(file, "name", "document")

    try:
        response = requests.post(
            PINATA_UPLOAD_URL,
            headers=headers,
            files={"file": (filename, content)},
            # pinataMetadata gives the file a readable name in the Pinata dashboard, which
            # makes the demo far easier to talk through than a list of bare CIDs.
            data={"pinataMetadata": json.dumps({"name": filename})},
            timeout=UPLOAD_TIMEOUT,
        )
    except requests.RequestException as error:
        logger.error("IPFS upload failed to reach Pinata: %s", error)
        raise IPFSUploadFailed(
            message="Could not reach the document storage service. Please check your "
                    "internet connection and try again.",
            detail=str(error),
        ) from error

    if response.status_code == 401:
        raise IPFSNotConfigured(
            message="Document storage rejected our credentials.",
            detail="Pinata returned 401 — the PINATA_JWT in backend/.env is invalid or expired.",
        )

    if not response.ok:
        logger.error("Pinata upload returned %s: %s", response.status_code, response.text[:300])
        raise IPFSUploadFailed(detail=f"HTTP {response.status_code}: {response.text[:300]}")

    payload = response.json()
    cid = payload.get("IpfsHash")

    if not cid:
        raise IPFSUploadFailed(detail=f"Pinata response contained no CID: {payload}")

    logger.info("Uploaded %s to IPFS as %s (%d bytes)", filename, cid, len(content))

    return {
        "ipfs_cid": cid,
        "size": payload.get("PinSize", len(content)),
        "timestamp": payload.get("Timestamp"),
    }


def upload_json(data, name="credential.json"):
    """Store a JSON document (used for credentials) and return its CID and hash.

    WHY DOES THIS RETURN THE HASH TOO, WHEN upload_file DOES NOT?
        Because here WE create the bytes. A credential is serialised from a Python dict, and
        the exact bytes matter enormously: the issuer signs this hash, and verification
        recomputes it later. If the two serialisations differed by so much as a space, a
        genuine credential would fail verification.

        `sort_keys=True` is what prevents that. Python dictionaries preserve insertion order,
        so the same credential built in a different order would otherwise produce different
        bytes and a different hash. Sorting the keys makes the output depend only on the
        CONTENT, never on how the dict happened to be assembled. `separators` pins the
        spacing for the same reason.
    """
    content = json.dumps(data, sort_keys=True, separators=(",", ":")).encode("utf-8")

    document_hash = calculate_sha256(content)
    result = upload_file(content, name=name)
    result["document_hash"] = document_hash

    return result


# ---------------------------------------------------------------------------------------
# Retrieval
# ---------------------------------------------------------------------------------------

def get_file(cid, retries=RETRY_ATTEMPTS):
    """Fetch a document back from IPFS by its CID. Returns bytes.

    This is step 4 of verification: retrieve the content so we can re-hash it and compare
    against the value anchored on the blockchain.

    Fetching goes through a GATEWAY — an ordinary HTTPS server that speaks IPFS on our
    behalf, so Django does not have to run an IPFS node itself.

    WHY DOES THIS RETRY?
        Content that was pinned moments ago is not instantly available on every gateway. The
        gateway may not have fetched it from the network yet and answers 404 in the meantime.

        That matters here specifically: during the FYP demonstration a verifier may check a
        credential that was issued seconds earlier. Without a retry the verification would
        fail — and it would look exactly like tampering, which is the most misleading failure
        this system could produce. (This actually showed up as an intermittent test failure.)

        Only 404 and server errors are retried, with a short pause that grows each time. A
        401 is not retried, because a bad token will still be a bad token in two seconds.
    """
    if not cid:
        raise IPFSRetrievalFailed(detail="no CID supplied")

    url = f"{settings.PINATA_GATEWAY.rstrip('/')}/ipfs/{cid}"
    last_detail = None

    for attempt in range(retries):
        if attempt:
            # 1s, then 2s, then 4s — long enough to let a gateway catch up, short enough
            # that a genuinely missing document fails quickly.
            time.sleep(RETRY_BACKOFF_SECONDS * (2 ** (attempt - 1)))

        try:
            response = requests.get(url, timeout=DOWNLOAD_TIMEOUT)
        except requests.RequestException as error:
            last_detail = str(error)
            logger.warning("IPFS retrieval attempt %d failed for %s: %s", attempt + 1, cid, error)
            continue

        if response.ok:
            return response.content

        last_detail = f"HTTP {response.status_code} from {url}"

        # A permanent answer — retrying cannot change it, so stop now.
        if response.status_code not in (404, 429, 500, 502, 503, 504):
            break

        logger.warning(
            "IPFS gateway returned %s for %s (attempt %d of %d)",
            response.status_code, cid, attempt + 1, retries,
        )

    logger.error("IPFS retrieval gave up for %s: %s", cid, last_detail)
    raise IPFSRetrievalFailed(
        message="The document could not be retrieved from storage. Please try again.",
        detail=last_detail,
    )


def verify_document(cid, expected_hash):
    """Download a document and check it still matches its expected SHA-256.

    Returns (matches, actual_hash).

    THIS IS THE HEART OF FLOW D, and the single most important idea in the project:

        1. fetch the bytes from IPFS
        2. compute SHA-256 over what actually arrived
        3. compare with the hash anchored on the blockchain

    If the document was altered after issuance, the recomputed hash differs and verification
    fails. Note where the trust sits: we do not ask IPFS whether the document is genuine, and
    we do not ask our own database. We take the bytes, judge them ourselves, and compare
    against a value stored somewhere nobody can quietly edit.

    Phase 10 wraps this together with the access check and the signature check.
    """
    content = get_file(cid)
    actual_hash = calculate_sha256(content)

    return hashes_match(actual_hash, expected_hash), actual_hash


# ---------------------------------------------------------------------------------------
# Status
# ---------------------------------------------------------------------------------------

def get_storage_status():
    """Report whether document storage is usable. Never raises.

    Like the blockchain status check, this returns problems as data — a status endpoint that
    crashed when there was a problem would be reporting nothing at all.
    """
    status = {
        "configured": is_configured(),
        "connected": False,
        "gateway": settings.PINATA_GATEWAY,
        "error": None,
    }

    if not status["configured"]:
        status["error"] = "Document storage is not configured (PINATA_JWT is missing)."
        return status

    try:
        response = requests.get(
            PINATA_AUTH_TEST_URL, headers=_auth_headers(), timeout=(5, 10)
        )
        status["connected"] = response.ok
        if not response.ok:
            status["error"] = "Document storage rejected our credentials."
            logger.warning("Pinata auth test returned %s", response.status_code)
    except (requests.RequestException, IPFSError) as error:
        status["error"] = "Could not reach the document storage service."
        logger.warning("Pinata auth test failed: %s", error)

    return status
