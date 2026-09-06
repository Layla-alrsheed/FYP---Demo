"""
Phase 8 tests — credential issuance (Flow B).

The signature tests are the point of this file. Phase 7 proved INTEGRITY (a hash detects
change); this phase proves AUTHENTICITY (a signature proves who issued it). The negative
tests show what each check actually prevents.

Live tests deploy their own contract on Ganache and are skipped when it is not running.
"""

import json
import unittest
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from eth_account import Account
from eth_account.messages import encode_defunct
from rest_framework.test import APIClient
from web3 import Web3

from blockchain import services as blockchain
from blockchain.testing import ChainSnapshotMixin, fund_account
from blockchain.tests import ARTIFACT_PATH, GANACHE_URL, ganache_is_running
from credentials.models import Credential
from credentials.services import build_credential_message, verify_credential_signature
from identities.models import Identity
from ipfs import services as ipfs
from verification.models import AuditLog

User = get_user_model()

CREDENTIAL_TYPE = "Student ID"
CREDENTIAL_DATA = {"student_number": "44012345"}
FAKE_CID = "QmPhase8TestCidForCredential123456789"
DOC_HASH = ipfs.calculate_sha256(b"identity document")

SKIP_REASON = f"Ganache is not running at {GANACHE_URL}."


def sign(account, message):
    """Sign text the way MetaMask's personal_sign does."""
    raw = account.sign_message(encode_defunct(text=message)).signature
    return raw.to_0x_hex() if hasattr(raw, "to_0x_hex") else "0x" + raw.hex().removeprefix("0x")


class SignatureTests(TestCase):
    """The authenticity mechanism, on its own.

    These need no blockchain — they are pure cryptography, so they run anywhere.
    """

    def setUp(self):
        self.issuer_account = Account.create()
        self.holder_address = "0xaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"
        self.credential_hash = ipfs.calculate_sha256(b"a credential")
        self.message = build_credential_message(
            self.holder_address, CREDENTIAL_TYPE, self.credential_hash
        )

    def test_a_genuine_signature_recovers_to_the_signer(self):
        """PROVES AUTHENTICITY: the signature identifies who produced it.

        No secret is transmitted — only the signature — yet it is enough to prove which
        private key created it.
        """
        signature = sign(self.issuer_account, self.message)

        recovered = verify_credential_signature(
            signature, self.holder_address, CREDENTIAL_TYPE, self.credential_hash
        )

        self.assertEqual(recovered, self.issuer_account.address.lower())

    def test_a_signature_from_a_different_key_recovers_to_that_key(self):
        """PROVES FORGERY IS DETECTABLE.

        An attacker can produce a perfectly valid signature — but only with their OWN key,
        so it recovers to their address, not the issuer's. Producing one that recovers to
        somebody else's address would require their private key.
        """
        attacker = Account.create()

        recovered = verify_credential_signature(
            sign(attacker, self.message), self.holder_address, CREDENTIAL_TYPE, self.credential_hash
        )

        self.assertEqual(recovered, attacker.address.lower())
        self.assertNotEqual(recovered, self.issuer_account.address.lower())

    def test_the_signature_is_bound_to_the_credential_hash(self):
        """PROVES A SIGNATURE CANNOT BE MOVED TO ANOTHER CREDENTIAL.

        The hash is inside the signed text, so a signature collected for one credential
        recovers to the wrong address when checked against a different one. Without this, a
        single genuine signature could be reused to "authenticate" any forged credential.
        """
        signature = sign(self.issuer_account, self.message)
        other_hash = ipfs.calculate_sha256(b"a different credential")

        recovered = verify_credential_signature(
            signature, self.holder_address, CREDENTIAL_TYPE, other_hash
        )

        self.assertNotEqual(recovered, self.issuer_account.address.lower())

    def test_the_signature_is_bound_to_the_holder(self):
        """Proves a signature for one holder cannot be presented for another."""
        signature = sign(self.issuer_account, self.message)

        recovered = verify_credential_signature(
            signature, "0xbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb",
            CREDENTIAL_TYPE, self.credential_hash,
        )

        self.assertNotEqual(recovered, self.issuer_account.address.lower())

    def test_the_signature_is_bound_to_the_credential_type(self):
        """Proves a Student ID signature cannot be reused as a Degree Certificate."""
        signature = sign(self.issuer_account, self.message)

        recovered = verify_credential_signature(
            signature, self.holder_address, "Degree Certificate", self.credential_hash
        )

        self.assertNotEqual(recovered, self.issuer_account.address.lower())

    def test_rubbish_is_rejected_rather_than_crashing(self):
        """Proves malformed input returns None instead of raising a 500."""
        for bad in ["0x" + "00" * 65, "not-a-signature", ""]:
            self.assertIsNone(
                verify_credential_signature(
                    bad, self.holder_address, CREDENTIAL_TYPE, self.credential_hash
                )
            )

    def test_the_signed_message_can_be_rebuilt_from_stored_fields(self):
        """PROVES VERIFICATION WILL STILL WORK MONTHS LATER.

        Nothing in the message comes from the moment of signing — only the holder, the type
        and the hash, all of which we store. If the message depended on anything transient,
        every credential would become unverifiable the instant it was issued.
        """
        rebuilt = build_credential_message(
            self.holder_address, CREDENTIAL_TYPE, self.credential_hash
        )

        self.assertEqual(rebuilt, self.message)
        self.assertIn(self.credential_hash, rebuilt)
        self.assertIn(self.holder_address, rebuilt)


class IssuancePermissionTests(TestCase):
    """Who may issue."""

    def setUp(self):
        self.client = APIClient()
        self.holder = User.objects.create_user(
            wallet_address="0xaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa", role=User.Role.HOLDER
        )
        self.issuer = User.objects.create_user(
            wallet_address="0xbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb", role=User.Role.ISSUER
        )

        self.body = {
            "holder_address": self.holder.wallet_address,
            "credential_type": CREDENTIAL_TYPE,
            "credential_data": CREDENTIAL_DATA,
        }

    def test_issuing_requires_authentication(self):
        self.assertEqual(
            self.client.post("/api/credentials/prepare/", self.body, format="json").status_code,
            401,
        )

    def test_a_holder_cannot_issue_credentials(self):
        """PROVES ROLE ENFORCEMENT IS ON THE SERVER.

        React never shows a Holder the issuing screen, but that is only convenience — this
        endpoint can be called directly. Without this check anyone could issue themselves a
        credential.
        """
        self.client.force_authenticate(user=self.holder)

        response = self.client.post("/api/credentials/prepare/", self.body, format="json")

        self.assertEqual(response.status_code, 403)

    def test_a_holder_cannot_see_the_holder_list(self):
        """Proves the list of registered holders is not exposed to everyone."""
        self.client.force_authenticate(user=self.holder)

        self.assertEqual(self.client.get("/api/credentials/holders/").status_code, 403)

    @patch("credentials.services.blockchain.is_authorized_issuer", return_value=False)
    def test_an_issuer_not_authorized_on_chain_is_refused(self, mock_authorized):
        """PROVES THE DATABASE ROLE IS NOT ENOUGH.

        This user's Django role is ISSUER, so they pass the permission class — and are still
        refused, because the CONTRACT does not list them. The two layers exist for different
        reasons: if an attacker edited our database to make themselves an issuer, they would
        get this far and no further.
        """
        self.client.force_authenticate(user=self.issuer)

        response = self.client.post("/api/credentials/prepare/", self.body, format="json")

        self.assertEqual(response.status_code, 400)
        self.assertIn("not authorized", response.data["message"].lower())

    @patch("credentials.services.blockchain.is_authorized_issuer", return_value=True)
    @patch("credentials.services.blockchain.is_registered", return_value=False)
    def test_issuing_to_an_unregistered_holder_is_refused(self, mock_registered, mock_authorized):
        """Proves a credential must attach to an existing identity.

        Anchoring one against an unregistered address would leave nothing for verification
        to check it against.
        """
        self.client.force_authenticate(user=self.issuer)

        response = self.client.post("/api/credentials/prepare/", self.body, format="json")

        self.assertEqual(response.status_code, 400)
        self.assertIn("not registered", response.data["message"].lower())

    @patch("credentials.services.blockchain.is_authorized_issuer", return_value=True)
    def test_an_issuer_cannot_issue_to_themselves(self, mock_authorized):
        """Proves the trust triangle is preserved.

        Self-Sovereign Identity separates issuer, holder and verifier. An issuer writing
        their own credentials would collapse that into self-assertion, which proves nothing.
        """
        self.client.force_authenticate(user=self.issuer)

        response = self.client.post("/api/credentials/prepare/", {
            **self.body, "holder_address": self.issuer.wallet_address,
        }, format="json")

        self.assertEqual(response.status_code, 400)


class CredentialListTests(TestCase):
    """Reading credentials back."""

    def setUp(self):
        self.client = APIClient()
        self.holder = User.objects.create_user(
            wallet_address="0xaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa", role=User.Role.HOLDER
        )
        self.other_holder = User.objects.create_user(
            wallet_address="0xcccccccccccccccccccccccccccccccccccccccc", role=User.Role.HOLDER
        )
        self.issuer = User.objects.create_user(
            wallet_address="0xbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb", role=User.Role.ISSUER
        )

        Credential.objects.create(
            holder=self.holder, issuer=self.issuer, credential_type=CREDENTIAL_TYPE,
            credential_data=CREDENTIAL_DATA, credential_hash="a" * 64, ipfs_cid=FAKE_CID,
        )
        Credential.objects.create(
            holder=self.other_holder, issuer=self.issuer, credential_type="Enrollment",
            credential_hash="b" * 64, ipfs_cid=FAKE_CID,
        )

    def test_a_holder_sees_only_their_own_credentials(self):
        """PROVES CREDENTIALS DO NOT LEAK BETWEEN ACCOUNTS.

        The endpoint takes no holder parameter at all — the queryset is filtered by
        request.user — so asking for someone else's is not merely forbidden, it is
        impossible to express.
        """
        self.client.force_authenticate(user=self.holder)

        response = self.client.get("/api/credentials/")

        self.assertEqual(len(response.data["credentials"]), 1)
        self.assertEqual(response.data["credentials"][0]["credential_type"], CREDENTIAL_TYPE)

    def test_an_issuer_sees_everything_they_issued(self):
        self.client.force_authenticate(user=self.issuer)

        response = self.client.get("/api/credentials/issued/")

        self.assertEqual(len(response.data["credentials"]), 2)
        self.assertEqual(response.data["issued_count"], 2)

    def test_a_holder_cannot_see_the_issued_list(self):
        self.client.force_authenticate(user=self.holder)

        self.assertEqual(self.client.get("/api/credentials/issued/").status_code, 403)

    def test_a_holder_with_no_credentials_gets_an_empty_list(self):
        empty_holder = User.objects.create_user(
            wallet_address="0xdddddddddddddddddddddddddddddddddddddddd", role=User.Role.HOLDER
        )
        self.client.force_authenticate(user=empty_holder)

        response = self.client.get("/api/credentials/")

        self.assertEqual(response.data["credentials"], [])


@unittest.skipUnless(ganache_is_running(), SKIP_REASON)
class LiveIssuanceTests(ChainSnapshotMixin, TestCase):
    """Flow B against a real contract — the Phase 8 gate."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()

        artifact = json.loads(ARTIFACT_PATH.read_text(encoding="utf-8"))
        cls.abi = artifact["abi"]
        cls.bytecode = artifact["bytecode"]
        cls.w3 = Web3(Web3.HTTPProvider(GANACHE_URL))

        # The issuer signs, so it needs a key we control — a Ganache account will not hand
        # over its private key. We create one and fund it from Ganache.
        cls.issuer_account = Account.create()
        cls.attacker_account = Account.create()
        cls.owner = cls.w3.eth.accounts[0]
        cls.holder_account = cls.w3.eth.accounts[8]

        # fund_account tops up only when short, and draws from whichever Ganache account
        # has the most. See blockchain/testing.py for why that matters on a chain that
        # cannot be rolled back between tests.
        fund_account(cls.w3, cls.issuer_account.address)

    def setUp(self):
        """A fresh contract per test — the chain cannot be rolled back like the database."""
        super().setUp()          # takes a chain snapshot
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

        # Register the holder and authorize the issuer, on-chain.
        self._send(
            self.contract.functions.registerIdentity(bytes.fromhex(DOC_HASH), FAKE_CID),
            self.holder_account,
        )
        self._send(
            self.contract.functions.addIssuer(self.issuer_account.address), self.owner
        )

        self.holder = User.objects.create_user(
            wallet_address=self.holder_account.lower(), role=User.Role.HOLDER
        )
        Identity.objects.create(
            owner=self.holder, document_hash=DOC_HASH, ipfs_cid=FAKE_CID
        )
        self.issuer = User.objects.create_user(
            wallet_address=self.issuer_account.address.lower(), role=User.Role.ISSUER
        )

        self.client = APIClient()
        self.client.force_authenticate(user=self.issuer)

        self.credential_hash = ipfs.calculate_sha256(b'{"type":"Student ID"}')

    def tearDown(self):
        self.override.disable()
        blockchain.reset_connection()
        super().tearDown()       # reverts the chain, including its clock

    def _send(self, function_call, sender):
        return self.w3.eth.wait_for_transaction_receipt(
            function_call.transact({"from": sender})
        )

    def _send_signed(self, function_call, account):
        """Send a transaction from an account whose key we hold (the issuer)."""
        tx = function_call.build_transaction({
            "from": account.address,
            "nonce": self.w3.eth.get_transaction_count(account.address),
            "gas": 500000,
            "gasPrice": self.w3.eth.gas_price,
        })
        signed = account.sign_transaction(tx)
        raw = signed.raw_transaction
        tx_hash = self.w3.eth.send_raw_transaction(raw)
        self.w3.eth.wait_for_transaction_receipt(tx_hash)
        return tx_hash.to_0x_hex() if hasattr(tx_hash, "to_0x_hex") else "0x" + tx_hash.hex().removeprefix("0x")

    def issue_on_chain(self, account=None, credential_hash=None):
        """Do what MetaMask does: send the real issueCredential transaction."""
        account = account or self.issuer_account
        credential_hash = credential_hash or self.credential_hash

        return self._send_signed(
            self.contract.functions.issueCredential(
                self.holder_account, bytes.fromhex(credential_hash), FAKE_CID
            ),
            account,
        )

    def body(self, **overrides):
        signature = sign(
            self.issuer_account,
            build_credential_message(self.holder.wallet_address, CREDENTIAL_TYPE, self.credential_hash),
        )
        return {
            "holder_address": self.holder.wallet_address,
            "credential_type": CREDENTIAL_TYPE,
            "credential_data": CREDENTIAL_DATA,
            "credential_hash": self.credential_hash,
            "ipfs_cid": FAKE_CID,
            "signature": signature,
            **overrides,
        }

    # -- the happy path ---------------------------------------------------------------------

    def test_a_genuine_issuance_is_accepted(self):
        """THE PHASE 8 GATE: integrity and authenticity both check out, end to end."""
        tx_hash = self.issue_on_chain()

        response = self.client.post(
            "/api/credentials/issue/", self.body(transaction_hash=tx_hash), format="json"
        )

        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(response.data["credential_type"], CREDENTIAL_TYPE)
        self.assertEqual(response.data["holder_address"], self.holder.wallet_address)

        credential = Credential.objects.get()
        self.assertEqual(credential.issuer, self.issuer)
        self.assertEqual(credential.status, Credential.Status.VALID)

    def test_issuance_is_recorded_in_the_audit_log(self):
        tx_hash = self.issue_on_chain()

        self.client.post(
            "/api/credentials/issue/", self.body(transaction_hash=tx_hash), format="json"
        )

        log = AuditLog.objects.filter(action=AuditLog.Action.CREDENTIAL_ISSUED).first()
        self.assertIsNotNone(log)
        self.assertEqual(log.actor, self.issuer)
        self.assertEqual(log.target, self.holder)

    def test_the_holder_can_then_see_the_credential(self):
        """Proves the credential reaches the person it was issued to."""
        tx_hash = self.issue_on_chain()
        self.client.post(
            "/api/credentials/issue/", self.body(transaction_hash=tx_hash), format="json"
        )

        self.client.force_authenticate(user=self.holder)
        response = self.client.get("/api/credentials/")

        self.assertEqual(len(response.data["credentials"]), 1)
        self.assertEqual(response.data["credentials"][0]["issuer_address"], self.issuer.wallet_address)

    # -- the negative cases -------------------------------------------------------------------

    def test_an_unauthorized_issuer_cannot_issue_on_chain(self):
        """PROVES THE CONTRACT REJECTS AN UNAUTHORIZED ISSUER.

        This is the FYP guide's required "unauthorized issuer" test at the chain level. The
        attacker's transaction never succeeds, so there is nothing to report to Django.
        """
        fund_account(self.w3, self.attacker_account.address)

        with self.assertRaises(Exception):
            self.issue_on_chain(account=self.attacker_account)

    def test_a_signature_from_another_wallet_is_rejected(self):
        """PROVES THE AUTHENTICITY CHECK BLOCKS A FORGED CREDENTIAL.

        The transaction is genuine and sent by the real issuer, but the SIGNATURE was made
        with a different key. Without this check, an attacker who persuaded an issuer to send
        a transaction could attach their own signature to it.
        """
        tx_hash = self.issue_on_chain()
        forged = sign(
            self.attacker_account,
            build_credential_message(self.holder.wallet_address, CREDENTIAL_TYPE, self.credential_hash),
        )

        response = self.client.post(
            "/api/credentials/issue/",
            self.body(transaction_hash=tx_hash, signature=forged),
            format="json",
        )

        self.assertEqual(response.status_code, 400)
        self.assertIn("signature", response.data["message"].lower())
        self.assertEqual(Credential.objects.count(), 0)

    def test_a_hash_that_does_not_match_the_chain_is_rejected(self):
        """Proves the anchored hash is checked, not just accepted from the browser."""
        tx_hash = self.issue_on_chain()
        different_hash = ipfs.calculate_sha256(b"an entirely different credential")

        response = self.client.post("/api/credentials/issue/", self.body(
            transaction_hash=tx_hash,
            credential_hash=different_hash,
            signature=sign(self.issuer_account, build_credential_message(
                self.holder.wallet_address, CREDENTIAL_TYPE, different_hash)),
        ), format="json")

        self.assertEqual(response.status_code, 400)
        self.assertIn("does not match", response.data["message"].lower())

    def test_an_invented_transaction_hash_is_rejected(self):
        response = self.client.post(
            "/api/credentials/issue/",
            self.body(transaction_hash="0x" + "ab" * 32),
            format="json",
        )

        self.assertEqual(response.status_code, 400)
        self.assertEqual(Credential.objects.count(), 0)

    def test_a_transaction_that_is_not_an_issuance_is_rejected(self):
        """PROVES THE CONTRACT'S OWN EVENT IS WHAT WE TRUST.

        Here a real, successful transaction is submitted — sent by this very issuer — but it
        registered an identity, it did not issue a credential. Django looks for the
        CredentialIssued event the contract emits and finds none, so it refuses. An event is
        written by the CONTRACT, which is exactly why it can be trusted when the browser
        cannot.

        Note the transaction must come from the ISSUER's own wallet, otherwise the earlier
        "not sent from your wallet" check fires first and this check is never reached.
        """
        tx_hash = self._send_signed(
            self.contract.functions.registerIdentity(bytes.fromhex(DOC_HASH), FAKE_CID),
            self.issuer_account,
        )

        response = self.client.post(
            "/api/credentials/issue/", self.body(transaction_hash=tx_hash), format="json"
        )

        self.assertEqual(response.status_code, 400)
        self.assertIn("did not issue a credential", response.data["message"].lower())

    def test_the_holder_list_only_includes_registered_holders(self):
        """Proves the issuer's dropdown cannot offer someone with no identity."""
        User.objects.create_user(
            wallet_address="0xeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeee", role=User.Role.HOLDER
        )

        response = self.client.get("/api/credentials/holders/")

        addresses = [h["wallet_address"] for h in response.data["holders"]]
        self.assertIn(self.holder.wallet_address, addresses)
        self.assertNotIn("0xeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeee", addresses)
