"""
Phase 11 tests — revoking access (Flow E).

This is the step the FYP demonstration ends on, so the tests are written to prove the
guarantee rather than just exercise the endpoint:

    - only the holder can revoke their own grant
    - revocation takes effect IMMEDIATELY, on the chain
    - a verifier cannot undo it
    - verification fails afterwards

The last class runs the complete five-workflow sequence in one test — the exact story the
project has to tell in the defence.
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
from blockchain.testing import ChainSnapshotMixin, fund_account
from blockchain.tests import ARTIFACT_PATH, GANACHE_URL, ganache_is_running
from credentials.models import AccessGrant, Credential
from credentials.services import build_credential_message
from identities.models import Identity
from ipfs import services as ipfs
from verification.models import AuditLog, VerificationRecord
from verification.services import verify

User = get_user_model()

DOC_HASH = ipfs.calculate_sha256(b"identity document for revocation tests")
FAKE_CID = "QmPhase11TestCidForIdentityDoc12345"
CREDENTIAL_BYTES = b'{"data":{"student_number":"44012345"},"type":"Student ID"}'
CREDENTIAL_HASH = ipfs.calculate_sha256(CREDENTIAL_BYTES)
CREDENTIAL_CID = "QmPhase11TestCidForCredential12345"
CREDENTIAL_TYPE = "Student ID"
ONE_DAY = 24 * 60 * 60

SKIP_REASON = f"Ganache is not running at {GANACHE_URL}."


def sign(account, message):
    raw = account.sign_message(encode_defunct(text=message)).signature
    return raw.to_0x_hex() if hasattr(raw, "to_0x_hex") else "0x" + raw.hex().removeprefix("0x")


class RevokePermissionTests(TestCase):
    """Who may revoke."""

    def setUp(self):
        self.client = APIClient()
        self.holder = User.objects.create_user(
            wallet_address="0xaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa", role=User.Role.HOLDER
        )
        self.verifier = User.objects.create_user(
            wallet_address="0xcccccccccccccccccccccccccccccccccccccccc", role=User.Role.VERIFIER
        )
        Identity.objects.create(owner=self.holder, document_hash=DOC_HASH, ipfs_cid=FAKE_CID)
        AccessGrant.objects.create(
            holder=self.holder, verifier=self.verifier,
            expires_at=timezone.now() + timedelta(days=7),
        )

        self.body = {
            "verifier_address": self.verifier.wallet_address,
            "transaction_hash": "0x" + "ab" * 32,
        }

    def test_revoking_requires_authentication(self):
        self.assertEqual(
            self.client.post("/api/credentials/access/revoke/", self.body, format="json").status_code,
            401,
        )

    def test_a_verifier_cannot_revoke(self):
        """PROVES A VERIFIER CANNOT TOUCH THE HOLDER'S DECISION.

        A verifier calling this could, at best, revoke a grant they made themselves — but the
        role check stops them reaching the endpoint at all. The holder's control over their
        own identity is not something another party can operate.
        """
        self.client.force_authenticate(user=self.verifier)

        self.assertEqual(
            self.client.post("/api/credentials/access/revoke/", self.body, format="json").status_code,
            403,
        )

    def test_revoking_a_grant_that_does_not_exist_is_refused(self):
        other_verifier = User.objects.create_user(
            wallet_address="0xdddddddddddddddddddddddddddddddddddddddd", role=User.Role.VERIFIER
        )
        self.client.force_authenticate(user=self.holder)

        response = self.client.post("/api/credentials/access/revoke/", {
            **self.body, "verifier_address": other_verifier.wallet_address,
        }, format="json")

        self.assertEqual(response.status_code, 400)
        self.assertIn("not granted access", response.data["message"].lower())

    def test_revoking_twice_is_refused(self):
        """Proves a second revocation is rejected rather than silently succeeding.

        Nothing would break, but telling the holder "revoked" for an action that did nothing
        would be misleading — and it would waste their gas on a transaction the contract
        rejects anyway.
        """
        AccessGrant.objects.filter(holder=self.holder).update(revoked=True)
        self.client.force_authenticate(user=self.holder)

        response = self.client.post("/api/credentials/access/revoke/", self.body, format="json")

        self.assertEqual(response.status_code, 400)
        self.assertIn("already revoked", response.data["message"].lower())

    def test_a_malformed_transaction_hash_is_rejected(self):
        self.client.force_authenticate(user=self.holder)

        response = self.client.post("/api/credentials/access/revoke/", {
            **self.body, "transaction_hash": "nope",
        }, format="json")

        self.assertEqual(response.status_code, 400)


@unittest.skipUnless(ganache_is_running(), SKIP_REASON)
class LiveRevocationTests(ChainSnapshotMixin, TestCase):
    """Flow E against a real contract — the Phase 11 gate."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()

        artifact = json.loads(ARTIFACT_PATH.read_text(encoding="utf-8"))
        cls.abi = artifact["abi"]
        cls.bytecode = artifact["bytecode"]
        cls.w3 = Web3(Web3.HTTPProvider(GANACHE_URL))
        cls.owner = cls.w3.eth.accounts[0]

        cls.holder_account = Account.create()
        cls.issuer_account = Account.create()
        cls.attacker_account = Account.create()
        for account in (cls.holder_account, cls.issuer_account, cls.attacker_account):
            fund_account(cls.w3, account.address)

        cls.verifier_address = cls.w3.eth.accounts[3]

    def setUp(self):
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
        self.issuer = User.objects.create_user(
            wallet_address=self.issuer_account.address.lower(),
            role=User.Role.ISSUER, display_name="University of Example",
        )
        self.verifier = User.objects.create_user(
            wallet_address=self.verifier_address.lower(),
            role=User.Role.VERIFIER, display_name="Company B",
        )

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

        self.credential = Credential.objects.create(
            holder=self.holder, issuer=self.issuer, credential_type=CREDENTIAL_TYPE,
            credential_hash=CREDENTIAL_HASH, ipfs_cid=CREDENTIAL_CID,
            signature=sign(self.issuer_account, build_credential_message(
                self.holder.wallet_address, CREDENTIAL_TYPE, CREDENTIAL_HASH)),
        )

        self.client = APIClient()
        self.client.force_authenticate(user=self.holder)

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
        self.w3.eth.wait_for_transaction_receipt(tx_hash)
        return tx_hash.to_0x_hex() if hasattr(tx_hash, "to_0x_hex") else "0x" + tx_hash.hex()

    def grant(self, duration=ONE_DAY):
        """Grant access both on-chain and in the database mirror."""
        tx_hash = self.send(
            self.contract.functions.grantAccess(self.verifier_address, duration),
            self.holder_account,
        )
        self.client.post("/api/credentials/access/", {
            "verifier_address": self.verifier.wallet_address,
            "transaction_hash": tx_hash,
        }, format="json")
        return tx_hash

    def revoke_on_chain(self, account=None):
        return self.send(
            self.contract.functions.revokeAccess(self.verifier_address),
            account or self.holder_account,
        )

    # -- the happy path ---------------------------------------------------------------------

    def test_a_holder_can_revoke_access(self):
        """THE PHASE 11 GATE: access is withdrawn, immediately, on the chain."""
        self.grant()
        self.assertTrue(
            blockchain.has_access(self.holder.wallet_address, self.verifier.wallet_address)
        )

        tx_hash = self.revoke_on_chain()
        response = self.client.post("/api/credentials/access/revoke/", {
            "verifier_address": self.verifier.wallet_address,
            "transaction_hash": tx_hash,
        }, format="json")

        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["status"], "Revoked")
        self.assertFalse(
            blockchain.has_access(self.holder.wallet_address, self.verifier.wallet_address)
        )

    def test_revocation_is_recorded_in_the_audit_log(self):
        self.grant()
        tx_hash = self.revoke_on_chain()

        self.client.post("/api/credentials/access/revoke/", {
            "verifier_address": self.verifier.wallet_address,
            "transaction_hash": tx_hash,
        }, format="json")

        log = AuditLog.objects.filter(action=AuditLog.Action.ACCESS_REVOKED).first()
        self.assertIsNotNone(log)
        self.assertEqual(log.actor, self.holder)
        self.assertEqual(log.target, self.verifier)

    def test_the_grant_row_keeps_both_transaction_hashes(self):
        """Proves the full history of the permission is preserved.

        The grant and the revocation are two separate on-chain events, and the record keeps
        a pointer to each — so the holder can show both when and how access was given, and
        when it was taken away.
        """
        grant_tx = self.grant()
        revoke_tx = self.revoke_on_chain()

        self.client.post("/api/credentials/access/revoke/", {
            "verifier_address": self.verifier.wallet_address,
            "transaction_hash": revoke_tx,
        }, format="json")

        grant = AccessGrant.objects.get()
        self.assertEqual(grant.blockchain_tx_hash, grant_tx)
        self.assertEqual(grant.revoked_tx_hash, revoke_tx)

    def test_access_can_be_granted_again_after_revocation(self):
        """Proves revocation is not permanent — the holder stays in control both ways.

        Granting again clears the revoked flag, because the contract simply writes a new
        expiry over the zeroed one.
        """
        self.grant()
        revoke_tx = self.revoke_on_chain()
        self.client.post("/api/credentials/access/revoke/", {
            "verifier_address": self.verifier.wallet_address,
            "transaction_hash": revoke_tx,
        }, format="json")

        self.grant()

        grant = AccessGrant.objects.get()
        self.assertFalse(grant.revoked)
        self.assertEqual(grant.display_status, "Active")
        self.assertTrue(
            blockchain.has_access(self.holder.wallet_address, self.verifier.wallet_address)
        )

    # -- the negative cases -------------------------------------------------------------------

    def test_another_wallets_revocation_cannot_be_claimed(self):
        """Proves you cannot record a withdrawal somebody else made.

        The attacker registers, grants and revokes for the same verifier. Our holder then
        submits that transaction hash. Django compares the sender and refuses — otherwise our
        records would show this holder's permission as withdrawn when it is still live, which
        is the dangerous direction to be wrong in.
        """
        self.grant()

        self.send(
            self.contract.functions.registerIdentity(bytes.fromhex(DOC_HASH), FAKE_CID),
            self.attacker_account,
        )
        self.send(
            self.contract.functions.grantAccess(self.verifier_address, ONE_DAY),
            self.attacker_account,
        )
        someone_elses_tx = self.revoke_on_chain(account=self.attacker_account)

        response = self.client.post("/api/credentials/access/revoke/", {
            "verifier_address": self.verifier.wallet_address,
            "transaction_hash": someone_elses_tx,
        }, format="json")

        self.assertEqual(response.status_code, 400)
        self.assertIn("not sent from your wallet", response.data["message"].lower())
        # And crucially, the holder's own access is still live and correctly reported.
        self.assertTrue(
            blockchain.has_access(self.holder.wallet_address, self.verifier.wallet_address)
        )
        self.assertFalse(AccessGrant.objects.get(holder=self.holder).revoked)

    def test_a_transaction_that_is_not_a_revocation_is_rejected(self):
        """PROVES A REVOCATION IS ONLY RECORDED IF IT REALLY HAPPENED.

        A real, successful transaction from this holder — but it was the GRANT, not a
        revocation. Django looks for the AccessRevoked event, finds none, and refuses.

        This is the most dangerous mistake this flow could make: marking a permission as
        withdrawn when it is still live would tell the holder they are protected when they
        are not.
        """
        grant_tx = self.grant()

        response = self.client.post("/api/credentials/access/revoke/", {
            "verifier_address": self.verifier.wallet_address,
            "transaction_hash": grant_tx,
        }, format="json")

        self.assertEqual(response.status_code, 400)
        self.assertIn("did not revoke access", response.data["message"].lower())
        self.assertFalse(AccessGrant.objects.get().revoked)

    def test_an_invented_transaction_hash_is_rejected(self):
        self.grant()

        response = self.client.post("/api/credentials/access/revoke/", {
            "verifier_address": self.verifier.wallet_address,
            "transaction_hash": "0x" + "ab" * 32,
        }, format="json")

        self.assertEqual(response.status_code, 400)
        self.assertFalse(AccessGrant.objects.get().revoked)

    def test_a_verifier_cannot_restore_their_own_access(self):
        """PROVES REVOCATION CANNOT BE UNDONE BY THE VERIFIER.

        The contract keys permissions on msg.sender, so a verifier calling grantAccess would
        only be granting access to THEIR OWN identity — it cannot touch the holder's decision.
        Here the verifier has no registered identity, so the call reverts outright, and the
        holder's revocation stands.
        """
        self.grant()
        revoke_tx = self.revoke_on_chain()
        self.client.post("/api/credentials/access/revoke/", {
            "verifier_address": self.verifier.wallet_address,
            "transaction_hash": revoke_tx,
        }, format="json")

        with self.assertRaises(Exception):
            self.w3.eth.wait_for_transaction_receipt(
                self.contract.functions.grantAccess(self.holder_account.address, ONE_DAY)
                .transact({"from": self.verifier_address})
            )

        self.assertFalse(
            blockchain.has_access(self.holder.wallet_address, self.verifier.wallet_address)
        )

    def test_the_holders_credential_list_reflects_an_on_chain_revocation(self):
        """A COMPLIANCE GAP FOUND IN THE PHASE 13 REVIEW, now closed.

        The thesis requires the credential dashboard to show each credential's "current
        status (active or revoked)".

        Our `status` column is written once at issuance and never updated, because the issuer
        revokes by sending a transaction straight to the contract — our server is not involved
        and gets no notification. So the stored value said VALID while the chain said revoked,
        and the holder's own page told them something untrue. Verification was never fooled
        (it reads the chain), but a holder would have believed a dead credential was good and
        presented it somewhere.

        The list now reads the status from the chain. Note the assertion below: the database
        row still says VALID, and the API still reports REVOKED.
        """
        self.send(
            self.contract.functions.revokeCredential(self.holder_account.address, 0),
            self.issuer_account,
        )

        holder_client = APIClient()
        holder_client.force_authenticate(user=self.holder)
        credentials = holder_client.get("/api/credentials/").data["credentials"]

        self.assertEqual(credentials[0]["status"], "REVOKED")
        # The stored column is untouched — the truth came from the chain, not the database.
        self.credential.refresh_from_db()
        self.assertEqual(self.credential.status, Credential.Status.VALID)

    def test_a_credential_that_is_not_revoked_still_reads_as_valid(self):
        """The counterpart, so the test above cannot pass by always saying REVOKED."""
        holder_client = APIClient()
        holder_client.force_authenticate(user=self.holder)

        credentials = holder_client.get("/api/credentials/").data["credentials"]

        self.assertEqual(credentials[0]["status"], "VALID")

    # -- the point of the whole phase -------------------------------------------------------

    @patch("verification.services.ipfs.verify_document", return_value=(True, CREDENTIAL_HASH))
    def test_verification_fails_after_revocation(self, mock_verify):
        """THE SEQUENCE THE FYP DEMONSTRATION ENDS ON.

            grant -> verify VERIFIED -> revoke -> verify ACCESS_DENIED

        Nothing about the credential changed: the same document, the same hash, the same
        signature, still anchored on the same chain. Only the holder's decision changed — and
        that alone is enough to stop the verification.

        That is the entire argument of the project in one test.
        """
        self.grant()

        before = verify(self.verifier, self.holder.wallet_address)
        self.assertEqual(before.result, VerificationRecord.Result.VERIFIED)

        revoke_tx = self.revoke_on_chain()
        self.client.post("/api/credentials/access/revoke/", {
            "verifier_address": self.verifier.wallet_address,
            "transaction_hash": revoke_tx,
        }, format="json")

        after = verify(self.verifier, self.holder.wallet_address)

        self.assertEqual(after.result, VerificationRecord.Result.ACCESS_DENIED)
        self.assertIn("permission", after.reason.lower())

        # The credential itself is untouched — only the permission to see it was withdrawn.
        self.assertEqual(Credential.objects.count(), 1)
        self.assertEqual(blockchain.get_credential_count(self.holder.wallet_address), 1)

    @patch("verification.services.ipfs.verify_document", return_value=(True, CREDENTIAL_HASH))
    def test_the_holder_disappears_from_the_verifiers_list_after_revocation(self, mock_verify):
        """Proves the verifier's UI reflects the revocation immediately.

        The AccessGrant row still exists — it is marked revoked, not deleted — but the
        verifier's dropdown is confirmed against the chain, so the holder is gone from it.
        """
        from verification.services import get_verifiable_holders

        self.grant()
        self.assertEqual(len(get_verifiable_holders(self.verifier)), 1)

        revoke_tx = self.revoke_on_chain()
        self.client.post("/api/credentials/access/revoke/", {
            "verifier_address": self.verifier.wallet_address,
            "transaction_hash": revoke_tx,
        }, format="json")

        self.assertEqual(len(get_verifiable_holders(self.verifier)), 0)

    @patch("verification.services.ipfs.verify_document", return_value=(True, CREDENTIAL_HASH))
    def test_the_complete_five_workflow_sequence(self, mock_verify):
        """ALL FIVE FYP WORKFLOWS, IN ORDER, IN ONE TEST.

        This mirrors the demonstration sequence exactly, and is the single test that shows
        every piece working together rather than in isolation:

            A. register identity
            B. issue credential
            C. grant access
            D. verify           -> VERIFIED
            E. revoke           -> verify again -> ACCESS_DENIED
        """
        # A and B were done in setUp; confirm they are really on-chain.
        self.assertTrue(blockchain.is_registered(self.holder.wallet_address))
        self.assertEqual(blockchain.get_credential_count(self.holder.wallet_address), 1)

        # C. grant
        self.grant()
        self.assertTrue(
            blockchain.has_access(self.holder.wallet_address, self.verifier.wallet_address)
        )

        # D. verify
        self.assertEqual(
            verify(self.verifier, self.holder.wallet_address).result,
            VerificationRecord.Result.VERIFIED,
        )

        # E. revoke, then verify again
        revoke_tx = self.revoke_on_chain()
        self.client.post("/api/credentials/access/revoke/", {
            "verifier_address": self.verifier.wallet_address,
            "transaction_hash": revoke_tx,
        }, format="json")

        self.assertEqual(
            verify(self.verifier, self.holder.wallet_address).result,
            VerificationRecord.Result.ACCESS_DENIED,
        )

        # Both verification attempts are in the history — the refusal as well as the success.
        results = list(
            VerificationRecord.objects.filter(verifier=self.verifier)
            .order_by("created_at").values_list("result", flat=True)
        )
        self.assertEqual(results, ["VERIFIED", "ACCESS_DENIED"])
