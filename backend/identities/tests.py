"""
Phase 7 tests — identity registration (Flow A).

The interesting tests here are the NEGATIVE ones. Step 3 of registration receives values
from the browser, which the user controls, so the whole security question is: what happens
when those values are wrong or dishonest?

Live tests deploy their own contract on Ganache and are skipped, not failed, when Ganache is
not running. IPFS is mocked in most tests so they stay fast and do not depend on Pinata.
"""

import io
import unittest
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from rest_framework.test import APIClient
from web3 import Web3

from blockchain import services as blockchain
from identities.models import Identity
from ipfs import services as ipfs
from verification.models import AuditLog

from blockchain.tests import ARTIFACT_PATH, GANACHE_URL, ganache_is_running

User = get_user_model()

DOCUMENT = b"National ID card. Name: Ahmed. Number: 44012345."
DOCUMENT_HASH = ipfs.calculate_sha256(DOCUMENT)
FAKE_CID = "QmPhase7TestCidForIdentityDocument123"

SKIP_REASON = (
    f"Ganache is not running at {GANACHE_URL}. Open the Ganache app and click QUICKSTART."
)


def upload():
    """A fresh uploaded-file object. Each test needs its own, since reading consumes it."""
    return SimpleUploadedFile("national-id.pdf", DOCUMENT, content_type="application/pdf")


class PreparePermissionTests(TestCase):
    """Who may start a registration."""

    def setUp(self):
        self.client = APIClient()
        self.holder = User.objects.create_user(
            wallet_address="0xaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa", role=User.Role.HOLDER
        )
        self.verifier = User.objects.create_user(
            wallet_address="0xcccccccccccccccccccccccccccccccccccccccc", role=User.Role.VERIFIER
        )
        self.unassigned = User.objects.create_user(
            wallet_address="0xdddddddddddddddddddddddddddddddddddddddd"
        )

    def test_registration_requires_authentication(self):
        response = self.client.post("/api/identities/prepare/", {"document": upload()})

        self.assertEqual(response.status_code, 401)

    def test_a_verifier_cannot_register_an_identity(self):
        """Proves role enforcement happens on the SERVER.

        React hides the registration screen from a Verifier, but that is only a convenience —
        anyone can call this endpoint directly with curl. This check is the real one.
        """
        self.client.force_authenticate(user=self.verifier)

        response = self.client.post("/api/identities/prepare/", {"document": upload()})

        self.assertEqual(response.status_code, 403)

    def test_a_user_with_no_role_cannot_register(self):
        """Proves authentication and authorization are separate.

        This wallet proved it owns its private key, but an administrator has not approved it
        yet. Owning a wallet does not entitle anyone to use the system.
        """
        self.client.force_authenticate(user=self.unassigned)

        response = self.client.post("/api/identities/prepare/", {"document": upload()})

        self.assertEqual(response.status_code, 403)


class PrepareValidationTests(TestCase):
    """Input checking before anything is hashed or uploaded."""

    def setUp(self):
        self.client = APIClient()
        self.holder = User.objects.create_user(
            wallet_address="0xaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa", role=User.Role.HOLDER
        )
        self.client.force_authenticate(user=self.holder)

    def test_a_request_with_no_file_is_rejected(self):
        response = self.client.post("/api/identities/prepare/", {})

        self.assertEqual(response.status_code, 400)

    def test_an_empty_file_is_rejected(self):
        """Proves an empty document is refused before it reaches IPFS.

        An empty file would hash to a fixed, well-known value that every empty document
        shares — so it would identify nothing at all.
        """
        empty = SimpleUploadedFile("empty.pdf", b"", content_type="application/pdf")

        response = self.client.post("/api/identities/prepare/", {"document": empty})

        self.assertEqual(response.status_code, 400)
        self.assertIn("empty", response.data["message"].lower())

    @patch("identities.services.blockchain.is_registered", return_value=False)
    @patch("identities.services.ipfs.upload_file")
    def test_preparing_twice_is_refused(self, mock_upload, mock_registered):
        """Proves one wallet cannot register two identities.

        Without this, someone could overwrite their anchored hash after a document was
        challenged, destroying the tamper-evidence the project depends on. The contract
        enforces it too; this fails earlier, with a clearer message.
        """
        Identity.objects.create(
            owner=self.holder, document_hash=DOCUMENT_HASH, ipfs_cid=FAKE_CID
        )

        response = self.client.post("/api/identities/prepare/", {"document": upload()})

        self.assertEqual(response.status_code, 400)
        self.assertIn("already registered", response.data["message"].lower())
        # Nothing was uploaded — we refused before spending a network call.
        mock_upload.assert_not_called()

    @patch("identities.services.blockchain.is_registered", return_value=False)
    @patch("identities.services.ipfs.upload_file", return_value={"ipfs_cid": FAKE_CID, "size": 47})
    def test_prepare_returns_the_hash_and_cid(self, mock_upload, mock_registered):
        """Proves step 1 produces exactly what MetaMask needs, and saves nothing yet."""
        response = self.client.post(
            "/api/identities/prepare/", {"document": upload(), "document_type": "National ID"}
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["document_hash"], DOCUMENT_HASH)
        self.assertEqual(response.data["ipfs_cid"], FAKE_CID)

        # Crucially: no Identity row exists yet. The user has approved nothing.
        self.assertEqual(Identity.objects.count(), 0)

    @patch("identities.services.blockchain.is_registered", return_value=False)
    @patch("identities.services.ipfs.upload_file", return_value={"ipfs_cid": FAKE_CID, "size": 47})
    def test_the_hash_is_computed_from_the_real_file_contents(self, mock_upload, mock_registered):
        """Proves the hash belongs to THIS document, not to something generic.

        Comparing against a hash computed independently by the test is what makes this
        meaningful — the endpoint cannot be passing back a constant.
        """
        response = self.client.post("/api/identities/prepare/", {"document": upload()})

        self.assertEqual(response.data["document_hash"], ipfs.calculate_sha256(DOCUMENT))

    @patch("identities.services.blockchain.is_registered", return_value=False)
    @patch("identities.services.ipfs.upload_file", return_value={"ipfs_cid": FAKE_CID, "size": 5})
    def test_a_different_document_produces_a_different_hash(self, mock_upload, mock_registered):
        """The tamper-detection property, proved through the real endpoint."""
        modified = SimpleUploadedFile("id.pdf", DOCUMENT.replace(b"44012345", b"44012346"))

        response = self.client.post("/api/identities/prepare/", {"document": modified})

        self.assertNotEqual(response.data["document_hash"], DOCUMENT_HASH)


class ConfirmValidationTests(TestCase):
    """Shape checking on step 3, before any blockchain call is made."""

    def setUp(self):
        self.client = APIClient()
        self.holder = User.objects.create_user(
            wallet_address="0xaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa", role=User.Role.HOLDER
        )
        self.client.force_authenticate(user=self.holder)

        self.valid_body = {
            "document_hash": DOCUMENT_HASH,
            "ipfs_cid": FAKE_CID,
            "transaction_hash": "0x" + "ab" * 32,
            "document_type": "National ID",
        }

    def test_a_malformed_hash_is_rejected(self):
        for bad_hash in ["not-a-hash", "abc123", "f" * 63, ""]:
            body = {**self.valid_body, "document_hash": bad_hash}

            response = self.client.post("/api/identities/register/", body, format="json")

            self.assertEqual(response.status_code, 400, f"accepted bad hash: {bad_hash!r}")

    def test_a_malformed_transaction_hash_is_rejected(self):
        body = {**self.valid_body, "transaction_hash": "0xnope"}

        response = self.client.post("/api/identities/register/", body, format="json")

        self.assertEqual(response.status_code, 400)

    def test_missing_fields_are_rejected(self):
        response = self.client.post(
            "/api/identities/register/", {"document_hash": DOCUMENT_HASH}, format="json"
        )

        self.assertEqual(response.status_code, 400)


class IdentityMeEndpointTests(TestCase):
    """Reading back the registered identity."""

    def setUp(self):
        self.client = APIClient()
        self.holder = User.objects.create_user(
            wallet_address="0xaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa", role=User.Role.HOLDER
        )

    def test_it_requires_authentication(self):
        self.assertEqual(self.client.get("/api/identities/me/").status_code, 401)

    def test_an_unregistered_user_gets_null_rather_than_404(self):
        """Proves "not registered yet" is a normal state, not an error.

        A 404 would make the frontend's error handling fire and show a failure message, when
        the correct response is the "No identity registered" empty state that invites the
        user to register.
        """
        self.client.force_authenticate(user=self.holder)

        response = self.client.get("/api/identities/me/")

        self.assertEqual(response.status_code, 200)
        self.assertIsNone(response.data["identity"])

    def test_a_registered_user_gets_their_identity(self):
        Identity.objects.create(
            owner=self.holder,
            document_hash=DOCUMENT_HASH,
            ipfs_cid=FAKE_CID,
            document_type="National ID",
            blockchain_tx_hash="0x" + "ab" * 32,
        )
        self.client.force_authenticate(user=self.holder)

        response = self.client.get("/api/identities/me/")

        identity = response.data["identity"]
        self.assertEqual(identity["document_hash"], DOCUMENT_HASH)
        self.assertEqual(identity["ipfs_cid"], FAKE_CID)
        self.assertEqual(identity["wallet_address"], self.holder.wallet_address)

    def test_a_user_only_sees_their_own_identity(self):
        """Proves identities are not leaked between accounts."""
        other = User.objects.create_user(
            wallet_address="0xbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb", role=User.Role.HOLDER
        )
        Identity.objects.create(owner=other, document_hash=DOCUMENT_HASH, ipfs_cid=FAKE_CID)

        self.client.force_authenticate(user=self.holder)
        response = self.client.get("/api/identities/me/")

        self.assertIsNone(response.data["identity"])


@unittest.skipUnless(ganache_is_running(), SKIP_REASON)
class LiveRegistrationTests(TestCase):
    """The full Flow A against a real contract — the Phase 7 gate.

    These tests do what the browser does: send a real registerIdentity transaction from a
    Ganache account, then hand the resulting transaction hash to Django and check that it
    verifies the claim properly.
    """

    @classmethod
    def setUpClass(cls):
        super().setUpClass()

        import json

        artifact = json.loads(ARTIFACT_PATH.read_text(encoding="utf-8"))
        cls.abi = artifact["abi"]
        cls.bytecode = artifact["bytecode"]
        cls.w3 = Web3(Web3.HTTPProvider(GANACHE_URL))
        accounts = cls.w3.eth.accounts
        cls.owner, cls.holder_account, cls.other_account = accounts[0], accounts[6], accounts[7]

    def setUp(self):
        """Deploy a FRESH contract for every test.

        WHY PER TEST, WHEN THE CONTRACT TESTS COULD SHARE ONE?
            Django rolls the database back after each test, but IT CANNOT ROLL BACK THE
            BLOCKCHAIN — a transaction, once mined, is permanent. So a contract shared
            across tests would carry state forward: the second test to register this holder
            would revert with "Identity already registered", failing for a reason that has
            nothing to do with what it is testing.

            This is a genuine difference between testing a database and testing a chain, and
            it is worth being able to explain.
        """
        blockchain.reset_connection()

        factory = self.w3.eth.contract(abi=self.abi, bytecode=self.bytecode)
        receipt = self.w3.eth.wait_for_transaction_receipt(
            factory.constructor().transact({"from": self.owner})
        )
        self.contract = self.w3.eth.contract(address=receipt.contractAddress, abi=self.abi)

        self.override = override_settings(
            CONTRACT_ADDRESS=receipt.contractAddress, BLOCKCHAIN_RPC_URL=GANACHE_URL
        )
        self.override.enable()

        self.client = APIClient()
        self.holder = User.objects.create_user(
            wallet_address=self.holder_account.lower(), role=User.Role.HOLDER
        )
        self.client.force_authenticate(user=self.holder)

    def tearDown(self):
        self.override.disable()
        blockchain.reset_connection()

    def register_on_chain(self, account, document_hash=DOCUMENT_HASH, cid=FAKE_CID):
        """Do what MetaMask does: send the real transaction, and return its hash as 0x text."""
        tx_hash = self.contract.functions.registerIdentity(
            bytes.fromhex(document_hash), cid
        ).transact({"from": account})
        self.w3.eth.wait_for_transaction_receipt(tx_hash)

        # hexbytes v1 returns "0x..." from .hex(); v2 returns bare hex. Normalise so the
        # test works with either version installed.
        return tx_hash.to_0x_hex() if hasattr(tx_hash, "to_0x_hex") else "0x" + tx_hash.hex().removeprefix("0x")

    # -- the happy path -------------------------------------------------------------------

    def test_a_genuine_registration_is_accepted(self):
        """THE PHASE 7 GATE: the full flow works end to end.

        Django verifies the transaction succeeded, was sent by this wallet, and that the
        chain really holds this hash and CID — then saves the record.
        """
        tx_hash = self.register_on_chain(self.holder_account)

        response = self.client.post("/api/identities/register/", {
            "document_hash": DOCUMENT_HASH,
            "ipfs_cid": FAKE_CID,
            "transaction_hash": tx_hash,
            "document_type": "National ID",
        }, format="json")

        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(response.data["document_hash"], DOCUMENT_HASH)
        self.assertTrue(Identity.objects.filter(owner=self.holder).exists())

    def test_registration_is_recorded_in_the_audit_log(self):
        """Proves the activity history the FYP requires is written."""
        tx_hash = self.register_on_chain(self.holder_account)

        self.client.post("/api/identities/register/", {
            "document_hash": DOCUMENT_HASH,
            "ipfs_cid": FAKE_CID,
            "transaction_hash": tx_hash,
        }, format="json")

        log = AuditLog.objects.filter(action=AuditLog.Action.IDENTITY_REGISTERED).first()
        self.assertIsNotNone(log)
        self.assertEqual(log.actor, self.holder)
        self.assertEqual(log.transaction_hash, tx_hash if tx_hash.startswith("0x") else f"0x{tx_hash}")

    # -- the negative cases, which are the point --------------------------------------------

    def test_an_invented_transaction_hash_is_rejected(self):
        """Proves Django does not take the browser's word for it.

        The simplest attack: claim a registration with a transaction hash that does not
        exist. Django looks it up on the chain and finds nothing.
        """
        response = self.client.post("/api/identities/register/", {
            "document_hash": DOCUMENT_HASH,
            "ipfs_cid": FAKE_CID,
            "transaction_hash": "0x" + "ab" * 32,
        }, format="json")

        self.assertEqual(response.status_code, 400)
        self.assertFalse(Identity.objects.filter(owner=self.holder).exists())

    def test_another_wallets_transaction_cannot_be_claimed(self):
        """PROVES YOU CANNOT STEAL SOMEONE ELSE'S REGISTRATION.

        Transactions are public — anyone can read another person's transaction hash off the
        chain. Here a different wallet registers, and our holder submits that transaction as
        their own. Django compares the transaction's sender with the signed-in wallet and
        refuses.
        """
        someone_elses_tx = self.register_on_chain(self.other_account)

        response = self.client.post("/api/identities/register/", {
            "document_hash": DOCUMENT_HASH,
            "ipfs_cid": FAKE_CID,
            "transaction_hash": someone_elses_tx,
        }, format="json")

        self.assertEqual(response.status_code, 400)
        self.assertIn("not sent from your wallet", response.data["message"].lower())
        self.assertFalse(Identity.objects.filter(owner=self.holder).exists())

    def test_a_hash_that_does_not_match_the_chain_is_rejected(self):
        """PROVES THE STRONGEST CHECK: Django reads the resulting state, not just the receipt.

        The transaction is genuine and was sent by this wallet — but the hash submitted is
        not the one anchored on-chain. Recording it would make every future verification
        fail and look like tampering, so it is refused.
        """
        tx_hash = self.register_on_chain(self.holder_account)
        different_hash = ipfs.calculate_sha256(b"a completely different document")

        response = self.client.post("/api/identities/register/", {
            "document_hash": different_hash,
            "ipfs_cid": FAKE_CID,
            "transaction_hash": tx_hash,
        }, format="json")

        self.assertEqual(response.status_code, 400)
        self.assertIn("does not match", response.data["message"].lower())

    def test_a_cid_that_does_not_match_the_chain_is_rejected(self):
        """Proves the storage reference is checked too, not only the hash."""
        tx_hash = self.register_on_chain(self.holder_account)

        response = self.client.post("/api/identities/register/", {
            "document_hash": DOCUMENT_HASH,
            "ipfs_cid": "QmSomeCompletelyDifferentCid000000000",
            "transaction_hash": tx_hash,
        }, format="json")

        self.assertEqual(response.status_code, 400)

    def test_registering_twice_is_refused(self):
        """Proves the anchored hash cannot be replaced later."""
        tx_hash = self.register_on_chain(self.holder_account)
        body = {
            "document_hash": DOCUMENT_HASH,
            "ipfs_cid": FAKE_CID,
            "transaction_hash": tx_hash,
        }

        first = self.client.post("/api/identities/register/", body, format="json")
        second = self.client.post("/api/identities/register/", body, format="json")

        self.assertEqual(first.status_code, 201)
        self.assertEqual(second.status_code, 400)
        self.assertEqual(Identity.objects.filter(owner=self.holder).count(), 1)

    def test_preparing_when_already_registered_on_chain_is_refused(self):
        """Proves the chain is consulted even when our database looks empty.

        A fresh database against an existing chain would otherwise let the user upload a
        document and reach MetaMask, only to have the contract reject the transaction.
        """
        self.register_on_chain(self.holder_account)

        with patch("identities.services.ipfs.upload_file") as mock_upload:
            response = self.client.post("/api/identities/prepare/", {"document": upload()})

        self.assertEqual(response.status_code, 400)
        self.assertIn("already", response.data["message"].lower())
        mock_upload.assert_not_called()
