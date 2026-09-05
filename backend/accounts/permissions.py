"""
Role-based permissions.

WHAT IS A DRF PERMISSION CLASS?
    A small object with one job: answer "is this request allowed?" before the view runs. If
    it returns False, DRF replies 403 and the view's code is never reached.

WHY DO THESE MATTER MORE THAN THE FRONTEND'S CHECKS?
    React also hides pages a role should not see (the route guard in App.jsx). That is a
    CONVENIENCE — it stops a user wandering into a screen that would not work for them.

    It is NOT security. Anyone can edit JavaScript in their own browser, or skip the browser
    entirely and call the API with curl. These classes are the real enforcement, because
    they run on the server where the user has no control.

    Students should be ready to state this clearly: frontend checks improve the experience,
    backend checks provide the security.
"""

from rest_framework.permissions import BasePermission

from .models import User


class HasRole(BasePermission):
    """Base class — subclasses set `required_role`."""

    required_role = None

    # Shown to the user when the check fails. Written in plain language, because DRF puts
    # this straight into the 403 response body.
    message = "Your account does not have permission to perform this action."

    def has_permission(self, request, view):
        user = request.user

        # IsAuthenticated normally runs first, but a permission class must never assume
        # another one did its job — an anonymous user has no .role attribute at all.
        if not user or not user.is_authenticated:
            return False

        return user.role == self.required_role


class IsHolder(HasRole):
    """Only a Holder may register an identity, grant access, or revoke it."""

    required_role = User.Role.HOLDER
    message = "Only a holder can perform this action."


class IsIssuer(HasRole):
    """Only an Issuer may issue credentials.

    IMPORTANT: this checks our DATABASE role, which decides what the application offers
    them. It is deliberately NOT the whole story — the smart contract keeps its own registry
    of authorized issuers, and that is what actually decides whether an issuance transaction
    succeeds.

    Both layers are required, and they exist for different reasons. If an attacker edited
    our database to make themselves an ISSUER, they would get past this check and still be
    rejected by the contract. The contract must never depend on our database for a security
    decision.
    """

    required_role = User.Role.ISSUER
    message = "Only an authorized issuer can perform this action."


class IsVerifier(HasRole):
    """Only a Verifier may request verification."""

    required_role = User.Role.VERIFIER
    message = "Only a verifier can perform this action."
