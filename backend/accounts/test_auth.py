"""
Phase 3 tests — MetaMask wallet authentication.

HOW CAN WE TEST THIS WITHOUT A BROWSER OR METAMASK?
    MetaMask is just a program that holds a private key and signs with it. eth_account can
    do exactly the same thing from Python. So each test creates a throwaway wallet, signs
    the message the way MetaMask would, and sends the result to the API.

    This is genuinely the same cryptography the real extension uses — not a mock or a stub.
    That is what makes these tests meaningful evidence.

THE FOUR SCENARIOS THE FYP GUIDE REQUIRES
    1. A valid signature succeeds.
    2. An invalid signature fails.
    3. A reused nonce fails.          ← replay protection
    4. The wrong wallet fails.
"""

from datetime import timedelta

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.utils import timezone
from eth_account import Account
from eth_account.messages import encode_defunct
from rest_framework.test import APIClient

from .models import AuthNonce
from .services import build_login_message

User = get_user_model()


def sign_message(account, message):
    """Sign text with a private key, exactly as MetaMask's personal_sign does.

    encode_defunct adds the "\\x19Ethereum Signed Message:\\n" prefix that makes a signed
    message impossible to reuse as a signed transaction. MetaMask adds the same prefix,
    which is why a signature made here verifies identically to one made in the browser.
    """
    signed = account.sign_message(encode_defunct(text=message))

    # hexbytes changed .hex() between major versions: v1 returned "0x...", v2 returns bare
    # hex. Handling both keeps the tests working regardless of which is installed.
    raw = signed.signature
    return raw.to_0x_hex() if hasattr(raw, "to_0x_hex") else "0x" + raw.hex().removeprefix("0x")


class WalletAuthenticationTests(TestCase):
    """The login flow, end to end, through the real HTTP API."""

    def setUp(self):
        self.client = APIClient()
        # A fresh random wallet for each test — the same thing MetaMask does when you
        # create an account, just without the browser.
        self.account = Account.create()
        self.address = self.account.address.lower()

    def request_nonce(self, address=None):
        """Helper: perform step 1 and return the message the wallet must sign."""
        response = self.client.get("/api/auth/nonce/", {"wallet_address": address or self.address})
        self.assertEqual(response.status_code, 200)
        return response.data["message"]

    # ---- 1. The happy path ------------------------------------------------------------

    def test_a_valid_signature_logs_the_user_in(self):
        """Proves the core claim: signing with the wallet's key proves ownership.

        Nothing secret crosses the network. The private key never leaves the account object,
        exactly as it never leaves MetaMask.
        """
        message = self.request_nonce()
        signature = sign_message(self.account, message)

        response = self.client.post(
            "/api/auth/login/",
            {"wallet_address": self.address, "signature": signature},
            format="json",
        )

        self.assertEqual(response.status_code, 200)
        # A JWT pair was issued...
        self.assertIn("access", response.data)
        self.assertIn("refresh", response.data)
        # ...and it belongs to the wallet that signed.
        self.assertEqual(response.data["user"]["wallet_address"], self.address)

    def test_first_login_creates_an_account_with_no_role(self):
        """Proves a new wallet is registered automatically but cannot do anything yet.

        This is the admin-assigns-roles decision in action: authentication and authorization
        are separate. Proving you own a wallet does NOT grant you permission to use the
        system.
        """
        self.assertEqual(User.objects.filter(wallet_address=self.address).count(), 0)

        message = self.request_nonce()
        response = self.client.post(
            "/api/auth/login/",
            {"wallet_address": self.address, "signature": sign_message(self.account, message)},
            format="json",
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["user"]["role"], "UNASSIGNED")

    def test_logging_in_twice_reuses_the_same_account(self):
        """Proves one wallet stays one account — a second login does not create a duplicate."""
        for _ in range(2):
            message = self.request_nonce()
            response = self.client.post(
                "/api/auth/login/",
                {"wallet_address": self.address, "signature": sign_message(self.account, message)},
                format="json",
            )
            self.assertEqual(response.status_code, 200)

        self.assertEqual(User.objects.filter(wallet_address=self.address).count(), 1)

    # ---- 2. An invalid signature ------------------------------------------------------

    def test_a_forged_signature_is_rejected(self):
        """Proves random bytes cannot pass as a signature.

        Producing a signature that recovers to a chosen address requires that address's
        private key. Without it, guessing is computationally hopeless.
        """
        self.request_nonce()

        response = self.client.post(
            "/api/auth/login/",
            {"wallet_address": self.address, "signature": "0x" + "ab" * 65},
            format="json",
        )

        self.assertEqual(response.status_code, 401)

    def test_a_signature_over_different_text_is_rejected(self):
        """Proves the signature is bound to the exact message, not just to the wallet.

        This wallet is real and the signature is real — but it was made over the wrong text.
        Without this check, a signature harvested from any other site could be replayed here
        as a login.
        """
        self.request_nonce()
        wrong_signature = sign_message(self.account, "Some entirely different message")

        response = self.client.post(
            "/api/auth/login/",
            {"wallet_address": self.address, "signature": wrong_signature},
            format="json",
        )

        self.assertEqual(response.status_code, 401)

    # ---- 3. Replay protection ----------------------------------------------------------

    def test_the_same_signature_cannot_be_used_twice(self):
        """THE REPLAY ATTACK TEST — the reason nonces exist at all.

        Imagine an attacker captures a valid signature. They cannot forge a new one, but
        could they simply send the captured one again?

        No. The nonce was marked used on the first login, so the second attempt finds no
        valid challenge and is refused. This is why each login must be unique.
        """
        message = self.request_nonce()
        signature = sign_message(self.account, message)
        credentials = {"wallet_address": self.address, "signature": signature}

        first = self.client.post("/api/auth/login/", credentials, format="json")
        self.assertEqual(first.status_code, 200)

        # The identical, genuine signature, sent a second time.
        second = self.client.post("/api/auth/login/", credentials, format="json")
        self.assertEqual(second.status_code, 401)

    def test_the_nonce_is_marked_used_after_a_successful_login(self):
        """Proves the mechanism behind the test above, at the database level."""
        message = self.request_nonce()
        self.client.post(
            "/api/auth/login/",
            {"wallet_address": self.address, "signature": sign_message(self.account, message)},
            format="json",
        )

        self.assertTrue(AuthNonce.objects.get(wallet_address=self.address).used)

    def test_login_without_requesting_a_nonce_fails(self):
        """Proves a signature alone is not enough — it must answer a challenge WE issued."""
        message = build_login_message(self.address, "a-nonce-the-server-never-created")

        response = self.client.post(
            "/api/auth/login/",
            {"wallet_address": self.address, "signature": sign_message(self.account, message)},
            format="json",
        )

        self.assertEqual(response.status_code, 401)

    def test_an_expired_nonce_is_rejected(self):
        """Proves a challenge does not stay valid forever.

        We cannot wait five minutes in a test, so we move the nonce's creation time into the
        past instead — which is exactly the situation the code must detect.
        """
        self.request_nonce()

        auth_nonce = AuthNonce.objects.get(wallet_address=self.address)
        auth_nonce.created_at = timezone.now() - timedelta(minutes=10)
        auth_nonce.save(update_fields=["created_at"])

        message = build_login_message(self.address, auth_nonce.nonce)
        response = self.client.post(
            "/api/auth/login/",
            {"wallet_address": self.address, "signature": sign_message(self.account, message)},
            format="json",
        )

        self.assertEqual(response.status_code, 401)

    # ---- 4. The wrong wallet -----------------------------------------------------------

    def test_signing_with_a_different_wallet_is_rejected(self):
        """Proves you cannot log in AS someone else.

        The attacker signs a perfectly valid signature — with their own key — while claiming
        to be the victim's address. Recovery returns the attacker's address, the comparison
        fails, and the login is refused.

        This is the check that makes wallet login trustworthy: the claimed identity and the
        proven identity must be the same.
        """
        victim_address = self.address
        attacker = Account.create()

        message = self.request_nonce(victim_address)
        attacker_signature = sign_message(attacker, message)

        response = self.client.post(
            "/api/auth/login/",
            {"wallet_address": victim_address, "signature": attacker_signature},
            format="json",
        )

        self.assertEqual(response.status_code, 401)
        # And no account was created for the victim as a side effect.
        self.assertEqual(User.objects.filter(wallet_address=victim_address).count(), 0)

    # ---- Input validation ---------------------------------------------------------------

    def test_a_malformed_wallet_address_is_rejected(self):
        """Proves bad input produces a clear 400, not a crash deeper in the code."""
        for bad_address in ["not-an-address", "0x123", "", "71a3" * 10]:
            response = self.client.get("/api/auth/nonce/", {"wallet_address": bad_address})
            self.assertEqual(response.status_code, 400, f"accepted bad address: {bad_address!r}")

    def test_login_without_a_signature_is_rejected(self):
        response = self.client.post(
            "/api/auth/login/", {"wallet_address": self.address}, format="json"
        )
        self.assertEqual(response.status_code, 400)

    def test_the_error_message_does_not_reveal_why_login_failed(self):
        """Proves failures are indistinguishable from the outside.

        A forged signature and a never-issued nonce are different problems, but they return
        the same reply. Telling an attacker which part of their attempt was wrong would help
        them refine the next one.
        """
        self.request_nonce()
        forged = self.client.post(
            "/api/auth/login/",
            {"wallet_address": self.address, "signature": "0x" + "cd" * 65},
            format="json",
        )

        other = Account.create()
        no_nonce = self.client.post(
            "/api/auth/login/",
            {
                "wallet_address": other.address.lower(),
                "signature": sign_message(other, "anything"),
            },
            format="json",
        )

        self.assertEqual(forged.data["message"], no_nonce.data["message"])


class AuthenticatedEndpointTests(TestCase):
    """Proves the JWT actually protects the endpoints behind it."""

    def setUp(self):
        self.client = APIClient()
        self.account = Account.create()
        self.address = self.account.address.lower()

    def log_in(self):
        """Complete the whole flow and return the access token."""
        message = self.client.get(
            "/api/auth/nonce/", {"wallet_address": self.address}
        ).data["message"]

        response = self.client.post(
            "/api/auth/login/",
            {"wallet_address": self.address, "signature": sign_message(self.account, message)},
            format="json",
        )
        return response.data["access"]

    def test_me_requires_a_token(self):
        """Proves a protected endpoint really is closed to anonymous requests."""
        response = self.client.get("/api/auth/me/")
        self.assertEqual(response.status_code, 401)

    def test_me_returns_the_signed_in_user(self):
        token = self.log_in()

        response = self.client.get("/api/auth/me/", HTTP_AUTHORIZATION=f"Bearer {token}")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["wallet_address"], self.address)

    def test_a_tampered_token_is_rejected(self):
        """Proves the JWT signature is what makes the token trustworthy.

        We change one character of the token. Because it is signed with the server's
        SECRET_KEY, any edit breaks the signature — so a user cannot promote themselves by
        editing their own token.
        """
        token = self.log_in()
        tampered = token[:-4] + ("aaaa" if not token.endswith("aaaa") else "bbbb")

        response = self.client.get("/api/auth/me/", HTTP_AUTHORIZATION=f"Bearer {tampered}")

        self.assertEqual(response.status_code, 401)

    def test_me_reflects_a_role_changed_by_the_administrator(self):
        """Proves why the frontend re-reads /me/ instead of trusting its saved copy.

        The admin assigns a role after the user has already signed in. The next call to
        /me/ must show the new role, otherwise the user would stay stuck on the "pending
        approval" screen until their token expired.
        """
        token = self.log_in()

        user = User.objects.get(wallet_address=self.address)
        user.role = User.Role.HOLDER
        user.save(update_fields=["role"])

        response = self.client.get("/api/auth/me/", HTTP_AUTHORIZATION=f"Bearer {token}")

        self.assertEqual(response.data["role"], "HOLDER")

    def test_the_user_response_never_includes_password_fields(self):
        """Proves the serializer's allowlist keeps sensitive fields off the wire."""
        token = self.log_in()
        response = self.client.get("/api/auth/me/", HTTP_AUTHORIZATION=f"Bearer {token}")

        for forbidden in ["password", "is_superuser", "is_staff", "user_permissions"]:
            self.assertNotIn(forbidden, response.data)
