"""
Tests for the profile step — the name a user enters once a role has been assigned.

WHAT IS BEING PROVED HERE
    1. A Holder must give a first AND a last name.
    2. An Issuer / Verifier must give an institution name AND a type.
    3. A wallet with no role yet cannot complete a profile at all.
    4. display_name is DERIVED, so the UI and the database can never disagree.
    5. A Holder cannot use this endpoint to give itself an institution.
    6. The profile can be edited again later, and stays exactly one profile.

WHY DOES THIS MATTER FOR THE FYP?
    The dialog in React enforces the same rules, but the dialog runs on the user's own
    machine and can be edited. These tests are the evidence that the SERVER enforces them —
    the same "frontend is convenience, backend is security" argument used for RequireAuth
    and the JWT.
"""

from django.contrib.auth import get_user_model
from django.test import TestCase
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import RefreshToken

User = get_user_model()

PROFILE_URL = "/api/auth/profile/"


class ProfileEndpointTests(TestCase):
    def setUp(self):
        self.client = APIClient()

    def _sign_in(self, role):
        """Create a user with the given role and return an authenticated client.

        The signature dance is skipped on purpose: it has its own tests in test_auth.py, and
        repeating it here would be testing authentication again rather than the profile.
        """
        user = User.objects.create_user(
            wallet_address="0x" + "a1" * 20,
            role=role,
        )
        token = RefreshToken.for_user(user).access_token
        client = APIClient()
        client.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")
        return user, client

    # ---- Holder ------------------------------------------------------------------------

    def test_holder_saves_a_first_and_last_name(self):
        user, client = self._sign_in(User.Role.HOLDER)

        response = client.put(
            PROFILE_URL,
            {"first_name": "Sara", "last_name": "Ahmed"},
            format="json",
        )

        self.assertEqual(response.status_code, 200)

        user.refresh_from_db()
        self.assertEqual(user.first_name, "Sara")
        self.assertEqual(user.last_name, "Ahmed")
        # Derived, never typed — this is the point of sync_display_name().
        self.assertEqual(user.display_name, "Sara Ahmed")
        self.assertTrue(user.profile_completed)
        # The response is the user object the frontend stores, so it must already say the
        # profile is done — otherwise the dialog would reappear on the next render.
        self.assertTrue(response.json()["profile_completed"])

    def test_holder_must_give_both_names(self):
        user, client = self._sign_in(User.Role.HOLDER)

        response = client.put(PROFILE_URL, {"first_name": "Sara"}, format="json")

        self.assertEqual(response.status_code, 400)
        self.assertIn("last_name", response.json()["errors"])

        user.refresh_from_db()
        # A rejected submission must NOT mark the profile complete, or the user would be
        # locked out of the dialog with no name saved.
        self.assertFalse(user.profile_completed)

    def test_a_holder_cannot_claim_to_be_an_institution(self):
        """A modified frontend could send organization fields. They must be ignored."""
        user, client = self._sign_in(User.Role.HOLDER)

        response = client.put(
            PROFILE_URL,
            {
                "first_name": "Sara",
                "last_name": "Ahmed",
                "organization_name": "Ministry of Health",
                "organization_type": "GOVERNMENT",
            },
            format="json",
        )

        self.assertEqual(response.status_code, 200)
        user.refresh_from_db()
        self.assertEqual(user.organization_name, "")
        self.assertEqual(user.organization_type, "")
        self.assertEqual(user.display_name, "Sara Ahmed")

    # ---- Issuer and Verifier -----------------------------------------------------------

    def test_issuer_saves_an_institution_and_type(self):
        user, client = self._sign_in(User.Role.ISSUER)

        response = client.put(
            PROFILE_URL,
            {"organization_name": "Ministry of Health", "organization_type": "GOVERNMENT"},
            format="json",
        )

        self.assertEqual(response.status_code, 200)

        user.refresh_from_db()
        self.assertEqual(user.organization_name, "Ministry of Health")
        self.assertEqual(user.organization_type, User.OrganizationType.GOVERNMENT)
        self.assertEqual(user.display_name, "Ministry of Health")
        # The readable label the UI shows next to the name.
        self.assertEqual(user.organization_type_label, "Government")

    def test_verifier_must_choose_a_type(self):
        _, client = self._sign_in(User.Role.VERIFIER)

        response = client.put(
            PROFILE_URL,
            {"organization_name": "Acme Bank"},
            format="json",
        )

        self.assertEqual(response.status_code, 400)
        self.assertIn("organization_type", response.json()["errors"])

    def test_an_unknown_institution_type_is_rejected(self):
        _, client = self._sign_in(User.Role.VERIFIER)

        response = client.put(
            PROFILE_URL,
            {"organization_name": "Acme Bank", "organization_type": "CHARITY"},
            format="json",
        )

        self.assertEqual(response.status_code, 400)

    # ---- Role and authentication rules -------------------------------------------------

    def test_a_wallet_without_a_role_cannot_complete_a_profile(self):
        """There is nothing to ask yet — we do not know if this wallet is a person or a body."""
        _, client = self._sign_in(User.Role.UNASSIGNED)

        response = client.put(
            PROFILE_URL,
            {"first_name": "Sara", "last_name": "Ahmed"},
            format="json",
        )

        self.assertEqual(response.status_code, 400)

    def test_the_endpoint_rejects_anonymous_requests(self):
        response = self.client.put(
            PROFILE_URL,
            {"first_name": "Sara", "last_name": "Ahmed"},
            format="json",
        )

        self.assertEqual(response.status_code, 401)

    # ---- Editing later -----------------------------------------------------------------

    def test_the_profile_can_be_corrected_later(self):
        user, client = self._sign_in(User.Role.HOLDER)

        client.put(PROFILE_URL, {"first_name": "Sara", "last_name": "Ahmd"}, format="json")
        client.put(PROFILE_URL, {"first_name": "Sara", "last_name": "Ahmed"}, format="json")

        user.refresh_from_db()
        self.assertEqual(user.display_name, "Sara Ahmed")
        # PUT replaces the profile; it never creates a second user or a second profile row.
        self.assertEqual(User.objects.count(), 1)
