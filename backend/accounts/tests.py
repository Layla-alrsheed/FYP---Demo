"""
Phase 1 tests — the foundation.

WHAT DOES A TEST PROVE?
    Each test below states one fact about the system and then checks it. If someone later
    changes the code and breaks that fact, the test fails and tells them. Run them with:

        venv\\Scripts\\python.exe manage.py test

    Django creates a temporary empty database for the tests and deletes it afterwards, so
    running tests never touches db.sqlite3 or your demo data.
"""

from django.contrib.auth import get_user_model
from django.db import IntegrityError
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from credentials.models import AccessGrant, Credential
from identities.models import Identity
from verification.models import AuditLog

# get_user_model() returns whatever AUTH_USER_MODEL points at. Using it instead of importing
# User directly is the Django convention — the test keeps working even if the model moves.
User = get_user_model()


class UserModelTests(TestCase):
    """Proves the wallet-based user model behaves the way the FYP requires."""

    def test_user_is_created_with_a_wallet_and_no_password(self):
        """A user is identified by a wallet address and cannot log in with a password."""
        user = User.objects.create_user(wallet_address="0xABCDEF0123456789ABCDEF0123456789ABCDEF01")

        self.assertEqual(user.role, User.Role.UNASSIGNED)
        # has_usable_password() is False because create_user() called set_unusable_password().
        # This is the check that proves there is no password login path into the system.
        self.assertFalse(user.has_usable_password())

    def test_wallet_address_is_stored_lowercase(self):
        """Proves 0xABC... and 0xabc... are treated as the SAME account.

        Ethereum addresses are case-insensitive. Without this normalisation a user who
        connected with a checksummed address would get a second, duplicate account.
        """
        user = User.objects.create_user(wallet_address="0xABCDEF0123456789ABCDEF0123456789ABCDEF01")
        self.assertEqual(user.wallet_address, "0xabcdef0123456789abcdef0123456789abcdef01")

    def test_two_users_cannot_share_a_wallet_address(self):
        """Proves the database itself enforces one-wallet-one-account.

        This matters for security: if two accounts could share an address, signing in with
        that wallet would be ambiguous.
        """
        User.objects.create_user(wallet_address="0x1111111111111111111111111111111111111111")

        with self.assertRaises(IntegrityError):
            User.objects.create_user(wallet_address="0x1111111111111111111111111111111111111111")

    def test_short_address_is_the_display_format(self):
        """Proves the UI's shortened address format ('0x71a3...9a92') is produced correctly."""
        user = User.objects.create_user(wallet_address="0x71A3000000000000000000000000000000009A92")
        self.assertEqual(user.short_address, "0x71a3...9a92")

    def test_every_role_from_the_fyp_specification_exists(self):
        """Proves the three SSI roles from the thesis are all available."""
        roles = [choice[0] for choice in User.Role.choices]
        self.assertIn("HOLDER", roles)
        self.assertIn("ISSUER", roles)
        self.assertIn("VERIFIER", roles)


class ModelRelationshipTests(TestCase):
    """Proves the five models can be created and are correctly linked to each other."""

    def setUp(self):
        # setUp runs before EACH test, giving every test a clean, identical starting point.
        self.holder = User.objects.create_user(
            wallet_address="0xaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa", role=User.Role.HOLDER
        )
        self.issuer = User.objects.create_user(
            wallet_address="0xbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb", role=User.Role.ISSUER
        )
        self.verifier = User.objects.create_user(
            wallet_address="0xcccccccccccccccccccccccccccccccccccccccc", role=User.Role.VERIFIER
        )

    def test_identity_belongs_to_its_owner(self):
        identity = Identity.objects.create(
            owner=self.holder,
            document_hash="a" * 64,          # a SHA-256 hex digest is always 64 characters
            ipfs_cid="QmTestCid123",
            document_type="National ID",
        )
        # The reverse accessor defined by related_name="identity" works both ways.
        self.assertEqual(identity.owner, self.holder)
        self.assertEqual(self.holder.identity, identity)

    def test_credential_links_a_holder_and_an_issuer(self):
        credential = Credential.objects.create(
            holder=self.holder,
            issuer=self.issuer,
            credential_type="Student ID",
            credential_data={"student_number": "44012345"},
            credential_hash="b" * 64,
            ipfs_cid="QmCredCid456",
        )
        self.assertEqual(credential.status, Credential.Status.VALID)
        self.assertEqual(self.holder.credentials.count(), 1)
        self.assertEqual(self.issuer.issued_credentials.count(), 1)
        # JSONField round-trips a Python dict without us having to serialise it by hand.
        self.assertEqual(credential.credential_data["student_number"], "44012345")

    def test_a_fresh_grant_is_active(self):
        grant = AccessGrant.objects.create(
            holder=self.holder,
            verifier=self.verifier,
            expires_at=timezone.now() + timezone.timedelta(days=7),
        )
        self.assertTrue(grant.is_active)
        self.assertEqual(grant.display_status, "Active")

    def test_a_revoked_grant_is_not_active(self):
        """Proves Flow E's rule: revoking must immediately invalidate the permission."""
        grant = AccessGrant.objects.create(
            holder=self.holder,
            verifier=self.verifier,
            expires_at=timezone.now() + timezone.timedelta(days=7),
            revoked=True,
        )
        self.assertFalse(grant.is_active)
        self.assertEqual(grant.display_status, "Revoked")

    def test_an_expired_grant_is_not_active(self):
        """Proves time-limited access really does lapse on its own.

        The expiry is in the PAST, and the grant was never revoked — so only the date check
        can make this fail. That is exactly the "expired access" case the FYP must handle.
        """
        grant = AccessGrant.objects.create(
            holder=self.holder,
            verifier=self.verifier,
            expires_at=timezone.now() - timezone.timedelta(days=1),
        )
        self.assertFalse(grant.is_active)
        self.assertEqual(grant.display_status, "Expired")

    def test_audit_log_records_an_action(self):
        log = AuditLog.record(
            actor=self.holder,
            action=AuditLog.Action.IDENTITY_REGISTERED,
            detail="Identity registered on the blockchain",
            transaction_hash="0x" + "d" * 64,
        )
        self.assertEqual(AuditLog.objects.count(), 1)
        self.assertEqual(log.actor, self.holder)

    def test_audit_log_survives_the_deletion_of_its_actor(self):
        """Proves history is not erased when a user is removed.

        The actor becomes empty, but the record of what happened remains. If we had used
        CASCADE instead of SET_NULL, deleting a user would quietly destroy the evidence.
        """
        AuditLog.record(actor=self.holder, action=AuditLog.Action.IDENTITY_REGISTERED)
        self.holder.delete()

        self.assertEqual(AuditLog.objects.count(), 1)
        self.assertIsNone(AuditLog.objects.first().actor)


class HealthEndpointTests(TestCase):
    """Proves the REST API layer actually responds — the Phase 1 gate."""

    def setUp(self):
        self.client = APIClient()

    def test_health_endpoint_responds_without_logging_in(self):
        response = self.client.get("/api/health/")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["status"], "ok")

    def test_health_endpoint_reports_configuration_without_leaking_secrets(self):
        """Proves the response says WHETHER things are configured, not what the values are."""
        response = self.client.get("/api/health/")

        self.assertIn("contract_configured", response.data)
        self.assertIn("ipfs_configured", response.data)
        # The actual secrets must never appear in an API response.
        self.assertNotIn("PINATA_JWT", str(response.data))

    def test_protected_endpoints_reject_anonymous_requests_by_default(self):
        """Proves the 'closed by default' permission setting is really in effect.

        /api/admin-only/ does not exist, so this asks a different question: it confirms the
        default permission class is IsAuthenticated by checking a real protected route once
        one exists. For now we assert the setting itself.
        """
        from django.conf import settings

        self.assertIn(
            "rest_framework.permissions.IsAuthenticated",
            settings.REST_FRAMEWORK["DEFAULT_PERMISSION_CLASSES"],
        )
