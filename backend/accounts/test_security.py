"""
Phase 13 — the focused security review.

The FYP guide lists ten scenarios that must be tested. Most already have tests written in
the phase that introduced the behaviour; this file covers what those did not, and serves as
the single place a reviewer can look to see the security story end to end.

    THE GUIDE'S CHECKLIST, AND WHERE EACH IS PROVEN
    1.  Unauthorized issuer      blockchain/tests + credentials/tests
    2.  Unauthorized verifier    verification/tests
    3.  Invalid wallet signature accounts/test_auth
    4.  Replayed nonce           accounts/test_auth
    5.  Expired access           verification/tests + blockchain/tests
    6.  Revoked access           credentials/test_revocation
    7.  Modified document        verification/tests + ipfs/tests
    8.  Invalid credential sig   verification/tests + credentials/tests
    9.  Duplicate submissions    THIS FILE  <- a real gap was found here
    10. Invalid input            THIS FILE, plus per-endpoint validation tests

WHAT THIS REVIEW ACTUALLY FOUND
    Item 9 was the weak one. Registration and revocation both refused a second submission,
    but CREDENTIAL ISSUANCE did not: every check in confirm_issuance passes when the same
    transaction hash is submitted twice, because each one asks about the chain and the chain
    genuinely does contain that credential. The result was two database rows for one on-chain
    credential. See DuplicateSubmissionTests below.
"""

import json
import unittest

from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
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

User = get_user_model()

DOC_HASH = ipfs.calculate_sha256(b"identity document for security tests")
FAKE_CID = "QmPhase13SecurityTestCid1234567890"
CREDENTIAL_HASH = ipfs.calculate_sha256(b'{"type":"Student ID"}')
CREDENTIAL_CID = "QmPhase13SecurityCredentialCid12345"
CREDENTIAL_TYPE = "Student ID"

SKIP_REASON = f"Ganache is not running at {GANACHE_URL}."


def sign(account, message):
    raw = account.sign_message(encode_defunct(text=message)).signature
    return raw.to_0x_hex() if hasattr(raw, "to_0x_hex") else "0x" + raw.hex().removeprefix("0x")


class InvalidInputTests(TestCase):
    """Item 10 — malformed input is refused cleanly, never with a 500.

    A 500 means the server crashed on input someone else chose. Beyond looking broken, a
    stack trace can leak file paths, library versions and query structure — all useful to an
    attacker. Every one of these must return a 4xx with a readable message.
    """

    def setUp(self):
        self.client = APIClient()
        self.holder = User.objects.create_user(
            wallet_address="0xaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa", role=User.Role.HOLDER
        )
        self.issuer = User.objects.create_user(
            wallet_address="0xbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb", role=User.Role.ISSUER
        )
        self.verifier = User.objects.create_user(
            wallet_address="0xcccccccccccccccccccccccccccccccccccccccc", role=User.Role.VERIFIER
        )

    def test_no_endpoint_returns_a_server_error_for_bad_input(self):
        """Sweeps every write endpoint with deliberately hostile values.

        The inputs below cover the usual shapes of bad data: wrong types, empty values,
        oversized strings, and text that would matter if it were ever interpolated into a
        query or rendered as HTML.
        """
        hostile = [
            "", " ", "0x", "not-an-address", "0x123",
            "0x" + "z" * 40,                      # right length, invalid hex
            "x" * 5000,                           # far longer than any field allows
            "'; DROP TABLE accounts_user; --",    # only dangerous if SQL were built by hand
            "<script>alert(1)</script>",
            "../../etc/passwd",
            None, 12345, True, [], {},
        ]

        cases = [
            (self.holder, "/api/credentials/access/", "verifier_address"),
            (self.holder, "/api/credentials/access/revoke/", "verifier_address"),
            (self.issuer, "/api/credentials/prepare/", "holder_address"),
            (self.verifier, "/api/verification/verify/", "holder_address"),
        ]

        for user, url, field in cases:
            self.client.force_authenticate(user=user)
            for value in hostile:
                response = self.client.post(url, {field: value}, format="json")

                self.assertLess(
                    response.status_code, 500,
                    f"{url} returned {response.status_code} for {field}={value!r}",
                )
                self.assertGreaterEqual(response.status_code, 400)

    def test_a_response_never_contains_a_stack_trace(self):
        """Proves a rejection tells the user what to do, not how the server is built."""
        self.client.force_authenticate(user=self.verifier)

        response = self.client.post(
            "/api/verification/verify/", {"holder_address": "rubbish"}, format="json"
        )
        body = str(response.data).lower()

        for leak in ["traceback", "django/", "site-packages", ".py\", line", "select "]:
            self.assertNotIn(leak, body)

    def test_an_unknown_endpoint_returns_404_not_a_crash(self):
        self.client.force_authenticate(user=self.holder)

        self.assertEqual(self.client.get("/api/does/not/exist/").status_code, 404)


class RoleBoundaryTests(TestCase):
    """Items 1 and 2, from the application's side — every endpoint refuses the wrong role.

    WHY SWEEP EVERY ENDPOINT RATHER THAN TRUST THE ONES ALREADY TESTED?
        Because a permission class is easy to forget on a new view, and nothing fails
        loudly when you do — the endpoint simply becomes open. A sweep catches that, and it
        catches it for endpoints added after this file was written.
    """

    def setUp(self):
        self.client = APIClient()
        self.holder = User.objects.create_user(
            wallet_address="0xaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa", role=User.Role.HOLDER
        )
        self.issuer = User.objects.create_user(
            wallet_address="0xbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb", role=User.Role.ISSUER
        )
        self.verifier = User.objects.create_user(
            wallet_address="0xcccccccccccccccccccccccccccccccccccccccc", role=User.Role.VERIFIER
        )
        self.unassigned = User.objects.create_user(
            wallet_address="0xdddddddddddddddddddddddddddddddddddddddd"
        )

    def test_every_role_restricted_endpoint_refuses_the_wrong_role(self):
        # (url, method, the ONE role allowed)
        endpoints = [
            ("/api/identities/prepare/", "post", User.Role.HOLDER),
            ("/api/identities/register/", "post", User.Role.HOLDER),
            ("/api/credentials/verifiers/", "get", User.Role.HOLDER),
            ("/api/credentials/access/", "post", User.Role.HOLDER),
            ("/api/credentials/access/revoke/", "post", User.Role.HOLDER),
            ("/api/credentials/holders/", "get", User.Role.ISSUER),
            ("/api/credentials/prepare/", "post", User.Role.ISSUER),
            ("/api/credentials/issue/", "post", User.Role.ISSUER),
            ("/api/credentials/issued/", "get", User.Role.ISSUER),
            ("/api/verification/holders/", "get", User.Role.VERIFIER),
            ("/api/verification/verify/", "post", User.Role.VERIFIER),
            ("/api/verification/history/", "get", User.Role.VERIFIER),
        ]

        users = {
            User.Role.HOLDER: self.holder,
            User.Role.ISSUER: self.issuer,
            User.Role.VERIFIER: self.verifier,
        }

        for url, method, allowed_role in endpoints:
            for role, user in users.items():
                if role == allowed_role:
                    continue

                self.client.force_authenticate(user=user)
                response = getattr(self.client, method)(url, {}, format="json")

                self.assertEqual(
                    response.status_code, 403,
                    f"{role} got {response.status_code} from {url} (only {allowed_role} should pass)",
                )

    def test_an_unassigned_wallet_is_refused_everywhere(self):
        """Proves owning a wallet grants nothing until an administrator assigns a role.

        Authentication and authorization are separate: this user proved they control their
        private key, and can still do nothing.
        """
        for url in [
            "/api/identities/prepare/", "/api/credentials/prepare/",
            "/api/credentials/access/", "/api/verification/verify/",
        ]:
            self.client.force_authenticate(user=self.unassigned)

            self.assertEqual(self.client.post(url, {}, format="json").status_code, 403, url)

    def test_every_protected_endpoint_refuses_an_anonymous_caller(self):
        """Proves nothing is readable without a token.

        DRF defaults to IsAuthenticated project-wide, but a view can override it, so this
        confirms none of them accidentally has.
        """
        self.client.force_authenticate(user=None)

        for url in [
            "/api/auth/me/", "/api/blockchain/status/", "/api/ipfs/status/",
            "/api/identities/me/", "/api/credentials/", "/api/credentials/access/",
            "/api/verification/history/", "/api/verification/activity/",
        ]:
            self.assertEqual(self.client.get(url).status_code, 401, url)


class DataIsolationTests(TestCase):
    """No endpoint lets one user read another's records.

    THE STRUCTURAL POINT
        Every "my data" endpoint filters by request.user and takes NO parameter naming whose
        data to fetch. Reading someone else's is therefore not merely forbidden — it cannot
        be expressed in a request. These tests confirm that holds in practice.
    """

    def setUp(self):
        self.client = APIClient()
        self.alice = User.objects.create_user(
            wallet_address="0xaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa", role=User.Role.HOLDER
        )
        self.bob = User.objects.create_user(
            wallet_address="0xbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb", role=User.Role.HOLDER
        )
        issuer = User.objects.create_user(
            wallet_address="0xcccccccccccccccccccccccccccccccccccccccc", role=User.Role.ISSUER
        )
        verifier = User.objects.create_user(
            wallet_address="0xdddddddddddddddddddddddddddddddddddddddd", role=User.Role.VERIFIER
        )

        # Everything below belongs to Bob.
        Identity.objects.create(owner=self.bob, document_hash=DOC_HASH, ipfs_cid=FAKE_CID)
        Credential.objects.create(
            holder=self.bob, issuer=issuer, credential_type=CREDENTIAL_TYPE,
            credential_hash=CREDENTIAL_HASH, ipfs_cid=CREDENTIAL_CID,
        )
        from django.utils import timezone
        from datetime import timedelta
        AccessGrant.objects.create(
            holder=self.bob, verifier=verifier,
            expires_at=timezone.now() + timedelta(days=7),
        )

    def test_alice_sees_none_of_bobs_records(self):
        self.client.force_authenticate(user=self.alice)

        self.assertIsNone(self.client.get("/api/identities/me/").data["identity"])
        self.assertEqual(self.client.get("/api/credentials/").data["credentials"], [])
        self.assertEqual(self.client.get("/api/credentials/access/").data["grants"], [])
        self.assertEqual(self.client.get("/api/verification/activity/").data["activity"], [])


@unittest.skipUnless(ganache_is_running(), SKIP_REASON)
class DuplicateSubmissionTests(ChainSnapshotMixin, TestCase):
    """Item 9 — the same transaction must not be recorded twice.

    THIS IS WHERE THE REVIEW FOUND A REAL GAP.
        Registration refused a second submission because it checks whether an Identity row
        already exists. Revocation refused one because it checks whether the grant is already
        revoked. Granting was harmless because it uses update_or_create.

        Credential issuance had no such guard. Every check in confirm_issuance asks about the
        CHAIN — did the transaction succeed, was it from this issuer, does the anchored hash
        match — and all of them pass on a second submission, because the chain genuinely does
        contain that credential. The result was two database rows for one on-chain credential:
        the holder's credential list showed a duplicate, and the issuer's count was wrong.

        The fix is a uniqueness check on the transaction hash, which is the right key: one
        on-chain transaction issued one credential, so one transaction should produce at most
        one row.
    """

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
        for account in (cls.holder_account, cls.issuer_account):
            fund_account(cls.w3, account.address)

    def setUp(self):
        super().setUp()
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
            wallet_address=self.issuer_account.address.lower(), role=User.Role.ISSUER
        )

        self.send(
            self.contract.functions.registerIdentity(bytes.fromhex(DOC_HASH), FAKE_CID),
            self.holder_account,
        )
        self.w3.eth.wait_for_transaction_receipt(
            self.contract.functions.addIssuer(self.issuer_account.address).transact({"from": self.owner})
        )

        self.client = APIClient()
        self.client.force_authenticate(user=self.issuer)

    def tearDown(self):
        self.override.disable()
        blockchain.reset_connection()
        super().tearDown()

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

    def issuance_body(self, tx_hash):
        return {
            "holder_address": self.holder.wallet_address,
            "credential_type": CREDENTIAL_TYPE,
            "credential_data": {},
            "credential_hash": CREDENTIAL_HASH,
            "ipfs_cid": CREDENTIAL_CID,
            "signature": sign(self.issuer_account, build_credential_message(
                self.holder.wallet_address, CREDENTIAL_TYPE, CREDENTIAL_HASH)),
            "transaction_hash": tx_hash,
        }

    def test_the_same_issuance_transaction_cannot_be_recorded_twice(self):
        """THE GAP THIS REVIEW FOUND, now closed.

        The second submission is byte-identical to the first and every on-chain check still
        passes — which is exactly why a chain check alone was not enough here.
        """
        tx_hash = self.send(
            self.contract.functions.issueCredential(
                self.holder_account.address, bytes.fromhex(CREDENTIAL_HASH), CREDENTIAL_CID
            ),
            self.issuer_account,
        )
        body = self.issuance_body(tx_hash)

        first = self.client.post("/api/credentials/issue/", body, format="json")
        second = self.client.post("/api/credentials/issue/", body, format="json")

        self.assertEqual(first.status_code, 201)
        self.assertEqual(second.status_code, 400)
        self.assertEqual(Credential.objects.count(), 1)

    def test_registering_the_same_identity_transaction_twice_is_refused(self):
        """The equivalent for Flow A, which already had a guard."""
        holder_client = APIClient()
        holder_client.force_authenticate(user=self.holder)

        body = {
            "document_hash": DOC_HASH,
            "ipfs_cid": FAKE_CID,
            "transaction_hash": "0x" + "11" * 32,
        }

        # The identity row already exists from setUp, so even a valid transaction is refused.
        response = holder_client.post("/api/identities/register/", body, format="json")

        self.assertEqual(response.status_code, 400)
        self.assertEqual(Identity.objects.filter(owner=self.holder).count(), 1)

    def test_granting_twice_updates_rather_than_duplicating(self):
        """Proves Flow C is idempotent by design, not by accident.

        The contract allows a holder to grant again to extend or shorten a window, so the
        mirror uses update_or_create. Two submissions therefore leave one row, not two.
        """
        holder_client = APIClient()
        holder_client.force_authenticate(user=self.holder)

        verifier = User.objects.create_user(
            wallet_address=self.w3.eth.accounts[5].lower(), role=User.Role.VERIFIER
        )
        tx_hash = self.send(
            self.contract.functions.grantAccess(self.w3.eth.accounts[5], 24 * 60 * 60),
            self.holder_account,
        )
        body = {"verifier_address": verifier.wallet_address, "transaction_hash": tx_hash}

        holder_client.post("/api/credentials/access/", body, format="json")
        holder_client.post("/api/credentials/access/", body, format="json")

        self.assertEqual(AccessGrant.objects.count(), 1)
