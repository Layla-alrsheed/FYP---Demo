"""
Phase 12 tests — the activity log.

The point of this phase is a specific claim from Chapter 1 of the thesis: centralized
identity systems fail because individuals "have no reliable mechanism to audit who has
accessed their data". These tests prove this system gives them one — a holder sees every
verification attempt made against them, by whom, and with what result, even though the
holder was not the one who performed it.

No blockchain is needed here: the audit rows are written by the earlier flows, and this phase
only reads them back.
"""

from django.contrib.auth import get_user_model
from django.test import TestCase
from rest_framework.test import APIClient

from credentials.models import Credential
from verification.models import AuditLog

User = get_user_model()


class ActivityFeedTests(TestCase):
    """Whose activity a user sees, and how it is worded."""

    def setUp(self):
        self.client = APIClient()

        self.holder = User.objects.create_user(
            wallet_address="0xaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa", role=User.Role.HOLDER
        )
        self.issuer = User.objects.create_user(
            wallet_address="0xbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb",
            role=User.Role.ISSUER, display_name="University of Example",
        )
        self.verifier = User.objects.create_user(
            wallet_address="0xcccccccccccccccccccccccccccccccccccccccc",
            role=User.Role.VERIFIER, display_name="Company B",
        )
        self.stranger = User.objects.create_user(
            wallet_address="0xdddddddddddddddddddddddddddddddddddddddd", role=User.Role.HOLDER
        )

        # One entry for each of the five workflows, exactly as the real flows write them.
        AuditLog.record(
            actor=self.holder, action=AuditLog.Action.IDENTITY_REGISTERED,
            detail="Identity registered (National ID)", transaction_hash="0x" + "a" * 64,
        )
        AuditLog.record(
            actor=self.issuer, target=self.holder, action=AuditLog.Action.CREDENTIAL_ISSUED,
            detail="Student ID issued to 0xaaaa...aaaa", transaction_hash="0x" + "b" * 64,
        )
        AuditLog.record(
            actor=self.holder, target=self.verifier, action=AuditLog.Action.ACCESS_GRANTED,
            detail="Access granted to 0xcccc...cccc until 15 Sep 2026",
            transaction_hash="0x" + "c" * 64,
        )
        AuditLog.record(
            actor=self.verifier, target=self.holder,
            action=AuditLog.Action.VERIFICATION_ATTEMPTED, detail="Verification result: VERIFIED",
        )
        AuditLog.record(
            actor=self.holder, target=self.verifier, action=AuditLog.Action.ACCESS_REVOKED,
            detail="Access revoked from 0xcccc...cccc", transaction_hash="0x" + "d" * 64,
        )

        # Noise belonging to somebody else entirely — must never appear in anyone's feed here.
        AuditLog.record(
            actor=self.stranger, action=AuditLog.Action.IDENTITY_REGISTERED,
            detail="Identity registered (Passport)",
        )

    def activity_for(self, user):
        self.client.force_authenticate(user=user)
        return self.client.get("/api/verification/activity/").data

    # -- access ---------------------------------------------------------------------------

    def test_the_activity_log_requires_authentication(self):
        self.assertEqual(self.client.get("/api/verification/activity/").status_code, 401)

    def test_every_role_can_read_their_own_activity(self):
        """Proves the log is not restricted to one role.

        A holder, an issuer and a verifier all have a history worth reading, and each sees
        their own.
        """
        for user in (self.holder, self.issuer, self.verifier):
            self.client.force_authenticate(user=user)
            self.assertEqual(self.client.get("/api/verification/activity/").status_code, 200)

    def test_a_user_never_sees_someone_elses_unrelated_activity(self):
        """PROVES ACTIVITY DOES NOT LEAK BETWEEN ACCOUNTS.

        The stranger's registration involves neither the holder nor anyone connected to them,
        so it must be absent. The endpoint takes no parameter naming whose log to read, so
        asking for another person's cannot even be expressed.
        """
        descriptions = [e["description"] for e in self.activity_for(self.holder)["activity"]]

        self.assertFalse(any("Passport" in d for d in descriptions))
        # Five entries involve the holder (registration, issuance, grant, verification,
        # revocation); the stranger's sixth is correctly absent.
        self.assertEqual(self.activity_for(self.holder)["total"], 5)
        self.assertEqual(AuditLog.objects.count(), 6)

    # -- the point of the phase --------------------------------------------------------------

    def test_a_holder_sees_verification_attempts_made_against_them(self):
        """THE CLAIM THIS PHASE EXISTS TO PROVE.

        Chapter 1 of the thesis criticises centralized systems because users "have no
        reliable mechanism to audit who has accessed their data".

        The holder did not perform this verification — the verifier did. It still appears in
        the holder's log, naming who looked and what the answer was. That is the mechanism
        the thesis says is missing elsewhere.
        """
        entries = self.activity_for(self.holder)["activity"]

        verification = next(e for e in entries if e["action"] == "VERIFICATION_ATTEMPTED")

        self.assertIn("Company B", verification["description"])
        self.assertIn("verified your identity", verification["description"])
        self.assertIn("VERIFIED", verification["description"])
        self.assertFalse(verification["is_own_action"])

    def test_all_five_workflows_appear_in_the_holders_log(self):
        """THE PHASE 12 GATE, as the FYP guide states it.

        Registration, issuance, granting, verification and revocation — every one of the
        project's five workflows leaves a trace the holder can read.
        """
        actions = {e["action"] for e in self.activity_for(self.holder)["activity"]}

        self.assertEqual(actions, {
            "IDENTITY_REGISTERED",
            "CREDENTIAL_ISSUED",
            "ACCESS_GRANTED",
            "VERIFICATION_ATTEMPTED",
            "ACCESS_REVOKED",
        })

    # -- wording ---------------------------------------------------------------------------

    def test_the_same_event_is_worded_for_whoever_is_reading_it(self):
        """PROVES THE DESCRIPTION IS RELATIVE TO THE READER.

        One verification row. To the verifier it reads "You verified ..."; to the holder,
        "Company B verified your identity". Showing the actor's wording to the target would
        read as nonsense — the holder would be told a result with no hint that somebody had
        looked at *them*.
        """
        holder_view = next(
            e for e in self.activity_for(self.holder)["activity"]
            if e["action"] == "VERIFICATION_ATTEMPTED"
        )
        verifier_view = next(
            e for e in self.activity_for(self.verifier)["activity"]
            if e["action"] == "VERIFICATION_ATTEMPTED"
        )

        self.assertTrue(holder_view["description"].startswith("Company B verified your identity"))
        self.assertTrue(verifier_view["description"].startswith("You verified"))
        self.assertNotEqual(holder_view["description"], verifier_view["description"])

    def test_own_actions_are_distinguished_from_things_done_to_you(self):
        """Proves the UI can tell the two apart — the distinction that matters on an audit page."""
        entries = self.activity_for(self.holder)["activity"]

        registration = next(e for e in entries if e["action"] == "IDENTITY_REGISTERED")
        issuance = next(e for e in entries if e["action"] == "CREDENTIAL_ISSUED")

        self.assertTrue(registration["is_own_action"])
        self.assertEqual(registration["description"], "You registered your identity")

        self.assertFalse(issuance["is_own_action"])
        self.assertIn("University of Example issued you", issuance["description"])

    def test_an_issuer_sees_what_they_issued_from_their_own_side(self):
        entries = self.activity_for(self.issuer)["activity"]

        issuance = next(e for e in entries if e["action"] == "CREDENTIAL_ISSUED")

        self.assertTrue(issuance["is_own_action"])
        self.assertTrue(issuance["description"].startswith("You issued"))

    def test_the_transaction_hash_is_included_where_there_is_one(self):
        """Proves each on-chain action links back to its proof.

        A verification attempt is read-only, so it has no transaction — which is itself worth
        showing correctly rather than displaying an empty hash.
        """
        entries = self.activity_for(self.holder)["activity"]

        granted = next(e for e in entries if e["action"] == "ACCESS_GRANTED")
        verified = next(e for e in entries if e["action"] == "VERIFICATION_ATTEMPTED")

        self.assertTrue(granted["transaction_hash"].startswith("0x"))
        self.assertEqual(verified["transaction_hash"], "")

    # -- ordering and paging -----------------------------------------------------------------

    def test_the_newest_entry_comes_first(self):
        """Proves a dashboard's "recent activity" really is the recent activity."""
        entries = self.activity_for(self.holder)["activity"]

        timestamps = [e["created_at"] for e in entries]
        self.assertEqual(timestamps, sorted(timestamps, reverse=True))

    def test_limit_shortens_the_list_but_not_the_total(self):
        """Proves a dashboard can show "5 of 23" honestly.

        The `total` must stay the full count, or the card would claim the user has only as
        much history as it happens to be displaying.
        """
        self.client.force_authenticate(user=self.holder)

        response = self.client.get("/api/verification/activity/?limit=2")

        self.assertEqual(len(response.data["activity"]), 2)
        self.assertEqual(response.data["total"], 5)

    def test_a_nonsense_limit_is_ignored_rather_than_crashing(self):
        self.client.force_authenticate(user=self.holder)

        response = self.client.get("/api/verification/activity/?limit=abc")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.data["activity"]), 5)

    def test_a_user_with_no_activity_gets_an_empty_list(self):
        quiet_user = User.objects.create_user(
            wallet_address="0xeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeee", role=User.Role.HOLDER
        )

        response = self.activity_for(quiet_user)

        self.assertEqual(response["activity"], [])
        self.assertEqual(response["total"], 0)

    def test_the_log_survives_deletion_of_the_other_party(self):
        """Proves history is not destroyed when an account is removed.

        The AuditLog uses SET_NULL, so the entry remains with an empty actor. The description
        falls back to a neutral phrase rather than crashing or printing "None".
        """
        self.issuer.delete()

        entries = self.activity_for(self.holder)["activity"]
        issuance = next(e for e in entries if e["action"] == "CREDENTIAL_ISSUED")

        self.assertIn("removed account", issuance["description"].lower())
        self.assertIsNone(issuance["actor_address"])


class ActivityIsReadOnlyTests(TestCase):
    """The log records; it is never edited."""

    def setUp(self):
        self.client = APIClient()
        self.user = User.objects.create_user(
            wallet_address="0xaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa", role=User.Role.HOLDER
        )

    def test_the_endpoint_rejects_writes(self):
        """Proves an audit log cannot be added to or altered through the API.

        A log that could be edited would not be evidence of anything.
        """
        self.client.force_authenticate(user=self.user)

        for method in (self.client.post, self.client.put, self.client.delete):
            response = method("/api/verification/activity/")
            self.assertEqual(response.status_code, 405, f"{method.__name__} was allowed")
