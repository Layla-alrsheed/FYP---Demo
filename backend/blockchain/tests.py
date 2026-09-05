"""
Phase 5 tests — Django reading the smart contract.

TWO KINDS OF TEST LIVE HERE
    1. Tests that need NO blockchain. The hex/bytes conversions and address handling are
       pure functions, so they always run — including on a machine with no Ganache.
    2. Tests that talk to a REAL contract on Ganache. These are skipped, not failed, when
       Ganache is not running, because "the examiner did not start Ganache" is not a bug in
       our code. The skip message says exactly what to do.

WHY DO THE LIVE TESTS DEPLOY THEIR OWN CONTRACT?
    So they never depend on whatever happens to be in .env, and never disturb the demo
    deployment. Each test class deploys a fresh contract, points the service at it with
    override_settings, and works from a clean slate.
"""

import json
import unittest
from pathlib import Path

from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from rest_framework.test import APIClient
from web3 import Web3

from blockchain import services
from blockchain.exceptions import BlockchainUnavailable, ContractNotConfigured

User = get_user_model()

ARTIFACT_PATH = (
    Path(__file__).resolve().parent.parent.parent / "blockchain" / "build" / "IdentityManagement.json"
)
GANACHE_URL = "http://127.0.0.1:7545"

DOC_HASH_HEX = "8f3a" + "0" * 56 + "92bc"      # a realistic-looking 64-char SHA-256 string
CRED_HASH_HEX = "a1b2" + "0" * 56 + "c3d4"
IPFS_CID = "QmTestCidForPhase5Testing123456789"
ONE_DAY = 24 * 60 * 60


def ganache_is_running():
    """Used to decide whether to skip the live tests."""
    try:
        return Web3(Web3.HTTPProvider(GANACHE_URL, request_kwargs={"timeout": 3})).is_connected()
    except Exception:
        return False


SKIP_REASON = (
    f"Ganache is not running at {GANACHE_URL}. "
    "Open the Ganache app, click QUICKSTART, and run the tests again."
)


class ConversionTests(TestCase):
    """The translation between Django's types and the contract's types.

    These matter more than they look. Django stores a SHA-256 as a 64-character hex STRING;
    the contract stores it as 32 raw BYTES. Get the conversion wrong and a perfectly valid
    document would fail verification — the worst kind of bug, because it looks like tampering.
    """

    def test_a_sha256_hex_string_converts_to_32_bytes(self):
        result = services.to_bytes32(DOC_HASH_HEX)

        self.assertIsInstance(result, bytes)
        # 256 bits = 32 bytes. This is the length the contract's bytes32 type requires.
        self.assertEqual(len(result), 32)

    def test_the_0x_prefix_is_accepted_and_ignored(self):
        """Proves both spellings produce identical bytes.

        Some tools write hashes with an "0x" prefix and some without. If the two produced
        different bytes, verification would fail depending on where the hash came from.
        """
        self.assertEqual(services.to_bytes32(DOC_HASH_HEX), services.to_bytes32("0x" + DOC_HASH_HEX))

    def test_conversion_round_trips_exactly(self):
        """Proves nothing is lost going to the contract and back.

        This is the property the whole integrity mechanism depends on.
        """
        self.assertEqual(services.from_bytes32(services.to_bytes32(DOC_HASH_HEX)), DOC_HASH_HEX)

    def test_a_wrong_length_hash_is_rejected(self):
        """Proves a malformed hash fails loudly here, not mysteriously inside web3."""
        for bad_hash in ["abc123", "", "f" * 63, "f" * 65]:
            with self.assertRaises(ValueError, msg=f"accepted bad hash: {bad_hash!r}"):
                services.to_bytes32(bad_hash)

    def test_a_lowercase_address_is_converted_to_checksum_form(self):
        """Proves the boundary conversion works.

        We store addresses lowercase so one wallet is always one account; web3.py requires
        the mixed-case EIP-55 form, where the capitalisation itself is a checksum. This
        function is the single place that translates.
        """
        lowercase = "0x70997970c51812dc3a010c7d01b50e0d17dc79c8"

        checksummed = services.to_address(lowercase)

        self.assertEqual(checksummed.lower(), lowercase)
        self.assertNotEqual(checksummed, lowercase)   # capitalisation really was added


class ConfigurationTests(TestCase):
    """Proves misconfiguration produces a clear message rather than a confusing crash."""

    def setUp(self):
        services.reset_connection()

    def tearDown(self):
        services.reset_connection()

    @override_settings(CONTRACT_ADDRESS="")
    def test_a_missing_contract_address_is_reported_clearly(self):
        with self.assertRaises(ContractNotConfigured) as context:
            services.get_contract()

        # The message must be readable by a person, not a stack trace.
        self.assertIn("not been deployed", context.exception.message)

    @override_settings(BLOCKCHAIN_RPC_URL="http://127.0.0.1:59999")
    def test_an_unreachable_node_is_reported_clearly(self):
        """Proves a dead RPC endpoint gives a message that says what to do about it."""
        with self.assertRaises(BlockchainUnavailable) as context:
            services.get_web3()

        self.assertIn("Ganache", context.exception.message)

    @override_settings(BLOCKCHAIN_RPC_URL="http://127.0.0.1:59999")
    def test_status_reports_problems_instead_of_raising(self):
        """Proves the status check still answers when the chain is down.

        A status endpoint that crashed whenever there was a problem would be useless — the
        problem is precisely what it exists to report.
        """
        status = services.get_network_status()

        self.assertFalse(status["connected"])
        self.assertIsNotNone(status["error"])


@unittest.skipUnless(ganache_is_running(), SKIP_REASON)
class LiveContractTests(TestCase):
    """Django reading a real contract on a real chain — the Phase 5 gate."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()

        artifact = json.loads(ARTIFACT_PATH.read_text(encoding="utf-8"))
        cls.w3 = Web3(Web3.HTTPProvider(GANACHE_URL))
        accounts = cls.w3.eth.accounts
        cls.owner, cls.holder, cls.issuer, cls.verifier, cls.stranger = accounts[:5]

        # Deploy a contract dedicated to these tests, so nothing here can disturb the
        # deployment the running application uses.
        factory = cls.w3.eth.contract(abi=artifact["abi"], bytecode=artifact["bytecode"])
        receipt = cls.w3.eth.wait_for_transaction_receipt(
            factory.constructor().transact({"from": cls.owner})
        )
        cls.contract_address = receipt.contractAddress
        cls.contract = cls.w3.eth.contract(address=cls.contract_address, abi=artifact["abi"])

        # Populate it with the state the tests read back.
        cls._send(cls.contract.functions.registerIdentity(
            bytes.fromhex(DOC_HASH_HEX), IPFS_CID), cls.holder)
        cls._send(cls.contract.functions.addIssuer(cls.issuer), cls.owner)
        cls._send(cls.contract.functions.issueCredential(
            cls.holder, bytes.fromhex(CRED_HASH_HEX), IPFS_CID), cls.issuer)
        cls.grant_receipt = cls._send(
            cls.contract.functions.grantAccess(cls.verifier, ONE_DAY), cls.holder)

    @classmethod
    def _send(cls, function_call, sender):
        tx_hash = function_call.transact({"from": sender})
        return cls.w3.eth.wait_for_transaction_receipt(tx_hash)

    def setUp(self):
        # Point the service at OUR contract instead of the one in .env, and clear the cached
        # connection so the override actually takes effect.
        services.reset_connection()
        self.settings_override = override_settings(
            CONTRACT_ADDRESS=self.contract_address, BLOCKCHAIN_RPC_URL=GANACHE_URL
        )
        self.settings_override.enable()

    def tearDown(self):
        self.settings_override.disable()
        services.reset_connection()

    # -- connection ---------------------------------------------------------------------

    def test_django_can_connect_to_the_chain(self):
        """THE FIRST HALF OF THE PHASE 5 GATE: Django reaches the network."""
        w3 = services.get_web3()

        self.assertTrue(w3.is_connected())
        self.assertEqual(w3.eth.chain_id, 1337)

    def test_django_can_load_the_deployed_contract(self):
        """Proves the ABI written by compile.py matches the deployed bytecode.

        If the ABI were stale, this call would fail or return nonsense — which is exactly
        why compile.py writes the ABI automatically instead of relying on a manual copy.
        """
        self.assertEqual(services.get_contract_owner(), self.owner)

    def test_a_missing_contract_is_detected(self):
        """Proves the most common failure in this project is caught with a useful message.

        Ganache's Quickstart wipes deployed contracts, leaving .env pointing at an address
        with no code. Without this check, every call would fail in a baffling way.
        """
        empty_address = "0x000000000000000000000000000000000000dEaD"

        with override_settings(CONTRACT_ADDRESS=empty_address):
            services.reset_connection()
            with self.assertRaises(ContractNotConfigured) as context:
                services.get_contract()

        self.assertIn("deployed again", context.exception.message)

    # -- reading identities ---------------------------------------------------------------

    def test_django_reads_a_registered_identity(self):
        """THE SECOND HALF OF THE GATE: Django reads real contract state."""
        identity = services.get_identity(self.holder)

        self.assertIsNotNone(identity)
        # The hash comes back as the same hex string Django stores — proving the bytes32
        # conversion is correct in both directions against a real contract.
        self.assertEqual(identity["document_hash"], DOC_HASH_HEX)
        self.assertEqual(identity["ipfs_cid"], IPFS_CID)
        self.assertGreater(identity["registered_at"], 0)

    def test_an_unregistered_wallet_returns_none(self):
        """Proves "not registered" is reported as None, not as a struct full of zeros."""
        self.assertIsNone(services.get_identity(self.stranger))
        self.assertFalse(services.is_registered(self.stranger))

    def test_is_registered_is_true_for_a_registered_holder(self):
        self.assertTrue(services.is_registered(self.holder))

    def test_a_lowercase_address_works(self):
        """Proves callers can pass the lowercase form Django stores.

        Every wallet address in our database is lowercase. If the service demanded
        checksummed input, every caller would have to convert first and one would forget.
        """
        self.assertTrue(services.is_registered(self.holder.lower()))

    # -- reading issuers -------------------------------------------------------------------

    def test_django_reads_issuer_authorization_from_the_contract(self):
        """Proves authority is read from the chain, not from our database.

        A user row saying role=ISSUER is only our application's opinion. This is the answer
        that decides whether an issuance transaction will actually succeed.
        """
        self.assertTrue(services.is_authorized_issuer(self.issuer))
        self.assertFalse(services.is_authorized_issuer(self.stranger))

    # -- reading credentials ---------------------------------------------------------------

    def test_django_reads_an_anchored_credential(self):
        """Proves Django can retrieve the trusted hash it will compare against in Phase 10."""
        credential = services.get_credential(self.holder, 0)

        self.assertEqual(credential["credential_hash"], CRED_HASH_HEX)
        self.assertEqual(credential["ipfs_cid"], IPFS_CID)
        self.assertEqual(credential["issuer"], self.issuer.lower())
        self.assertFalse(credential["revoked"])

    def test_a_credential_that_does_not_exist_returns_none(self):
        """Proves a missing credential is a normal "not found", not a 500 error.

        The contract reverts on an out-of-range index; the service turns that into None.
        """
        self.assertIsNone(services.get_credential(self.holder, 99))

    def test_get_credentials_returns_the_whole_list_with_ids(self):
        credentials = services.get_credentials(self.holder)

        self.assertEqual(len(credentials), 1)
        self.assertEqual(credentials[0]["credential_id"], 0)

    def test_a_holder_with_no_credentials_returns_an_empty_list(self):
        self.assertEqual(services.get_credentials(self.stranger), [])

    # -- reading access control ------------------------------------------------------------

    def test_django_checks_access_on_the_chain(self):
        """THE THIRD PART OF THE GATE, and the check Phase 10 depends on entirely."""
        self.assertTrue(services.has_access(self.holder, self.verifier))

    def test_a_verifier_without_a_grant_has_no_access(self):
        """Proves the system is closed by default — silence means no."""
        self.assertFalse(services.has_access(self.holder, self.stranger))

    def test_access_expiry_is_readable(self):
        expiry = services.get_access_expiry(self.holder, self.verifier)

        self.assertGreater(expiry, 0)
        self.assertEqual(services.get_access_expiry(self.holder, self.stranger), 0)

    def test_revoking_on_chain_immediately_changes_what_django_sees(self):
        """Proves Django reads LIVE state, not a cached snapshot.

        This is the Phase 11 behaviour in miniature: the holder revokes, and the very next
        thing Django reads reflects it. If the service cached results, a revoked verifier
        could keep verifying — a serious security failure.
        """
        self._send(self.contract.functions.grantAccess(self.stranger, ONE_DAY), self.holder)
        self.assertTrue(services.has_access(self.holder, self.stranger))

        self._send(self.contract.functions.revokeAccess(self.stranger), self.holder)

        self.assertFalse(services.has_access(self.holder, self.stranger))

    # -- transaction receipts ---------------------------------------------------------------

    def test_django_can_verify_a_transaction_actually_succeeded(self):
        """Proves Django checks the chain instead of trusting the browser.

        The frontend tells Django "here is the transaction hash, please save it". But a
        browser can be manipulated, so before recording anything Django looks the transaction
        up itself and confirms it was mined and succeeded.
        """
        tx_hash = self.grant_receipt.transactionHash.hex()

        receipt = services.get_transaction_receipt(tx_hash)

        self.assertTrue(receipt["successful"])
        self.assertEqual(receipt["status"], 1)
        self.assertEqual(receipt["from_address"], self.holder.lower())
        self.assertGreater(receipt["gas_used"], 0)

    def test_an_unknown_transaction_hash_is_rejected(self):
        """Proves an invented hash cannot be passed off as a real transaction."""
        from blockchain.exceptions import TransactionNotFound

        with self.assertRaises(TransactionNotFound):
            services.get_transaction_receipt("0x" + "ab" * 32)

    # -- status ------------------------------------------------------------------------------

    def test_status_reports_a_healthy_connection(self):
        status = services.get_network_status()

        self.assertTrue(status["connected"])
        self.assertTrue(status["contract_deployed"])
        self.assertEqual(status["chain_id"], 1337)
        self.assertIsNone(status["error"])


class StatusEndpointTests(TestCase):
    """The HTTP layer over the status service."""

    def setUp(self):
        self.client = APIClient()
        self.user = User.objects.create_user(
            wallet_address="0x1111111111111111111111111111111111111111",
            role=User.Role.HOLDER,
        )

    def test_the_status_endpoint_requires_authentication(self):
        """Proves network details are not exposed to anonymous callers."""
        self.assertEqual(self.client.get("/api/blockchain/status/").status_code, 401)

    def test_an_authenticated_user_gets_the_status(self):
        self.client.force_authenticate(user=self.user)

        response = self.client.get("/api/blockchain/status/")

        self.assertEqual(response.status_code, 200)
        for field in ["connected", "rpc_url", "contract_address", "contract_deployed"]:
            self.assertIn(field, response.data)

    @override_settings(BLOCKCHAIN_RPC_URL="http://127.0.0.1:59999")
    def test_the_endpoint_returns_200_even_when_the_chain_is_down(self):
        """Proves an outage is reported as data, not as a broken API.

        Returning 500 would make the frontend show a generic error, when what the user
        actually needs to be told is that Ganache is not running.
        """
        services.reset_connection()
        self.client.force_authenticate(user=self.user)

        response = self.client.get("/api/blockchain/status/")

        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.data["connected"])
        self.assertIsNotNone(response.data["error"])
        services.reset_connection()
