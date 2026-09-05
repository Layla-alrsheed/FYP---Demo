"""
Phase 6 tests — hashing and IPFS storage.

TWO KINDS OF TEST
    1. Hashing and validation. These need no network and always run. They are also the most
       important tests in this file, because SHA-256 is what the project's integrity claim
       rests on.
    2. Live Pinata upload and retrieval. Skipped, not failed, when PINATA_JWT is absent —
       "the examiner has no API token" is not a bug in our code.
"""

import hashlib
import io
import json
import unittest
import unittest.mock
from unittest.mock import patch

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from ipfs import services
from ipfs.exceptions import (
    DocumentTooLarge,
    IPFSNotConfigured,
    IPFSRetrievalFailed,
    IPFSUploadFailed,
)

User = get_user_model()

DOCUMENT = b"National ID card for Ahmed. Number: 44012345."

SKIP_REASON = (
    "PINATA_JWT is not set in backend/.env. Add your Pinata API token to run the live "
    "upload and retrieval tests."
)


def pinata_is_configured():
    return bool(settings.PINATA_JWT)


class HashingTests(TestCase):
    """SHA-256 — the foundation of the project's tamper detection.

    Each test here proves one of the properties Section 2.2.4.1 of the thesis relies on.
    """

    def test_a_hash_is_64_hex_characters(self):
        """Proves the output is the right shape to store on-chain as bytes32.

        SHA-256 produces 256 bits = 32 bytes. Written in hex, each byte is two characters,
        so the result is always exactly 64 characters — never more, never less, whatever the
        size of the input.
        """
        result = services.calculate_sha256(DOCUMENT)

        self.assertEqual(len(result), 64)
        self.assertTrue(all(c in "0123456789abcdef" for c in result))

    def test_the_same_document_always_produces_the_same_hash(self):
        """PROVES DETERMINISM — without this, verification could never work.

        The whole scheme depends on the verifier, months later, recomputing exactly the hash
        the issuer computed.
        """
        self.assertEqual(services.calculate_sha256(DOCUMENT), services.calculate_sha256(DOCUMENT))

    def test_changing_one_byte_changes_the_hash_completely(self):
        """PROVES THE AVALANCHE EFFECT — this is the tamper detection itself.

        We change a single character: "44012345" becomes "44012346". The two hashes are not
        merely different, they share almost nothing. That is why a forged document cannot be
        made to keep its original fingerprint.
        """
        modified = DOCUMENT.replace(b"44012345", b"44012346")

        original_hash = services.calculate_sha256(DOCUMENT)
        modified_hash = services.calculate_sha256(modified)

        self.assertNotEqual(original_hash, modified_hash)

        # Two unrelated 64-character hex strings would share about 4 characters by chance.
        # Asserting fewer than 20 match proves the change propagated through the whole
        # digest, rather than only altering the part that corresponds to the edited byte.
        matching = sum(1 for a, b in zip(original_hash, modified_hash) if a == b)
        self.assertLess(matching, 20)

    def test_our_hash_matches_the_standard_library(self):
        """Proves we implement real SHA-256, not something merely similar.

        Comparing against hashlib directly means an examiner can verify the same value with
        any SHA-256 tool on any machine.
        """
        self.assertEqual(services.calculate_sha256(DOCUMENT), hashlib.sha256(DOCUMENT).hexdigest())

    def test_chunked_reading_gives_the_same_result_as_hashing_all_at_once(self):
        """Proves reading in pieces is safe.

        We hash in 64 KB chunks to keep memory flat on large files. This confirms that
        feeding a hash function piece by piece produces exactly the same digest as feeding
        it everything at once — a defining property of how hash functions work.
        """
        large_document = b"x" * (services.CHUNK_SIZE * 3 + 517)   # deliberately not a round number

        from_file = services.calculate_sha256(io.BytesIO(large_document))

        self.assertEqual(from_file, hashlib.sha256(large_document).hexdigest())

    def test_a_django_uploaded_file_hashes_correctly(self):
        """Proves the real upload path works, not just BytesIO.

        Django wraps uploads in its own class with a .chunks() method, which is what the
        service uses when it is available.
        """
        uploaded = SimpleUploadedFile("id.pdf", DOCUMENT, content_type="application/pdf")

        self.assertEqual(services.calculate_sha256(uploaded), hashlib.sha256(DOCUMENT).hexdigest())

    def test_the_file_can_still_be_read_after_hashing(self):
        """PROVES THE FILE POINTER IS REWOUND — a real bug this guards against.

        Reading a file moves its cursor to the end. If hashing left it there, the upload
        that follows would find nothing to read and would silently store an EMPTY file. No
        error would be raised; the document would simply be gone, and the mismatch would
        only surface at verification time, looking exactly like tampering.
        """
        uploaded = SimpleUploadedFile("id.pdf", DOCUMENT)

        services.calculate_sha256(uploaded)

        self.assertEqual(uploaded.read(), DOCUMENT)

    def test_hashing_the_same_file_twice_gives_the_same_result(self):
        """The same guarantee from the other direction: hashing is repeatable on one file."""
        uploaded = SimpleUploadedFile("id.pdf", DOCUMENT)

        self.assertEqual(services.calculate_sha256(uploaded), services.calculate_sha256(uploaded))

    def test_different_documents_produce_different_hashes(self):
        hashes = {
            services.calculate_sha256(b"document one"),
            services.calculate_sha256(b"document two"),
            services.calculate_sha256(b""),
        }
        self.assertEqual(len(hashes), 3)


class HashComparisonTests(TestCase):
    """Comparing a freshly computed hash with one read back from the blockchain."""

    def test_identical_hashes_match(self):
        digest = services.calculate_sha256(DOCUMENT)
        self.assertTrue(services.hashes_match(digest, digest))

    def test_case_and_prefix_differences_are_ignored(self):
        """Proves spelling differences do not cause a false mismatch.

        The blockchain may hand back "0xAB…" while we computed "ab…". Without normalising,
        a perfectly valid document would be reported as tampered with — a false accusation,
        which is far worse than an inconvenience.
        """
        digest = services.calculate_sha256(DOCUMENT)

        self.assertTrue(services.hashes_match(digest, digest.upper()))
        self.assertTrue(services.hashes_match(digest, "0x" + digest))
        self.assertTrue(services.hashes_match("0x" + digest.upper(), digest))

    def test_different_hashes_do_not_match(self):
        """Proves the comparison actually detects a modified document."""
        original = services.calculate_sha256(DOCUMENT)
        modified = services.calculate_sha256(DOCUMENT + b" tampered")

        self.assertFalse(services.hashes_match(original, modified))

    def test_empty_or_missing_hashes_never_match(self):
        """Proves absent data is never mistaken for agreement.

        If a missing hash compared equal to another missing hash, a record with no anchored
        hash would "verify" successfully. That would be a serious security hole.
        """
        digest = services.calculate_sha256(DOCUMENT)

        self.assertFalse(services.hashes_match("", ""))
        self.assertFalse(services.hashes_match(None, None))
        self.assertFalse(services.hashes_match(digest, ""))
        self.assertFalse(services.hashes_match("", digest))


class JsonSerialisationTests(TestCase):
    """Credential JSON must hash identically however the dict was built."""

    def test_key_order_does_not_change_the_hash(self):
        """PROVES CANONICAL SERIALISATION — subtle, and important.

        The issuer signs the hash of a credential's JSON. If the same credential produced
        different bytes depending on the order its dict happened to be assembled in, then
        verification would fail on a genuine credential.

        sort_keys=True makes the output depend only on the CONTENT. These two dicts have
        their keys in opposite orders and must hash the same.
        """
        first = {"type": "Student ID", "holder": "0xabc", "number": "44012345"}
        second = {"number": "44012345", "holder": "0xabc", "type": "Student ID"}

        to_bytes = lambda data: json.dumps(data, sort_keys=True, separators=(",", ":")).encode()

        self.assertEqual(
            services.calculate_sha256(to_bytes(first)),
            services.calculate_sha256(to_bytes(second)),
        )

    def test_changing_a_value_changes_the_hash(self):
        """The counterpart: real content changes must be detected."""
        to_bytes = lambda data: json.dumps(data, sort_keys=True, separators=(",", ":")).encode()

        original = to_bytes({"type": "Student ID", "number": "44012345"})
        altered = to_bytes({"type": "Student ID", "number": "44012346"})

        self.assertNotEqual(
            services.calculate_sha256(original), services.calculate_sha256(altered)
        )


class ConfigurationTests(TestCase):
    """Misconfiguration must produce a clear message, not a confusing crash."""

    @override_settings(PINATA_JWT="")
    def test_uploading_without_a_token_is_reported_clearly(self):
        with self.assertRaises(IPFSNotConfigured) as context:
            services.upload_file(io.BytesIO(DOCUMENT), name="id.pdf")

        self.assertIn("not configured", context.exception.message.lower())

    @override_settings(PINATA_JWT="")
    def test_status_reports_missing_configuration_without_raising(self):
        status = services.get_storage_status()

        self.assertFalse(status["configured"])
        self.assertIsNotNone(status["error"])

    @override_settings(PINATA_JWT="test-token")
    def test_an_empty_document_is_rejected_before_any_upload(self):
        """Proves we do not waste a network call — or store nothing — on an empty file.

        This also guards the file-pointer bug from the other side: if hashing ever failed to
        rewind, the upload would arrive here empty and be refused loudly rather than
        silently storing zero bytes.
        """
        with self.assertRaises(IPFSUploadFailed) as context:
            services.upload_file(io.BytesIO(b""), name="empty.pdf")

        self.assertIn("empty", context.exception.message.lower())

    @override_settings(PINATA_JWT="test-token")
    def test_an_oversized_document_is_rejected_before_any_upload(self):
        """Proves the size limit is enforced locally, protecting server memory."""
        oversized = io.BytesIO(b"x" * (services.MAX_FILE_SIZE + 1))

        with self.assertRaises(DocumentTooLarge):
            services.upload_file(oversized, name="huge.pdf")


class RetrievalRetryTests(TestCase):
    """Retrieval must survive a gateway that has not caught up yet.

    Content pinned moments ago is not instantly available everywhere. During the FYP demo a
    verifier may check a credential issued seconds earlier, and a transient 404 would look
    exactly like tampering — the most misleading failure this system could produce.

    These tests use mocks rather than real network calls, so they run anywhere and stay fast.
    """

    @override_settings(PINATA_GATEWAY="https://gateway.example.test")
    @patch("ipfs.services.time.sleep")          # do not actually wait during tests
    @patch("ipfs.services.requests.get")
    def test_a_transient_404_is_retried_and_then_succeeds(self, mock_get, mock_sleep):
        """PROVES THE FIX: a gateway that catches up on the second try still works."""
        not_yet = unittest.mock.Mock(ok=False, status_code=404)
        arrived = unittest.mock.Mock(ok=True, status_code=200, content=DOCUMENT)
        mock_get.side_effect = [not_yet, arrived]

        self.assertEqual(services.get_file("QmTestCid"), DOCUMENT)
        self.assertEqual(mock_get.call_count, 2)

    @override_settings(PINATA_GATEWAY="https://gateway.example.test")
    @patch("ipfs.services.time.sleep")
    @patch("ipfs.services.requests.get")
    def test_a_document_that_is_really_missing_eventually_fails(self, mock_get, mock_sleep):
        """Proves retrying is bounded — a genuinely absent document does not hang forever."""
        mock_get.return_value = unittest.mock.Mock(ok=False, status_code=404)

        with self.assertRaises(IPFSRetrievalFailed):
            services.get_file("QmMissingCid")

        self.assertEqual(mock_get.call_count, services.RETRY_ATTEMPTS)

    @override_settings(PINATA_GATEWAY="https://gateway.example.test")
    @patch("ipfs.services.time.sleep")
    @patch("ipfs.services.requests.get")
    def test_an_authentication_error_is_not_retried(self, mock_get, mock_sleep):
        """Proves we only retry what retrying could fix.

        A bad token will still be a bad token in two seconds, so retrying would just waste
        the user's time and hammer the gateway.
        """
        mock_get.return_value = unittest.mock.Mock(ok=False, status_code=401)

        with self.assertRaises(IPFSRetrievalFailed):
            services.get_file("QmTestCid")

        self.assertEqual(mock_get.call_count, 1)


class StatusEndpointTests(TestCase):
    """The HTTP layer over the storage status service."""

    def setUp(self):
        self.client = APIClient()
        self.user = User.objects.create_user(
            wallet_address="0x2222222222222222222222222222222222222222",
            role=User.Role.HOLDER,
        )

    def test_the_status_endpoint_requires_authentication(self):
        self.assertEqual(self.client.get("/api/ipfs/status/").status_code, 401)

    @override_settings(PINATA_JWT="")
    def test_the_endpoint_returns_200_when_storage_is_unconfigured(self):
        """Proves a missing token is reported as data, not as a broken API.

        The frontend needs to be able to say "storage is not set up" rather than showing a
        generic server error.
        """
        self.client.force_authenticate(user=self.user)

        response = self.client.get("/api/ipfs/status/")

        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.data["configured"])
        self.assertIsNotNone(response.data["error"])


@unittest.skipUnless(pinata_is_configured(), SKIP_REASON)
class LivePinataTests(TestCase):
    """Real uploads and downloads — the Phase 6 gate."""

    def test_credentials_are_accepted(self):
        """Proves the PINATA_JWT in .env actually works."""
        status = services.get_storage_status()

        self.assertTrue(status["configured"])
        self.assertTrue(status["connected"], f"Pinata rejected our token: {status['error']}")

    def test_a_document_can_be_uploaded_and_retrieved_unchanged(self):
        """THE PHASE 6 GATE, and a rehearsal of the whole integrity mechanism.

            upload -> get a CID -> download by that CID -> the bytes are identical
                   -> the recomputed hash equals the original

        If this holds, the verification step in Phase 10 has a sound foundation.
        """
        original_hash = services.calculate_sha256(DOCUMENT)

        result = services.upload_file(io.BytesIO(DOCUMENT), name="phase6-test.txt")
        self.assertTrue(result["ipfs_cid"])

        retrieved = services.get_file(result["ipfs_cid"])

        self.assertEqual(retrieved, DOCUMENT)
        self.assertEqual(services.calculate_sha256(retrieved), original_hash)

    def test_verify_document_confirms_an_unmodified_document(self):
        """Proves the Flow D helper reports a genuine document as valid."""
        original_hash = services.calculate_sha256(DOCUMENT)
        result = services.upload_file(io.BytesIO(DOCUMENT), name="phase6-verify.txt")

        matches, actual_hash = services.verify_document(result["ipfs_cid"], original_hash)

        self.assertTrue(matches)
        self.assertEqual(actual_hash, original_hash)

    def test_verify_document_detects_a_wrong_expected_hash(self):
        """PROVES TAMPER DETECTION END TO END.

        The document in storage is genuine, but the hash we compare against does not match
        it — exactly what happens when a document has been altered since it was anchored.
        Verification must fail, and this is the NOT_VERIFIED outcome in Phase 10.
        """
        result = services.upload_file(io.BytesIO(DOCUMENT), name="phase6-tamper.txt")
        wrong_hash = services.calculate_sha256(DOCUMENT + b" tampered")

        matches, actual_hash = services.verify_document(result["ipfs_cid"], wrong_hash)

        self.assertFalse(matches)
        self.assertNotEqual(actual_hash, wrong_hash)

    def test_json_upload_returns_a_matching_hash(self):
        """Proves the credential path: serialise, hash, upload, and download identically."""
        credential = {"type": "Student ID", "holder": "0xabc", "number": "44012345"}

        result = services.upload_json(credential, name="phase6-credential.json")
        retrieved = services.get_file(result["ipfs_cid"])

        self.assertEqual(services.calculate_sha256(retrieved), result["document_hash"])
        self.assertEqual(json.loads(retrieved), credential)
