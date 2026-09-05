"""
Smart contract tests, run against a live Ganache chain.

HOW DO THESE TESTS WORK?
    Each test deploys a FRESH copy of the contract to Ganache, then calls it through
    web3.py using Ganache's built-in accounts. These are real transactions on a real
    Ethereum-compatible chain — not simulations. That is what makes the results meaningful
    evidence for the FYP.

    setUp() runs before every test, so each one starts from a clean contract with no
    identities, issuers or grants. Tests can never interfere with one another.

WHAT THE ACCOUNTS REPRESENT
    Ganache starts with ten unlocked accounts. We give them roles:

        accounts[0]  the deployer, and therefore the contract OWNER
        accounts[1]  a HOLDER
        accounts[2]  an ISSUER (authorized in most tests)
        accounts[3]  a VERIFIER
        accounts[4]  an ATTACKER — never authorized, used for the negative tests
        accounts[5]  a second holder / second verifier where one is needed

REQUIREMENTS
    Ganache must be running on http://127.0.0.1:7545.
    Launch it with:  Start-Process "shell:AppsFolder\\GanacheUI_rb4352f0jd4m2!GanacheUI"
    then click QUICKSTART.

RUN THEM:
    backend/venv/Scripts/python.exe -m unittest discover -s blockchain/tests -v
"""

import json
import unittest
from pathlib import Path

from web3 import Web3

BLOCKCHAIN_DIR = Path(__file__).resolve().parent.parent
ARTIFACT_PATH = BLOCKCHAIN_DIR / "build" / "IdentityManagement.json"
GANACHE_URL = "http://127.0.0.1:7545"

# Stand-in values. In the real system these come from Django: a SHA-256 digest and an IPFS
# CID. The contract does not care what they mean — it only stores them — so fixed values
# keep the tests readable.
DOC_HASH = Web3.keccak(text="identity-document-v1")       # 32 bytes, like a SHA-256 digest
OTHER_HASH = Web3.keccak(text="identity-document-v2")
CRED_HASH = Web3.keccak(text="student-id-credential")
IPFS_CID = "QmTestCidForIdentityDocument123456789"

ONE_DAY = 24 * 60 * 60


class ContractTestCase(unittest.TestCase):
    """Shared setup: connect to Ganache and deploy a fresh contract for each test."""

    @classmethod
    def setUpClass(cls):
        cls.w3 = Web3(Web3.HTTPProvider(GANACHE_URL))

        if not cls.w3.is_connected():
            raise unittest.SkipTest(
                f"Ganache is not running at {GANACHE_URL}. "
                "Open the Ganache app and click QUICKSTART, then run the tests again."
            )

        artifact = json.loads(ARTIFACT_PATH.read_text(encoding="utf-8"))
        cls.abi = artifact["abi"]
        cls.bytecode = artifact["bytecode"]

        accounts = cls.w3.eth.accounts
        cls.owner, cls.holder, cls.issuer, cls.verifier, cls.attacker, cls.other = accounts[:6]

    def setUp(self):
        """Deploy a clean contract before every single test."""
        factory = self.w3.eth.contract(abi=self.abi, bytecode=self.bytecode)

        # Deploying IS a transaction: it is signed, mined into a block, and produces a
        # receipt. The receipt is the only place the new contract's address appears.
        tx_hash = factory.constructor().transact({"from": self.owner})
        receipt = self.w3.eth.wait_for_transaction_receipt(tx_hash)

        self.contract = self.w3.eth.contract(address=receipt.contractAddress, abi=self.abi)

    # -- helpers ------------------------------------------------------------------------

    def send(self, function_call, sender):
        """Send a transaction and wait for it to be mined. Returns the receipt."""
        tx_hash = function_call.transact({"from": sender})
        return self.w3.eth.wait_for_transaction_receipt(tx_hash)

    def assert_reverts(self, function_call, sender, expected_message=None):
        """Assert that a transaction is REJECTED by the contract.

        WHAT DOES "REVERT" MEAN?
            When a `require` fails, the entire transaction is undone — every state change
            rolls back as though it never happened, and the reason is returned to the
            caller. Nothing partial is ever left behind.

            These negative tests are the most important ones in the file. They prove the
            contract's security rules actually stop the things they are supposed to stop.
        """
        with self.assertRaises(Exception) as context:
            function_call.transact({"from": sender})

        if expected_message:
            self.assertIn(
                expected_message.lower(),
                str(context.exception).lower(),
                f"reverted, but not for the expected reason: {context.exception}",
            )

    def register(self, account, document_hash=DOC_HASH):
        """Register an identity — the precondition for most other actions."""
        return self.send(
            self.contract.functions.registerIdentity(document_hash, IPFS_CID), account
        )

    def advance_time(self, seconds):
        """Move the blockchain clock forward.

        Ganache exposes two special methods for testing: evm_increaseTime shifts the clock,
        and evm_mine mines a block so the new time takes effect. This is how we test access
        EXPIRY without waiting a real week.
        """
        self.w3.provider.make_request("evm_increaseTime", [seconds])
        self.w3.provider.make_request("evm_mine", [])


class DeploymentTests(ContractTestCase):
    """Proves the contract deploys and the owner is set correctly."""

    def test_the_deployer_becomes_the_owner(self):
        """Proves the constructor ran and recorded msg.sender.

        This matters because the owner is the only address that can authorize issuers.
        """
        self.assertEqual(self.contract.functions.owner().call(), self.owner)

    def test_nobody_is_an_authorized_issuer_at_first(self):
        """Proves the contract starts closed: authorization must be granted explicitly."""
        for account in [self.owner, self.holder, self.issuer, self.attacker]:
            self.assertFalse(self.contract.functions.authorizedIssuers(account).call())


class IdentityRegistrationTests(ContractTestCase):
    """Flow A — registering an identity."""

    def test_a_holder_can_register_an_identity(self):
        """Proves the core write path: a hash and CID are anchored on-chain."""
        self.register(self.holder)

        document_hash, ipfs_cid, registered_at, exists = (
            self.contract.functions.getIdentity(self.holder).call()
        )

        self.assertTrue(exists)
        self.assertEqual(document_hash, DOC_HASH)
        self.assertEqual(ipfs_cid, IPFS_CID)
        self.assertGreater(registered_at, 0)   # the block timestamp was recorded

    def test_registration_emits_an_event(self):
        """Proves the contract announces what happened.

        Django reads these events to build the audit log in Phase 12. Without events an
        application has no way to learn that something occurred on-chain.
        """
        receipt = self.register(self.holder)

        logs = self.contract.events.IdentityRegistered().process_receipt(receipt)

        self.assertEqual(len(logs), 1)
        self.assertEqual(logs[0]["args"]["holder"], self.holder)
        self.assertEqual(logs[0]["args"]["documentHash"], DOC_HASH)

    def test_an_identity_cannot_be_registered_twice(self):
        """Proves one wallet has at most one identity.

        Without this, someone could overwrite their anchored hash after a document was
        challenged — which would destroy the tamper-evidence the whole project relies on.
        """
        self.register(self.holder)

        self.assert_reverts(
            self.contract.functions.registerIdentity(OTHER_HASH, IPFS_CID),
            self.holder,
            "already registered",
        )

    def test_an_empty_hash_is_rejected(self):
        """Proves the contract refuses meaningless input rather than storing it."""
        self.assert_reverts(
            self.contract.functions.registerIdentity(b"\x00" * 32, IPFS_CID),
            self.holder,
            "hash is required",
        )

    def test_an_empty_cid_is_rejected(self):
        self.assert_reverts(
            self.contract.functions.registerIdentity(DOC_HASH, ""),
            self.holder,
            "cid is required",
        )

    def test_an_unregistered_address_reports_as_not_registered(self):
        """Proves the `exists` flag does its job.

        A Solidity mapping returns zeros for any key, so without this flag we could not
        tell "never registered" from "registered with empty values".
        """
        self.assertFalse(self.contract.functions.isRegistered(self.attacker).call())

    def test_you_can_only_register_your_own_identity(self):
        """Proves self-sovereignty is structural, not merely a rule.

        registerIdentity has no `holder` parameter — it always records against msg.sender.
        So registering on somebody else's behalf is not forbidden, it is IMPOSSIBLE. Here
        the attacker registers, and the record lands on the attacker, never on the holder.
        """
        self.register(self.attacker)

        self.assertTrue(self.contract.functions.isRegistered(self.attacker).call())
        self.assertFalse(self.contract.functions.isRegistered(self.holder).call())


class IssuerAuthorizationTests(ContractTestCase):
    """The registry of trusted issuers."""

    def test_the_owner_can_authorize_an_issuer(self):
        self.send(self.contract.functions.addIssuer(self.issuer), self.owner)

        self.assertTrue(self.contract.functions.authorizedIssuers(self.issuer).call())

    def test_a_non_owner_cannot_authorize_an_issuer(self):
        """PROVES THE CENTRAL ADMINISTRATIVE RULE.

        If anyone could authorize themselves, the issuer registry would be worthless and
        credential forgery would be trivial. msg.sender cannot be faked, so this check
        cannot be bypassed.
        """
        self.assert_reverts(
            self.contract.functions.addIssuer(self.attacker),
            self.attacker,
            "only the contract owner",
        )
        self.assertFalse(self.contract.functions.authorizedIssuers(self.attacker).call())

    def test_the_owner_can_remove_an_issuer(self):
        self.send(self.contract.functions.addIssuer(self.issuer), self.owner)
        self.send(self.contract.functions.removeIssuer(self.issuer), self.owner)

        self.assertFalse(self.contract.functions.authorizedIssuers(self.issuer).call())

    def test_removing_an_issuer_does_not_erase_what_they_already_issued(self):
        """Proves the blockchain is append-only: history cannot be rewritten.

        Withdrawing authorization stops FUTURE issuance. Credentials already anchored stay
        anchored — invalidating one of those is a separate act (revokeCredential). Students
        should be ready to explain this distinction.
        """
        self.register(self.holder)
        self.send(self.contract.functions.addIssuer(self.issuer), self.owner)
        self.send(
            self.contract.functions.issueCredential(self.holder, CRED_HASH, IPFS_CID),
            self.issuer,
        )

        self.send(self.contract.functions.removeIssuer(self.issuer), self.owner)

        # The credential is still there, and still not revoked.
        self.assertEqual(self.contract.functions.getCredentialCount(self.holder).call(), 1)
        _, _, _, _, revoked = self.contract.functions.getCredential(self.holder, 0).call()
        self.assertFalse(revoked)

    def test_authorizing_the_same_issuer_twice_is_rejected(self):
        self.send(self.contract.functions.addIssuer(self.issuer), self.owner)

        self.assert_reverts(
            self.contract.functions.addIssuer(self.issuer), self.owner, "already authorized"
        )


class CredentialIssuanceTests(ContractTestCase):
    """Flow B — issuing credentials."""

    def setUp(self):
        super().setUp()
        self.register(self.holder)
        self.send(self.contract.functions.addIssuer(self.issuer), self.owner)

    def test_an_authorized_issuer_can_issue_a_credential(self):
        """Proves the happy path: a credential hash is anchored against a holder."""
        self.send(
            self.contract.functions.issueCredential(self.holder, CRED_HASH, IPFS_CID),
            self.issuer,
        )

        self.assertEqual(self.contract.functions.getCredentialCount(self.holder).call(), 1)

        credential_hash, ipfs_cid, issuer, issued_at, revoked = (
            self.contract.functions.getCredential(self.holder, 0).call()
        )
        self.assertEqual(credential_hash, CRED_HASH)
        self.assertEqual(ipfs_cid, IPFS_CID)
        self.assertEqual(issuer, self.issuer)
        self.assertGreater(issued_at, 0)
        self.assertFalse(revoked)

    def test_an_unauthorized_issuer_cannot_issue_a_credential(self):
        """THE UNAUTHORIZED-ISSUER TEST THE FYP GUIDE REQUIRES.

        This is what stops credential forgery. Even if an attacker compromised our Django
        server entirely, they still could not anchor a credential — the rule is enforced by
        the contract, on the chain, where our server has no authority.
        """
        self.assert_reverts(
            self.contract.functions.issueCredential(self.holder, CRED_HASH, IPFS_CID),
            self.attacker,
            "not an authorized issuer",
        )
        self.assertEqual(self.contract.functions.getCredentialCount(self.holder).call(), 0)

    def test_a_removed_issuer_can_no_longer_issue(self):
        """Proves authorization is checked at the moment of issuance, not once at setup."""
        self.send(self.contract.functions.removeIssuer(self.issuer), self.owner)

        self.assert_reverts(
            self.contract.functions.issueCredential(self.holder, CRED_HASH, IPFS_CID),
            self.issuer,
            "not an authorized issuer",
        )

    def test_a_credential_cannot_be_issued_to_an_unregistered_holder(self):
        """Proves a credential must attach to an existing identity.

        Anchoring a credential to an address with no registered identity would leave
        nothing for the verification step to check it against.
        """
        self.assert_reverts(
            self.contract.functions.issueCredential(self.other, CRED_HASH, IPFS_CID),
            self.issuer,
            "not registered",
        )

    def test_the_issuer_recorded_is_the_caller(self):
        """Proves an issuer cannot impersonate another organization.

        The issuer is taken from msg.sender, never from a parameter, so a credential's
        stated origin is always its true origin.
        """
        self.send(self.contract.functions.addIssuer(self.other), self.owner)
        self.send(
            self.contract.functions.issueCredential(self.holder, CRED_HASH, IPFS_CID),
            self.other,
        )

        _, _, recorded_issuer, _, _ = self.contract.functions.getCredential(self.holder, 0).call()
        self.assertEqual(recorded_issuer, self.other)

    def test_issuance_emits_an_event(self):
        receipt = self.send(
            self.contract.functions.issueCredential(self.holder, CRED_HASH, IPFS_CID),
            self.issuer,
        )

        logs = self.contract.events.CredentialIssued().process_receipt(receipt)

        self.assertEqual(len(logs), 1)
        self.assertEqual(logs[0]["args"]["holder"], self.holder)
        self.assertEqual(logs[0]["args"]["issuer"], self.issuer)
        self.assertEqual(logs[0]["args"]["credentialId"], 0)

    def test_a_holder_can_have_several_credentials(self):
        """Proves credentials accumulate and are addressed by index."""
        self.send(
            self.contract.functions.issueCredential(self.holder, CRED_HASH, IPFS_CID),
            self.issuer,
        )
        self.send(
            self.contract.functions.issueCredential(self.holder, OTHER_HASH, IPFS_CID),
            self.issuer,
        )

        self.assertEqual(self.contract.functions.getCredentialCount(self.holder).call(), 2)
        first, _, _, _, _ = self.contract.functions.getCredential(self.holder, 0).call()
        second, _, _, _, _ = self.contract.functions.getCredential(self.holder, 1).call()
        self.assertEqual(first, CRED_HASH)
        self.assertEqual(second, OTHER_HASH)

    def test_only_the_issuing_issuer_can_revoke_a_credential(self):
        """Proves one organization cannot invalidate another's credential."""
        self.send(
            self.contract.functions.issueCredential(self.holder, CRED_HASH, IPFS_CID),
            self.issuer,
        )
        self.send(self.contract.functions.addIssuer(self.other), self.owner)

        self.assert_reverts(
            self.contract.functions.revokeCredential(self.holder, 0),
            self.other,
            "only the issuing issuer",
        )

    def test_an_issuer_can_revoke_its_own_credential(self):
        """Proves the CREDENTIAL_REVOKED verification outcome is possible."""
        self.send(
            self.contract.functions.issueCredential(self.holder, CRED_HASH, IPFS_CID),
            self.issuer,
        )
        self.send(self.contract.functions.revokeCredential(self.holder, 0), self.issuer)

        _, _, _, _, revoked = self.contract.functions.getCredential(self.holder, 0).call()
        self.assertTrue(revoked)


class AccessControlTests(ContractTestCase):
    """Flows C and E — granting, revoking and expiry. The heart of the project."""

    def setUp(self):
        super().setUp()
        self.register(self.holder)

    def test_a_verifier_has_no_access_by_default(self):
        """Proves the system is private by default.

        Nobody can verify anybody until the holder explicitly allows it. This is the
        starting point that makes "user-controlled access" meaningful.
        """
        self.assertFalse(
            self.contract.functions.hasAccess(self.holder, self.verifier).call()
        )

    def test_a_holder_can_grant_access(self):
        """Flow C. Proves the holder can open access for a chosen verifier."""
        self.send(self.contract.functions.grantAccess(self.verifier, ONE_DAY), self.holder)

        self.assertTrue(self.contract.functions.hasAccess(self.holder, self.verifier).call())

    def test_granting_emits_an_event_with_the_expiry(self):
        receipt = self.send(
            self.contract.functions.grantAccess(self.verifier, ONE_DAY), self.holder
        )

        logs = self.contract.events.AccessGranted().process_receipt(receipt)

        self.assertEqual(len(logs), 1)
        self.assertEqual(logs[0]["args"]["holder"], self.holder)
        self.assertEqual(logs[0]["args"]["verifier"], self.verifier)
        self.assertGreater(logs[0]["args"]["expiresAt"], 0)

    def test_a_grant_only_applies_to_the_named_verifier(self):
        """Proves access is per-verifier, not a global switch.

        This is the selective disclosure principle: granting one organization access must
        not quietly grant it to everyone else.
        """
        self.send(self.contract.functions.grantAccess(self.verifier, ONE_DAY), self.holder)

        self.assertTrue(self.contract.functions.hasAccess(self.holder, self.verifier).call())
        self.assertFalse(self.contract.functions.hasAccess(self.holder, self.attacker).call())

    def test_a_grant_only_applies_to_the_granting_holder(self):
        """Proves nobody can grant access to someone else's identity.

        The permission is keyed on msg.sender, so the attacker's grant affects only the
        attacker's own identity — never the holder's. This is the strongest expression of
        self-sovereignty in the contract.
        """
        self.register(self.attacker)
        self.send(self.contract.functions.grantAccess(self.verifier, ONE_DAY), self.attacker)

        self.assertTrue(self.contract.functions.hasAccess(self.attacker, self.verifier).call())
        self.assertFalse(self.contract.functions.hasAccess(self.holder, self.verifier).call())

    def test_an_unregistered_holder_cannot_grant_access(self):
        self.assert_reverts(
            self.contract.functions.grantAccess(self.verifier, ONE_DAY),
            self.other,
            "not registered",
        )

    def test_you_cannot_grant_access_to_yourself(self):
        self.assert_reverts(
            self.contract.functions.grantAccess(self.holder, ONE_DAY),
            self.holder,
            "cannot grant access to yourself",
        )

    def test_a_zero_duration_is_rejected(self):
        """Proves "access" can never mean already-expired, which would be misleading."""
        self.assert_reverts(
            self.contract.functions.grantAccess(self.verifier, 0),
            self.holder,
            "duration must be greater than zero",
        )

    # -- Flow E: revocation --------------------------------------------------------------

    def test_a_holder_can_revoke_access(self):
        """FLOW E, THE PROJECT'S HEADLINE GUARANTEE.

        The holder needs nobody's cooperation to withdraw access, and it takes effect
        immediately. This is the sequence the FYP demonstration ends on.
        """
        self.send(self.contract.functions.grantAccess(self.verifier, ONE_DAY), self.holder)
        self.assertTrue(self.contract.functions.hasAccess(self.holder, self.verifier).call())

        self.send(self.contract.functions.revokeAccess(self.verifier), self.holder)

        self.assertFalse(self.contract.functions.hasAccess(self.holder, self.verifier).call())

    def test_revoking_emits_an_event(self):
        self.send(self.contract.functions.grantAccess(self.verifier, ONE_DAY), self.holder)
        receipt = self.send(self.contract.functions.revokeAccess(self.verifier), self.holder)

        logs = self.contract.events.AccessRevoked().process_receipt(receipt)

        self.assertEqual(len(logs), 1)
        self.assertEqual(logs[0]["args"]["verifier"], self.verifier)

    def test_a_verifier_cannot_revoke_their_own_revocation(self):
        """Proves a verifier cannot restore access the holder took away.

        The verifier calling revokeAccess only affects THEIR OWN grants (msg.sender is the
        holder in that mapping), so they have no way to touch the holder's decision. Access
        stays revoked.
        """
        self.send(self.contract.functions.grantAccess(self.verifier, ONE_DAY), self.holder)
        self.send(self.contract.functions.revokeAccess(self.verifier), self.holder)

        # The verifier has no grants of their own, so this reverts outright.
        self.assert_reverts(
            self.contract.functions.revokeAccess(self.holder), self.verifier, "no access to revoke"
        )
        self.assertFalse(self.contract.functions.hasAccess(self.holder, self.verifier).call())

    def test_revoking_when_there_is_nothing_to_revoke_is_rejected(self):
        self.assert_reverts(
            self.contract.functions.revokeAccess(self.verifier), self.holder, "no access to revoke"
        )

    def test_access_can_be_granted_again_after_being_revoked(self):
        """Proves revocation is not permanent — the holder stays in control both ways."""
        self.send(self.contract.functions.grantAccess(self.verifier, ONE_DAY), self.holder)
        self.send(self.contract.functions.revokeAccess(self.verifier), self.holder)
        self.send(self.contract.functions.grantAccess(self.verifier, ONE_DAY), self.holder)

        self.assertTrue(self.contract.functions.hasAccess(self.holder, self.verifier).call())

    # -- Expiry ---------------------------------------------------------------------------

    def test_access_expires_on_its_own(self):
        """THE ACCESS-EXPIRATION TEST THE FYP GUIDE REQUIRES.

        Time-limited access is what makes the disclosure "selective and time-bounded". Even
        if the holder never revokes, the permission lapses by itself.

        We move Ganache's clock forward rather than waiting two real days.
        """
        self.send(self.contract.functions.grantAccess(self.verifier, ONE_DAY), self.holder)
        self.assertTrue(self.contract.functions.hasAccess(self.holder, self.verifier).call())

        self.advance_time(ONE_DAY + 60)

        self.assertFalse(self.contract.functions.hasAccess(self.holder, self.verifier).call())

    def test_access_is_still_valid_just_before_it_expires(self):
        """Proves expiry happens at the right moment, not early.

        Without this, a test could "pass" simply because access never worked at all.
        """
        self.send(self.contract.functions.grantAccess(self.verifier, ONE_DAY), self.holder)

        self.advance_time(ONE_DAY - 600)   # ten minutes short of expiry

        self.assertTrue(self.contract.functions.hasAccess(self.holder, self.verifier).call())

    def test_granting_again_extends_the_expiry(self):
        """Proves a repeat grant renews access rather than being rejected as a duplicate."""
        self.send(self.contract.functions.grantAccess(self.verifier, ONE_DAY), self.holder)
        first_expiry = self.contract.functions.getAccessExpiry(self.holder, self.verifier).call()

        self.advance_time(60)
        self.send(self.contract.functions.grantAccess(self.verifier, ONE_DAY * 7), self.holder)
        second_expiry = self.contract.functions.getAccessExpiry(self.holder, self.verifier).call()

        self.assertGreater(second_expiry, first_expiry)


class FullWorkflowTest(ContractTestCase):
    """The complete FYP demonstration sequence, end to end on the chain."""

    def test_the_five_workflows_in_order(self):
        """Proves the whole story the project has to tell:

            register → authorize issuer → issue credential → grant → verify → revoke → deny

        This mirrors the demonstration sequence in Phase 15, and is the single test that
        shows every piece working together rather than in isolation.
        """
        # A. The holder registers an identity.
        self.register(self.holder)
        self.assertTrue(self.contract.functions.isRegistered(self.holder).call())

        # B. The owner authorizes an issuer, who issues a credential.
        self.send(self.contract.functions.addIssuer(self.issuer), self.owner)
        self.send(
            self.contract.functions.issueCredential(self.holder, CRED_HASH, IPFS_CID),
            self.issuer,
        )
        self.assertEqual(self.contract.functions.getCredentialCount(self.holder).call(), 1)

        # C. The holder grants the verifier access for a week.
        self.send(self.contract.functions.grantAccess(self.verifier, ONE_DAY * 7), self.holder)

        # D. Verification: the verifier has access and can read the anchored hash. This is
        #    the trusted value Django compares its freshly computed SHA-256 against.
        self.assertTrue(self.contract.functions.hasAccess(self.holder, self.verifier).call())
        anchored_hash, _, _, _, revoked = (
            self.contract.functions.getCredential(self.holder, 0).call()
        )
        self.assertEqual(anchored_hash, CRED_HASH)
        self.assertFalse(revoked)

        # E. The holder revokes, and verification is refused from now on.
        self.send(self.contract.functions.revokeAccess(self.verifier), self.holder)
        self.assertFalse(self.contract.functions.hasAccess(self.holder, self.verifier).call())

        # The credential itself still exists — only the permission to see it was withdrawn.
        self.assertEqual(self.contract.functions.getCredentialCount(self.holder).call(), 1)


if __name__ == "__main__":
    unittest.main(verbosity=2)
