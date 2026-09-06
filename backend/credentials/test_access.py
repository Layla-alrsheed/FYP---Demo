"""
Phase 9 tests — granting access (Flow C).

This is the project's central claim expressed as code, so the tests are written to prove the
claim rather than merely exercise the endpoint:

    - only the holder can grant access to their own identity
    - the permission applies to exactly one verifier, nobody else
    - the expiry comes from the CONTRACT, never from the browser
    - access lapses on its own

Live tests deploy their own contract on Ganache and are skipped when it is not running.
"""

import json
import unittest
from datetime import timedelta

from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.utils import timezone
from eth_account import Account
from rest_framework.test import APIClient
from web3 import Web3

from blockchain import services as blockchain
from blockchain.testing import ChainSnapshotMixin, fund_account
from blockchain.tests import ARTIFACT_PATH, GANACHE_URL, ganache_is_running
from credentials.models import AccessGrant
from identities.models import Identity
from ipfs import services as ipfs
from verification.models import AuditLog

User = get_user_model()

DOC_HASH = ipfs.calculate_sha256(b"identity document for access tests")
FAKE_CID = "QmPhase9TestCidForIdentityDocument12"
ONE_DAY = 24 * 60 * 60

SKIP_REASON = f"Ganache is not running at {GANACHE_URL}."


class GrantPermissionTests(TestCase):
    """Who may grant, and to whom."""

    def setUp(self):
        self.client = APIClient()
        self.holder = User.objects.create_user(
            wallet_address="0xaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa", role=User.Role.HOLDER
        )
        self.verifier = User.objects.create_user(
            wallet_address="0xcccccccccccccccccccccccccccccccccccccccc", role=User.Role.VERIFIER
        )
        self.issuer = User.objects.create_user(
            wallet_address="0xbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb", role=User.Role.ISSUER
        )
        Identity.objects.create(owner=self.holder, document_hash=DOC_HASH, ipfs_cid=FAKE_CID)

        self.body = {
            "verifier_address": self.verifier.wallet_address,
            "transaction_hash": "0x" + "ab" * 32,
        }

    def test_granting_requires_authentication(self):
        self.assertEqual(
            self.client.post("/api/credentials/access/", self.body, format="json").status_code,
            401,
        )

    def test_a_verifier_cannot_grant_access(self):
        """PROVES ONLY A HOLDER CAN GRANT.

        If a verifier could call this, they could award themselves access to anyone — which
        would invert the entire point of the system.
        """
        self.client.force_authenticate(user=self.verifier)

        response = self.client.post("/api/credentials/access/", self.body, format="json")

        self.assertEqual(response.status_code, 403)

    def test_an_issuer_cannot_grant_access(self):
        """Proves issuing a credential does not confer any power over the holder's data.

        An issuer creates credentials; it does not control who may see them. That separation
        is what makes the holder sovereign over their own identity.
        """
        self.client.force_authenticate(user=self.issuer)

        self.assertEqual(
            self.client.post("/api/credentials/access/", self.body, format="json").status_code,
            403,
        )

    def test_a_holder_cannot_see_the_verifier_list_unless_they_are_a_holder(self):
        self.client.force_authenticate(user=self.verifier)

        self.assertEqual(self.client.get("/api/credentials/verifiers/").status_code, 403)

    def test_granting_to_a_non_verifier_is_refused(self):
        """Proves access cannot be granted to an arbitrary account.

        Granting to an issuer or another holder would be meaningless — they have no way to
        verify — and would clutter the holder's Access page with permissions that do nothing.
        """
        self.client.force_authenticate(user=self.holder)

        response = self.client.post("/api/credentials/access/", {
            **self.body, "verifier_address": self.issuer.wallet_address,
        }, format="json")

        self.assertEqual(response.status_code, 400)
        self.assertIn("not a verifier", response.data["message"].lower())

    def test_granting_to_an_unknown_wallet_is_refused(self):
        self.client.force_authenticate(user=self.holder)

        response = self.client.post("/api/credentials/access/", {
            **self.body, "verifier_address": "0x9999999999999999999999999999999999999999",
        }, format="json")

        self.assertEqual(response.status_code, 400)

    def test_a_holder_without_an_identity_cannot_grant(self):
        """Proves there must be something to give access TO.

        The contract enforces this too; failing here gives a clearer message before the
        holder spends gas on a transaction that would revert.
        """
        other_holder = User.objects.create_user(
            wallet_address="0xdddddddddddddddddddddddddddddddddddddddd", role=User.Role.HOLDER
        )
        self.client.force_authenticate(user=other_holder)

        response = self.client.post("/api/credentials/access/", self.body, format="json")

        self.assertEqual(response.status_code, 400)
        self.assertIn("register your identity", response.data["message"].lower())

    def test_a_malformed_transaction_hash_is_rejected(self):
        self.client.force_authenticate(user=self.holder)

        response = self.client.post("/api/credentials/access/", {
            **self.body, "transaction_hash": "not-a-hash",
        }, format="json")

        self.assertEqual(response.status_code, 400)


class AccessListTests(TestCase):
    """Reading grants back, and how their status is derived."""

    def setUp(self):
        self.client = APIClient()
        self.holder = User.objects.create_user(
            wallet_address="0xaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa", role=User.Role.HOLDER
        )
        self.other_holder = User.objects.create_user(
            wallet_address="0xeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeee", role=User.Role.HOLDER
        )
        self.verifier = User.objects.create_user(
            wallet_address="0xcccccccccccccccccccccccccccccccccccccccc",
            role=User.Role.VERIFIER, display_name="Company B",
        )

    def test_a_holder_sees_only_their_own_grants(self):
        """PROVES GRANTS DO NOT LEAK BETWEEN HOLDERS.

        The endpoint takes no holder parameter — the queryset is filtered by request.user —
        so asking whose identity someone else has shared cannot even be expressed.
        """
        AccessGrant.objects.create(
            holder=self.holder, verifier=self.verifier,
            expires_at=timezone.now() + timedelta(days=7),
        )
        AccessGrant.objects.create(
            holder=self.other_holder, verifier=self.verifier,
            expires_at=timezone.now() + timedelta(days=7),
        )

        self.client.force_authenticate(user=self.holder)
        response = self.client.get("/api/credentials/access/")

        self.assertEqual(len(response.data["grants"]), 1)
        self.assertEqual(response.data["grants"][0]["verifier_name"], "Company B")

    def test_an_active_grant_reports_as_active(self):
        AccessGrant.objects.create(
            holder=self.holder, verifier=self.verifier,
            expires_at=timezone.now() + timedelta(days=7),
        )
        self.client.force_authenticate(user=self.holder)

        grant = self.client.get("/api/credentials/access/").data["grants"][0]

        self.assertEqual(grant["status"], "Active")
        self.assertTrue(grant["is_active"])

    def test_an_expired_grant_reports_as_expired(self):
        """PROVES TIME-LIMITED ACCESS LAPSES ON ITS OWN.

        This grant was never revoked — only the date has passed. Time-bounded disclosure is
        what stops a forgotten permission lasting forever.
        """
        AccessGrant.objects.create(
            holder=self.holder, verifier=self.verifier,
            expires_at=timezone.now() - timedelta(days=1),
        )
        self.client.force_authenticate(user=self.holder)

        grant = self.client.get("/api/credentials/access/").data["grants"][0]

        self.assertEqual(grant["status"], "Expired")
        self.assertFalse(grant["is_active"])

    def test_a_revoked_grant_reports_as_revoked(self):
        AccessGrant.objects.create(
            holder=self.holder, verifier=self.verifier,
            expires_at=timezone.now() + timedelta(days=7), revoked=True,
        )
        self.client.force_authenticate(user=self.holder)

        grant = self.client.get("/api/credentials/access/").data["grants"][0]

        self.assertEqual(grant["status"], "Revoked")
        self.assertFalse(grant["is_active"])

    def test_a_holder_with_no_grants_gets_an_empty_list(self):
        self.client.force_authenticate(user=self.holder)

        self.assertEqual(self.client.get("/api/credentials/access/").data["grants"], [])

    def test_the_verifier_list_contains_only_verifiers(self):
        User.objects.create_user(
            wallet_address="0xbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb", role=User.Role.ISSUER
        )
        self.client.force_authenticate(user=self.holder)

        addresses = [
            v["wallet_address"] for v in self.client.get("/api/credentials/verifiers/").data["verifiers"]
        ]

        self.assertEqual(addresses, [self.verifier.wallet_address])


@unittest.skipUnless(ganache_is_running(), SKIP_REASON)
class LiveGrantTests(ChainSnapshotMixin, TestCase):
    """Flow C against a real contract — the Phase 9 gate."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()

        artifact = json.loads(ARTIFACT_PATH.read_text(encoding="utf-8"))
        cls.abi = artifact["abi"]
        cls.bytecode = artifact["bytecode"]
        cls.w3 = Web3(Web3.HTTPProvider(GANACHE_URL))
        cls.owner = cls.w3.eth.accounts[0]

        # The holder must SEND transactions, so we need a key we control.
        cls.holder_account = Account.create()
        cls.attacker_account = Account.create()
        for account in (cls.holder_account, cls.attacker_account):
            # Tops up only when short — a blockchain cannot be rolled back, so funding on
            # every run would drain the chain's accounts permanently.
            fund_account(cls.w3, account.address)

        cls.verifier_address = cls.w3.eth.accounts[4]
        cls.other_verifier_address = cls.w3.eth.accounts[5]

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

        self.holder = User.objects.create_user(
            wallet_address=self.holder_account.address.lower(), role=User.Role.HOLDER
        )
        Identity.objects.create(owner=self.holder, document_hash=DOC_HASH, ipfs_cid=FAKE_CID)
        self.verifier = User.objects.create_user(
            wallet_address=self.verifier_address.lower(),
            role=User.Role.VERIFIER, display_name="Company B",
        )
        self.other_verifier = User.objects.create_user(
            wallet_address=self.other_verifier_address.lower(), role=User.Role.VERIFIER
        )

        self.send_signed(
            self.contract.functions.registerIdentity(bytes.fromhex(DOC_HASH), FAKE_CID),
            self.holder_account,
        )

        self.client = APIClient()
        self.client.force_authenticate(user=self.holder)

    def tearDown(self):
        self.override.disable()
        blockchain.reset_connection()
        super().tearDown()       # reverts the chain, including its clock

    def send_signed(self, function_call, account):
        """Send a transaction from an account whose key we hold — what MetaMask does."""
        tx = function_call.build_transaction({
            "from": account.address,
            "nonce": self.w3.eth.get_transaction_count(account.address),
            "gas": 500000,
            "gasPrice": self.w3.eth.gas_price,
        })
        signed = account.sign_transaction(tx)
        tx_hash = self.w3.eth.send_raw_transaction(signed.raw_transaction)
        self.w3.eth.wait_for_transaction_receipt(tx_hash)
        return tx_hash.to_0x_hex() if hasattr(tx_hash, "to_0x_hex") else "0x" + tx_hash.hex()

    def grant_on_chain(self, verifier_address=None, duration=ONE_DAY, account=None):
        return self.send_signed(
            self.contract.functions.grantAccess(verifier_address or self.verifier_address, duration),
            account or self.holder_account,
        )

    # -- the happy path ---------------------------------------------------------------------

    def test_a_genuine_grant_is_accepted(self):
        """THE PHASE 9 GATE: the holder grants, and the permission is live on-chain."""
        tx_hash = self.grant_on_chain()

        response = self.client.post("/api/credentials/access/", {
            "verifier_address": self.verifier.wallet_address,
            "transaction_hash": tx_hash,
        }, format="json")

        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(response.data["status"], "Active")
        self.assertTrue(
            blockchain.has_access(self.holder.wallet_address, self.verifier.wallet_address)
        )

    def test_the_expiry_comes_from_the_contract_not_the_browser(self):
        """PROVES THE DURATION CANNOT BE FAKED BY THE FRONTEND.

        The transaction granted ONE day. The stored expiry must be one day after the BLOCK's
        timestamp, and must have come from the AccessGranted event rather than from anything
        the browser said — the request body carries no duration at all.

        WHY COMPARE AGAINST THE BLOCK TIME RATHER THAN THE WALL CLOCK?
            Because another test in this class calls evm_increaseTime, and that shift is
            PERMANENT on a Ganache chain — the chain's clock stays ahead of real time for
            every later test. Comparing against timezone.now() made this test pass or fail
            depending on which tests had run before it.

            Comparing against the block timestamp is also the more honest assertion: the
            contract computed expiry as block.timestamp + duration, so that is exactly the
            arithmetic we want to verify.
        """
        tx_hash = self.grant_on_chain(duration=ONE_DAY)

        self.client.post("/api/credentials/access/", {
            "verifier_address": self.verifier.wallet_address,
            "transaction_hash": tx_hash,
        }, format="json")

        receipt = self.w3.eth.get_transaction_receipt(tx_hash)
        block_time = self.w3.eth.get_block(receipt["blockNumber"])["timestamp"]

        grant = AccessGrant.objects.get()
        seconds_after_block = grant.expires_at.timestamp() - block_time
        self.assertEqual(seconds_after_block, ONE_DAY)

    def test_a_grant_is_recorded_in_the_audit_log(self):
        tx_hash = self.grant_on_chain()

        self.client.post("/api/credentials/access/", {
            "verifier_address": self.verifier.wallet_address,
            "transaction_hash": tx_hash,
        }, format="json")

        log = AuditLog.objects.filter(action=AuditLog.Action.ACCESS_GRANTED).first()
        self.assertIsNotNone(log)
        self.assertEqual(log.actor, self.holder)
        self.assertEqual(log.target, self.verifier)

    def test_granting_again_updates_the_same_row(self):
        """Proves re-granting extends access rather than creating a duplicate.

        The contract overwrites the expiry when a holder grants again, so our mirror uses
        update_or_create. Otherwise the Access page would show the same verifier twice with
        contradictory expiry dates.
        """
        for duration in (ONE_DAY, ONE_DAY * 7):
            tx_hash = self.grant_on_chain(duration=duration)
            response = self.client.post("/api/credentials/access/", {
                "verifier_address": self.verifier.wallet_address,
                "transaction_hash": tx_hash,
            }, format="json")
            self.assertEqual(response.status_code, 201)

        self.assertEqual(AccessGrant.objects.count(), 1)
        days_away = (AccessGrant.objects.get().expires_at - timezone.now()).days
        self.assertGreaterEqual(days_away, 6)

    # -- the negative cases -------------------------------------------------------------------

    def test_a_grant_applies_to_only_the_named_verifier(self):
        """PROVES SELECTIVE DISCLOSURE.

        Granting one organization access must not quietly grant it to every other verifier.
        This is what makes the disclosure *selective* rather than a global on/off switch.
        """
        self.grant_on_chain(self.verifier_address)

        self.assertTrue(
            blockchain.has_access(self.holder.wallet_address, self.verifier.wallet_address)
        )
        self.assertFalse(
            blockchain.has_access(self.holder.wallet_address, self.other_verifier.wallet_address)
        )

    def test_another_wallets_grant_transaction_cannot_be_claimed(self):
        """PROVES YOU CANNOT RECORD A PERMISSION SOMEBODY ELSE GAVE.

        Transactions are public. The attacker registers and grants access to the same
        verifier, then our holder submits that transaction hash as their own. Django compares
        the transaction's sender with the signed-in holder and refuses — otherwise our
        records would claim a permission this holder never gave.
        """
        self.send_signed(
            self.contract.functions.registerIdentity(bytes.fromhex(DOC_HASH), FAKE_CID),
            self.attacker_account,
        )
        someone_elses_tx = self.grant_on_chain(account=self.attacker_account)

        response = self.client.post("/api/credentials/access/", {
            "verifier_address": self.verifier.wallet_address,
            "transaction_hash": someone_elses_tx,
        }, format="json")

        self.assertEqual(response.status_code, 400)
        self.assertIn("not sent from your wallet", response.data["message"].lower())
        self.assertEqual(AccessGrant.objects.count(), 0)

    def test_a_grant_for_a_different_verifier_is_rejected(self):
        """Proves the verifier in the transaction must match the one being recorded.

        The transaction genuinely granted access — but to a different verifier. Recording it
        against the wrong one would show the holder a permission they never gave, while the
        real one went unrecorded.
        """
        tx_hash = self.grant_on_chain(self.other_verifier_address)

        response = self.client.post("/api/credentials/access/", {
            "verifier_address": self.verifier.wallet_address,
            "transaction_hash": tx_hash,
        }, format="json")

        self.assertEqual(response.status_code, 400)
        self.assertIn("different verifier", response.data["message"].lower())

    def test_an_invented_transaction_hash_is_rejected(self):
        response = self.client.post("/api/credentials/access/", {
            "verifier_address": self.verifier.wallet_address,
            "transaction_hash": "0x" + "ab" * 32,
        }, format="json")

        self.assertEqual(response.status_code, 400)
        self.assertEqual(AccessGrant.objects.count(), 0)

    def test_a_transaction_that_is_not_a_grant_is_rejected(self):
        """PROVES THE CONTRACT'S OWN EVENT IS WHAT WE TRUST.

        A real, successful transaction sent by this very holder — but it registered an
        identity, it did not grant access. Django looks for the AccessGranted event the
        contract emits, finds none, and refuses.
        """
        tx_hash = self.send_signed(
            self.contract.functions.grantAccess(self.other_verifier_address, ONE_DAY),
            self.holder_account,
        )
        # Sanity: that WAS a grant, for the other verifier. Now use a non-grant transaction.
        non_grant_tx = self.send_signed(
            self.contract.functions.revokeAccess(self.other_verifier_address),
            self.holder_account,
        )

        response = self.client.post("/api/credentials/access/", {
            "verifier_address": self.other_verifier.wallet_address,
            "transaction_hash": non_grant_tx,
        }, format="json")

        self.assertEqual(response.status_code, 400)
        self.assertIn("did not grant access", response.data["message"].lower())
        self.assertIsNotNone(tx_hash)

    def test_access_expires_on_its_own_and_the_chain_agrees(self):
        """PROVES TIME-BOUNDED DISCLOSURE, ON THE REAL CHAIN.

        We move Ganache's clock forward past the expiry rather than waiting a real day. The
        holder never revoked anything — the permission simply lapsed, which is what makes a
        forgotten grant safe.
        """
        self.grant_on_chain(duration=ONE_DAY)
        self.assertTrue(
            blockchain.has_access(self.holder.wallet_address, self.verifier.wallet_address)
        )

        self.w3.provider.make_request("evm_increaseTime", [ONE_DAY + 60])
        self.w3.provider.make_request("evm_mine", [])

        self.assertFalse(
            blockchain.has_access(self.holder.wallet_address, self.verifier.wallet_address)
        )
