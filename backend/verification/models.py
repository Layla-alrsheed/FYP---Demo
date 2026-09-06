"""
AuditLog — the activity history shown on every dashboard (Phase 12).

WHY DOES THE FYP REQUIRE THIS?
    One of the complaints about centralized identity systems in Chapter 1 of the thesis is
    that users "have no reliable mechanism to audit who has accessed their data". This table
    is the project's answer: every important action is recorded with who did it, what they
    did, when, and the blockchain transaction that proves it.
"""

from django.conf import settings
from django.db import models


class AuditLog(models.Model):
    """One recorded action. Rows are written, never edited or deleted."""

    class Action(models.TextChoices):
        # These cover the five FYP workflows plus the verification outcome.
        IDENTITY_REGISTERED = "IDENTITY_REGISTERED", "Identity registered"
        CREDENTIAL_ISSUED = "CREDENTIAL_ISSUED", "Credential issued"
        ACCESS_GRANTED = "ACCESS_GRANTED", "Access granted"
        ACCESS_REVOKED = "ACCESS_REVOKED", "Access revoked"
        VERIFICATION_ATTEMPTED = "VERIFICATION_ATTEMPTED", "Verification attempted"

    # Who performed the action. SET_NULL rather than CASCADE: if a user is deleted we still
    # want the history to survive, just with an empty actor. Deleting the evidence along with
    # the user would defeat the purpose of an audit log.
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        related_name="audit_logs",
    )

    # The other party, when there is one (the verifier who was granted access, the holder who
    # was verified). Optional, because registering an identity involves only one person.
    target = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="audit_logs_as_target",
    )

    action = models.CharField(max_length=32, choices=Action.choices)

    # A short human-readable line for the Activity table, e.g.
    # "Verification result: VERIFIED". Written for the user, not for a developer.
    detail = models.CharField(max_length=255, blank=True)

    # The proof on-chain, when the action involved a transaction. Verification attempts are
    # read-only so they have no transaction hash, which is why this can be blank.
    transaction_hash = models.CharField(max_length=66, blank=True)

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        # Newest first, so the dashboard's "Recent Activity" needs no extra sorting.
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.action} by {self.actor}"

    @classmethod
    def record(cls, actor, action, detail="", target=None, transaction_hash=""):
        """Write one log entry.

        Every place in the codebase that logs an action calls this one method, so the log
        stays consistent and there is a single place to change if the format evolves.
        """
        return cls.objects.create(
            actor=actor,
            action=action,
            detail=detail,
            target=target,
            transaction_hash=transaction_hash,
        )


class VerificationRecord(models.Model):
    """One verification attempt and its outcome — the verifier's history.

    WHY A SEPARATE MODEL, WHEN AuditLog ALREADY EXISTS?
        AuditLog is a free-text activity feed: "who did what, when". This needs to be
        queryable by RESULT — "show me the failed verifications" — and the history table
        needs the outcome as a proper field, not a phrase parsed out of a sentence.

        Storing the result inside AuditLog.detail and matching on strings would work until
        someone rewords the message, at which point the history would quietly break. A field
        with fixed choices cannot drift like that.

        Both are written on every verification: this row for the verifier's history, and an
        AuditLog entry for the general activity feed in Phase 12.

    WHY KEEP A RECORD OF FAILURES AT ALL?
        Because a rejected verification is evidence too. "This document did not match its
        blockchain hash" is exactly what a verifier would need to be able to show later. So
        every outcome is recorded, not just the successes.
    """

    class Result(models.TextChoices):
        # The five outcomes the FYP guide requires.
        VERIFIED = "VERIFIED", "Verified"
        NOT_VERIFIED = "NOT_VERIFIED", "Not verified"
        ACCESS_DENIED = "ACCESS_DENIED", "Access denied"
        CREDENTIAL_INVALID = "CREDENTIAL_INVALID", "Credential invalid"
        CREDENTIAL_REVOKED = "CREDENTIAL_REVOKED", "Credential revoked"

    verifier = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="verifications_performed",
    )
    holder = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="verifications_received",
    )

    # SET_NULL, not CASCADE: if a credential row is ever deleted we still want the record
    # that a verification happened. Destroying the evidence with the subject would defeat
    # the purpose of a history.
    credential = models.ForeignKey(
        "credentials.Credential",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="verifications",
    )

    # Copied at the time of verification so the history stays readable even if the
    # credential is later removed.
    credential_type = models.CharField(max_length=50, blank=True)

    result = models.CharField(max_length=32, choices=Result.choices)

    # A short human-readable explanation shown under the result, e.g. "The document hash
    # does not match the value recorded on the blockchain."
    reason = models.CharField(max_length=255, blank=True)

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.result} for {self.holder} by {self.verifier}"

    @property
    def is_verified(self):
        return self.result == self.Result.VERIFIED
