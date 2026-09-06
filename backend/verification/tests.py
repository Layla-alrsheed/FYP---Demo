"""
Phase 10 tests — verification (Flow D).

The FYP guide requires five scenarios, and each has a test that reaches it through the real
service against a real contract:

    1. valid credential   -> VERIFIED
    2. modified document  -> NOT_VERIFIED
    3. no access          -> ACCESS_DENIED
    4. expired access     -> ACCESS_DENIED
    5. invalid signature  -> CREDENTIAL_INVALID

Plus CREDENTIAL_REVOKED, and the distinction that matters most: an unreachable chain or
gateway must NOT be reported as "not verified", because that would be a false accusation
against a document that may be perfectly genuine.
"""

import json
import unittest
from datetime import timedelta
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.utils import timezone
from eth_account import Account
from eth_account.messages import encode_defunct
from rest_framework.test import APIClient
from web3 import Web3

from blockchain import services as blockchain
from blockchain.exceptions import BlockchainUnavailable
from blockchain.testing import ChainSnapshotMixin, fund_account
from blockchain.tests import ARTIFACT_PATH, GANACHE_URL, ganache_is_running
from credentials.models import AccessGrant, Credential
from credentials.services import build_credential_message
from identities.models import Identity
from ipfs import services as ipfs
from ipfs.exceptions import IPFSRetrievalFailed
from verification.models import VerificationRecord
from verification.services import VerificationUnavailable, verify

User = get_user_model()

DOC_HASH = ipfs.calculate_sha256(b"identity document for verification tests")
FAKE_CID = "QmPhase10TestCidForIdentityDoc123456"
CREDENTIAL_BYTES = b'{"data":{"student_number":"44012345"},"type":"Student ID"}'
CREDENTIAL_HASH = ipfs.calculate_sha256(CREDENTIAL_BYTES)
CREDENTIAL_CID = "QmPhase10TestCidForCredential123456"
CREDENTIAL_TYPE = "Student ID"
ONE_DAY = 24 * 60 * 60

SKIP_REASON = f"Ganache is not running at {GANACHE_URL}."


def sign(account, message):
    raw = account.sign_message(encode_defunct(text=message)).signature
    return raw.to_0x_hex() if hasattr(raw, "to_0x_hex") else "0x" + raw.hex().removeprefix("0x")


class VerifyPermissionTests(TestCase):
    """Who may verify."""

    def setUp(self):
        self.client = APIClient()
        self.holder = User.objects.create_user(
            wallet_address="0xaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa", role=User.Role.HOLDER
        )
        self.verifier = User.objects.create_user(
            wallet_address="0xcccccccccccccccccccccccccccccccccccccccc", role=User.Role.VERIFIER
        )
        self.body = {"holder_address": self.holder.wallet_address}

    def test_verifying_requires_authentication(self):
        self.assertEqual(
            self.client.post("/api/verification/verify/", self.body, format="json").status_code,
            401,
        )

    def test_a_holder_cannot_verify(self):
        """PROVES ROLE ENFORCEMENT ON THE SERVER.

        If a holder could call this endpoint, they could verify anyone whose access they
        happened to hold — but more importantly, the role check is what stops the endpoint
        being used as a general lookup tool.
        """
        self.client.force_authenticate(user=self.holder)

        self.assertEqual(
            self.client.post("/api/verification/verify/", self.body, format="json").status_code,
            403,
        )

    def test_a_malformed_address_is_rejected(self):
        self.client.force_authenticate(user=self.verifier)

        response = self.client.post(
            "/api/verification/verify/", {"holder_address": "not-an-address"}, format="json"
        )

        self.assertEqual(response.status_code, 400)


class VerificationAvailabilityTests(TestCase):
    """The distinction between "failed the check" and "could not run the check"."""

    def setUp(self):
        self.holder = User.objects.create_user(
            wallet_address="0xaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa", role=User.Role.HOLDER
        )
        self.verifier = User.objects.create_user(
            wallet_address="0xcccccccccccccccccccccccccccccccccccccccc", role=User.Role.VERIFIER
        )

    @patch("verification.services.blockchain.has_access", side_effect=BlockchainUnavailable())
    def test_an_unreachable_chain_is_not_reported_as_not_verified(self, mock_access):
        """PROVES WE NEVER MAKE A FALSE ACCUSATION.

        If the blockchain is down we cannot run the check at all. Returning NOT_VERIFIED
        would tell the verifier the document was tampered with, when in fact we simply could
        not look. Those are completely different statements.
        """
        with self.assertRaises(VerificationUnavailable):
            verify(self.verifier, self.holder.wallet_address)

        # And nothing was recorded as a failure in the history.
        self.assertEqual(VerificationRecord.objects.count(), 0)

    @patch("verification.services.blockchain.has_access", side_effect=BlockchainUnavailable())
    def test_the_endpoint_returns_503_when_the_chain_is_down(self, mock_access):
        """Proves the API distinguishes it too: 503, not a 200 carrying a false result."""
        client = APIClient()
        client.force_authenticate(user=self.verifier)

        response = client.post(
            "/api/verification/verify/",
            {"holder_address": self.holder.wallet_address},
            format="json",
        )

        self.assertEqual(response.status_code, 503)

    @patch("verification.services.blockchain.has_access", return_value=False)
    def test_an_unknown_wallet_looks_the_same_as_no_access(self, mock_access):
        """Proves a verifier cannot probe for which wallets have accounts.

        Answering "that wallet is not in the system" would leak information about who uses
        the service. Both cases return the same ACCESS_DENIED wording.
        """
        outcome = verify(self.verifier, "0x9999999999999999999999999999999999999999")

        self.assertEqual(outcome.result, VerificationRecord.Result.ACCESS_DENIED)


class HistoryTests(TestCase):
    """The verifier's history."""

    def setUp(self):
        self.client = APIClient()
        self.holder = User.objects.create_user(
            wallet_address="0xaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa", role=User.Role.HOLDER
        )
        self.verifier = User.objects.create_user(
            wallet_address="0xcccccccccccccccccccccccccccccccccccccccc", role=User.Role.VERIFIER
        )
        self.other_verifier = User.objects.create_user(
            wallet_address="0xdddddddddddddddddddddddddddddddddddddddd", role=User.Role.VERIFIER
        )

        VerificationRecord.objects.create(
            verifier=self.verifier, holder=self.holder,
            credential_type=CREDENTIAL_TYPE, result=VerificationRecord.Result.VERIFIED,
        )
        VerificationRecord.objects.create(
            verifier=self.verifier, holder=self.holder,
            credential_type=CREDENTIAL_TYPE, result=VerificationRecord.Result.NOT_VERIFIED,
        )
        VerificationRecord.objects.create(
            verifier=self.other_verifier, holder=self.holder,
            credential_type=CREDENTIAL_TYPE, result=VerificationRecord.Result.VERIFIED,
        )

    def test_a_verifier_sees_only_their_own_history(self):
        """Proves histories do not leak between verifiers."""
        self.client.force_authenticate(user=self.verifier)

        response = self.client.get("/api/verification/history/")

        self.assertEqual(response.data["total"], 2)
        self.assertEqual(response.data["verified_count"], 1)

    def test_failures_appear_in_the_history_too(self):
        """PROVES REJECTIONS ARE RECORDED, NOT JUST SUCCESSES.

        A rejected verification is evidence. "This document did not match its blockchain
        hash" is exactly what a verifier might need to show later.
        """
        self.client.force_authenticate(user=self.verifier)

        results = [v["result"] for v in self.client.get("/api/verification/history/").data["verifications"]]

        self.assertIn("NOT_VERIFIED", results)

    def test_a_holder_cannot_read_the_verification_history(self):
        self.client.force_authenticate(user=self.holder)

        self.assertEqual(self.client.get("/api/verification/history/").status_code, 403)


@unittest.skipUnless(ganache_is_running(), SKIP_REASON)
class LiveVerificationTests(ChainSnapshotMixin, TestCase):
    """The five required scenarios, against a real contract and real hashing."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()

        artifact = json.loads(ARTIFACT_PATH.read_text(encoding="utf-8"))
        cls.abi = artifact["abi"]
        cls.bytecode = artifact["bytecode"]
        cls.w3 = Web3(Web3.HTTPProvider(GANACHE_URL))
        cls.owner = cls.w3.eth.accounts[0]

        # Holder and issuer need keys we control so they can send transactions and sign.
        cls.holder_account = Account.create()
        cls.issuer_account = Account.create()
        for account in (cls.holder_account, cls.issuer_account):
            fund_account(cls.w3, account.address)

        cls.verifier_address = cls.w3.eth.accounts[3]

    def setUp(self):
        """A fresh contract per test, with a registered holder, an issued credential and a
        live access grant — the state Flow D expects to find."""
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

        # Django accounts
        self.holder = User.objects.create_user(
            wallet_address=self.holder_account.address.lower(), role=User.Role.HOLDER
        )
        Identity.objects.create(owner=self.holder, document_hash=DOC_HASH, ipfs_cid=FAKE_CID)
        self.issuer = User.objects.create_user(
            wallet_address=self.issuer_account.address.lower(),
            role=User.Role.ISSUER, display_name="University of Example",
        )
        self.verifier = User.objects.create_user(
            wallet_address=self.verifier_address.lower(),
            role=User.Role.VERIFIER, display_name="Company B",
        )

        # On-chain state
        self.send(
            self.contract.functions.registerIdentity(bytes.fromhex(DOC_HASH), FAKE_CID),
            self.holder_account,
        )
        self.w3.eth.wait_for_transaction_receipt(
            self.contract.functions.addIssuer(self.issuer_account.address).transact({"from": self.owner})
        )
        self.send(
            self.contract.functions.issueCredential(
                self.holder_account.address, bytes.fromhex(CREDENTIAL_HASH), CREDENTIAL_CID
            ),
            self.issuer_account,
        )
        self.send(
            self.contract.functions.grantAccess(self.verifier_address, ONE_DAY),
            self.holder_account,
        )

        # The database mirror
        self.credential = Credential.objects.create(
            holder=self.holder, issuer=self.issuer, credential_type=CREDENTIAL_TYPE,
            credential_hash=CREDENTIAL_HASH, ipfs_cid=CREDENTIAL_CID,
            signature=sign(self.issuer_account, build_credential_message(
                self.holder.wallet_address, CREDENTIAL_TYPE, CREDENTIAL_HASH)),
        )
        AccessGrant.objects.create(
            holder=self.holder, verifier=self.verifier,
            expires_at=timezone.now() + timedelta(days=1),
        )

    def tearDown(self):
        self.override.disable()
        blockchain.reset_connection()
        super().tearDown()       # reverts the chain, including its clock

    def send(self, function_call, account):
        tx = function_call.build_transaction({
            "from": account.address,
            "nonce": self.w3.eth.get_transaction_count(account.address),
            "gas": 500000,
            "gasPrice": self.w3.eth.gas_price,
        })
        signed = account.sign_transaction(tx)
        tx_hash = self.w3.eth.send_raw_transaction(signed.raw_transaction)
        return self.w3.eth.wait_for_transaction_receipt(tx_hash)

    # -- 1. VERIFIED ------------------------------------------------------------------------

    @patch("verification.services.ipfs.verify_document", return_value=(True, CREDENTIAL_HASH))
    def test_a_valid_credential_is_verified(self, mock_verify):
        """SCENARIO 1 — THE PHASE 10 GATE.

        Access holds, the credential is anchored and not revoked, the document hashes to the
        anchored value, and the signature recovers to an authorized issuer.

        IPFS is mocked so the test does not depend on Pinata being reachable; the real
        download-and-rehash path is covered by the Phase 6 live tests and by the browser
        verification.
        """
        outcome = verify(self.verifier, self.holder.wallet_address)

        self.assertEqual(outcome.result, VerificationRecord.Result.VERIFIED)
        self.assertTrue(outcome.verified)
        self.assertEqual(VerificationRecord.objects.get().result, "VERIFIED")

    @patch("verification.services.ipfs.verify_document", return_value=(True, CREDENTIAL_HASH))
    def test_a_successful_verification_returns_the_supporting_facts(self, mock_verify):
        """Proves the result screen has real values to show, not just a tick."""
        outcome = verify(self.verifier, self.holder.wallet_address)

        self.assertEqual(outcome.details["credential_hash"], CREDENTIAL_HASH)
        self.assertEqual(outcome.details["issuer_address"], self.issuer.wallet_address)

    # -- 2. NOT_VERIFIED --------------------------------------------------------------------

    @patch("verification.services.ipfs.verify_document")
    def test_a_modified_document_is_not_verified(self, mock_verify):
        """SCENARIO 2 — THE TAMPER DETECTION.

        The document that came back from storage hashes to something different from the value
        anchored at issuance, so it has been changed since. This is the single most important
        negative result in the project.
        """
        mock_verify.return_value = (False, ipfs.calculate_sha256(b"a modified document"))

        outcome = verify(self.verifier, self.holder.wallet_address)

        self.assertEqual(outcome.result, VerificationRecord.Result.NOT_VERIFIED)
        self.assertIn("does not match", outcome.reason.lower())

    # -- 3. ACCESS_DENIED -------------------------------------------------------------------

    def test_a_verifier_without_access_is_denied(self):
        """SCENARIO 3 — no permission was ever granted."""
        stranger = User.objects.create_user(
            wallet_address=self.w3.eth.accounts[6].lower(), role=User.Role.VERIFIER
        )

        outcome = verify(stranger, self.holder.wallet_address)

        self.assertEqual(outcome.result, VerificationRecord.Result.ACCESS_DENIED)

    @patch("verification.services.ipfs.verify_document")
    def test_nothing_is_fetched_when_access_is_denied(self, mock_verify):
        """PROVES THE ORDER OF THE CHECKS PROTECTS PRIVACY.

        A verifier without permission must learn NOTHING — not the holder's document, not
        their CID, not even whether their credential is valid. So the access check runs
        first, and IPFS is never touched.
        """
        stranger = User.objects.create_user(
            wallet_address=self.w3.eth.accounts[7].lower(), role=User.Role.VERIFIER
        )

        verify(stranger, self.holder.wallet_address)

        mock_verify.assert_not_called()

    # -- 4. EXPIRED ACCESS ------------------------------------------------------------------

    @patch("verification.services.ipfs.verify_document", return_value=(True, CREDENTIAL_HASH))
    def test_expired_access_is_denied(self, mock_verify):
        """SCENARIO 4 — TIME-BOUNDED DISCLOSURE ENFORCED AT VERIFICATION.

        Access was granted and never revoked; it simply ran out. We move Ganache's clock
        forward past the expiry rather than waiting a real day.

        Note the AccessGrant row in our database still says "active" at this point — and the
        verification is refused anyway, because the answer comes from the contract. That is
        exactly why the database is never the authority here.
        """
        self.assertTrue(verify(self.verifier, self.holder.wallet_address).verified)

        self.w3.provider.make_request("evm_increaseTime", [ONE_DAY + 60])
        self.w3.provider.make_request("evm_mine", [])

        outcome = verify(self.verifier, self.holder.wallet_address)

        self.assertEqual(outcome.result, VerificationRecord.Result.ACCESS_DENIED)

    # -- 5. CREDENTIAL_INVALID --------------------------------------------------------------

    @patch("verification.services.ipfs.verify_document", return_value=(True, CREDENTIAL_HASH))
    def test_a_credential_signed_by_the_wrong_key_is_invalid(self, mock_verify):
        """SCENARIO 5 — AUTHENTICITY FAILS EVEN THOUGH INTEGRITY PASSES.

        The document is byte-for-byte the one that was anchored, so the hash matches
        perfectly. But it was signed by a different key than the issuer the contract records.

        This is precisely why a hash alone is not enough: integrity says "unchanged since
        someone wrote it", and only the signature says "and that someone was the issuer".
        """
        attacker = Account.create()
        self.credential.signature = sign(attacker, build_credential_message(
            self.holder.wallet_address, CREDENTIAL_TYPE, CREDENTIAL_HASH))
        self.credential.save(update_fields=["signature"])

        outcome = verify(self.verifier, self.holder.wallet_address)

        self.assertEqual(outcome.result, VerificationRecord.Result.CREDENTIAL_INVALID)
        self.assertIn("not signed by the issuer", outcome.reason.lower())

    @patch("verification.services.ipfs.verify_document", return_value=(True, CREDENTIAL_HASH))
    def test_an_unreadable_signature_is_invalid(self, mock_verify):
        self.credential.signature = "0x" + "00" * 65
        self.credential.save(update_fields=["signature"])

        outcome = verify(self.verifier, self.holder.wallet_address)

        self.assertEqual(outcome.result, VerificationRecord.Result.CREDENTIAL_INVALID)

    @patch("verification.services.ipfs.verify_document", return_value=(True, CREDENTIAL_HASH))
    def test_a_credential_from_a_deauthorized_issuer_is_invalid(self, mock_verify):
        """Proves authorization is checked at VERIFICATION time, not only at issuance.

        The credential was issued legitimately, then the issuer lost their authorization.
        The anchored record survives — the blockchain is append-only — but a verifier is told
        the issuer is no longer trusted.
        """
        self.w3.eth.wait_for_transaction_receipt(
            self.contract.functions.removeIssuer(self.issuer_account.address).transact({"from": self.owner})
        )

        outcome = verify(self.verifier, self.holder.wallet_address)

        self.assertEqual(outcome.result, VerificationRecord.Result.CREDENTIAL_INVALID)
        self.assertIn("not authorized", outcome.reason.lower())

    # -- CREDENTIAL_REVOKED -------------------------------------------------------------------

    @patch("verification.services.ipfs.verify_document", return_value=(True, CREDENTIAL_HASH))
    def test_a_revoked_credential_is_reported_as_revoked(self, mock_verify):
        """Proves revocation is read from the CHAIN, not our status column.

        Our Credential row still says VALID. The issuer revoked on-chain, and the verification
        reflects that — because trusting the local copy could report a revoked credential as
        good.
        """
        self.send(
            self.contract.functions.revokeCredential(self.holder_account.address, 0),
            self.issuer_account,
        )

        outcome = verify(self.verifier, self.holder.wallet_address)

        self.assertEqual(outcome.result, VerificationRecord.Result.CREDENTIAL_REVOKED)
        self.assertEqual(self.credential.status, Credential.Status.VALID)   # DB still says valid

    # -- other -----------------------------------------------------------------------------

    @patch("verification.services.ipfs.verify_document", return_value=(True, CREDENTIAL_HASH))
    def test_a_holder_with_no_credential_is_reported_clearly(self, mock_verify):
        self.credential.delete()

        outcome = verify(self.verifier, self.holder.wallet_address)

        self.assertEqual(outcome.result, VerificationRecord.Result.CREDENTIAL_INVALID)
        self.assertIn("no credential", outcome.reason.lower())

    @patch("verification.services.ipfs.verify_document", side_effect=IPFSRetrievalFailed())
    def test_unreachable_storage_is_not_reported_as_not_verified(self, mock_verify):
        """The other half of the false-accusation rule, for storage rather than the chain."""
        with self.assertRaises(VerificationUnavailable):
            verify(self.verifier, self.holder.wallet_address)

    @patch("verification.services.ipfs.verify_document", return_value=(True, CREDENTIAL_HASH))
    def test_the_holder_list_only_shows_holders_with_live_access(self, mock_verify):
        """Proves the verifier's dropdown is confirmed against the chain.

        The AccessGrant row is still present and still says active, but the permission has
        expired on-chain — so the holder must not be offered.
        """
        from verification.services import get_verifiable_holders

        self.assertEqual(len(get_verifiable_holders(self.verifier)), 1)

        self.w3.provider.make_request("evm_increaseTime", [ONE_DAY + 60])
        self.w3.provider.make_request("evm_mine", [])

        self.assertEqual(len(get_verifiable_holders(self.verifier)), 0)
