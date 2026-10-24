"""
Serializers for the accounts app.

WHAT IS A SERIALIZER?
    Django models are Python objects. The API speaks JSON. A serializer is the translator
    between the two:

        User object  ──serializer──►  {"wallet_address": "0x...", "role": "HOLDER"}

    It does two jobs. Going OUT, it decides which fields are exposed — anything not listed
    here simply never reaches the browser. Going IN, it validates the data before we trust
    it.

    That first job matters for security. A model may hold fields the frontend has no
    business seeing; by listing fields explicitly we cannot leak one by accident.
"""

import re

from rest_framework import serializers

from .models import User

# An Ethereum address is "0x" followed by exactly 40 hexadecimal characters.
# Compiling the pattern once at import time is faster than rebuilding it on every request.
WALLET_ADDRESS_PATTERN = re.compile(r"^0x[a-fA-F0-9]{40}$")


def validate_wallet_address(value):
    """Check that a string really looks like an Ethereum address.

    WHY VALIDATE AT ALL? The address arrives from the browser, and anything from the browser
    can be edited by whoever is using it. Checking the shape here means malformed input is
    rejected with a clear 400 error instead of causing a confusing failure deeper in the
    code, inside web3 or the database.

    Note this only proves the string is well-FORMED. It does not prove the sender OWNS that
    address — only the signature check can do that.
    """
    if not value or not WALLET_ADDRESS_PATTERN.match(value):
        raise serializers.ValidationError(
            "Enter a valid Ethereum wallet address (0x followed by 40 hex characters)."
        )
    # Stored lowercase everywhere, so the same wallet is always the same account.
    return value.lower()


class UserSerializer(serializers.ModelSerializer):
    """The user object the frontend receives after logging in.

    `short_address` is a read-only field computed by the model's property. Sending it from
    the server means the shortening rule ("0x71a3...9a92") lives in ONE place rather than
    being re-implemented in JavaScript.
    """

    short_address = serializers.CharField(read_only=True)
    # "Government" / "Company" — the readable label, computed by the model so the mapping
    # from the stored code lives in one place and not in JavaScript.
    organization_type_label = serializers.CharField(read_only=True)

    class Meta:
        model = User
        # Only these fields ever leave the server. Note what is absent: `password`,
        # `is_superuser`, and the permission tables. They are not needed by the UI, so they
        # are not exposed.
        #
        # `profile_completed` is here because the frontend needs it on every page load to
        # decide whether to open the "tell us who you are" dialog.
        #
        # `requested_role` and `role_request_status` are here so the frontend can tell the
        # difference between "this user has no role yet", "this user has asked for one and
        # is waiting", and "this user's request was rejected". Without them, every
        # unassigned wallet would look identical and the role picker would be shown again
        # even while a request was already under review.
        fields = [
            "id",
            "wallet_address",
            "short_address",
            "role",
            "requested_role",
            "role_request_status",
            "display_name",
            "first_name",
            "last_name",
            "organization_name",
            "organization_type",
            "organization_type_label",
            "profile_completed",
        ]
        read_only_fields = fields


class NonceRequestSerializer(serializers.Serializer):
    """Validates the query string of GET /api/auth/nonce/?wallet_address=0x..."""

    wallet_address = serializers.CharField(validators=[validate_wallet_address])

    def validate_wallet_address(self, value):
        # DRF calls a validate_<field> method automatically. We reuse the same function so
        # the address is normalised to lowercase here too.
        return validate_wallet_address(value)


class LoginSerializer(serializers.Serializer):
    """Validates the body of POST /api/auth/login/."""

    wallet_address = serializers.CharField()
    # An Ethereum signature is 65 bytes: "0x" plus 130 hex characters = 132 in total.
    signature = serializers.CharField(max_length=200)

    def validate_wallet_address(self, value):
        return validate_wallet_address(value)

    def validate_signature(self, value):
        """Normalise the signature to a 0x-prefixed string.

        Different libraries hand back signatures with or without the "0x" prefix. Rather
        than making every caller get it right, we accept both and normalise here.
        """
        value = value.strip()
        if not value.startswith("0x"):
            value = "0x" + value
        return value


class ProfileSerializer(serializers.Serializer):
    """Validates the name a user submits after their role has been assigned.

    WHY IS THIS NOT A ModelSerializer?
        Because the rules are not per-field, they are per-ROLE. A Holder must send a first
        and last name; an Issuer or Verifier must send an institution name and a type. A
        ModelSerializer would have to mark all four optional and then check the combination
        anyway, so writing the four fields out here is both shorter and clearer.

    WHY VALIDATE ON THE SERVER AT ALL, WHEN THE DIALOG ALREADY REQUIRES THE FIELDS?
        The dialog is JavaScript running on the user's own machine, and anything there can
        be edited or skipped. The browser decides what is CONVENIENT; the server decides
        what is ALLOWED. This is the same principle as RequireAuth in the frontend versus
        the JWT check in Django.
    """

    first_name = serializers.CharField(max_length=50, required=False, allow_blank=True)
    last_name = serializers.CharField(max_length=50, required=False, allow_blank=True)
    organization_name = serializers.CharField(max_length=100, required=False, allow_blank=True)
    organization_type = serializers.ChoiceField(
        choices=User.OrganizationType.choices,
        required=False,
        allow_blank=True,
    )

    def __init__(self, *args, **kwargs):
        # The role is passed in by the view, because the correct rules cannot be known
        # without it. Storing it here keeps validate() readable.
        self.role = kwargs.pop("role", None)
        super().__init__(*args, **kwargs)

    def validate(self, attrs):
        """Check the combination of fields, not each one on its own.

        DRF calls this after the individual fields have passed. `attrs` holds only the
        fields that were actually sent, so each one is read with .get() and a default.
        """
        if self.role not in (User.Role.HOLDER, User.Role.ISSUER, User.Role.VERIFIER):
            # UNASSIGNED. There is nothing to fill in yet, because we do not know which
            # questions to ask — the administrator has not decided what this wallet is.
            raise serializers.ValidationError(
                "A role must be assigned by an administrator before you can complete your profile."
            )
        return validate_profile_for_role(attrs, self.role)


def _letters_only_error(value, label):
    """Return an error sentence if `value` holds anything but letters and single spaces.

    WHY str.isalpha() AND NOT A REGEX LIKE \\w?
        \\w also matches digits and underscores, so it cannot express "letters only".
        isalpha() is True exactly for Unicode letters, which covers Arabic and Latin (and
        every other script) without listing ranges by hand.

    The frontend filters the same rule while typing, but that runs on the user's machine;
    this is the check that actually holds.
    """
    words = value.split(" ")
    if all(word.isalpha() for word in words):
        return None
    return f"{label} can contain letters only."


# Which institution types each organization role may choose. An Issuer is always a
# university; a Verifier is a government body or a company. Checked here, not only in the
# React dropdown, so a modified frontend cannot register a "Company" issuer.
ORGANIZATION_TYPES_FOR_ROLE = {
    User.Role.ISSUER: [User.OrganizationType.UNIVERSITY],
    User.Role.VERIFIER: [User.OrganizationType.GOVERNMENT, User.OrganizationType.COMPANY],
}


def validate_profile_for_role(attrs, role):
    """Per-role name rules, shared by ProfileSerializer and RoleRequestSerializer."""
    if role == User.Role.HOLDER:
        first_name = attrs.get("first_name", "").strip()
        last_name = attrs.get("last_name", "").strip()

        # Two separate messages rather than one combined one: DRF returns errors keyed by
        # field, and the form shows each message under the box it belongs to.
        errors = {}
        # Collapse runs of whitespace first, so "Sara   Ali" is stored as "Sara Ali".
        first_name = " ".join(first_name.split())
        last_name = " ".join(last_name.split())

        if not first_name:
            errors["first_name"] = "Enter your first name."
        elif message := _letters_only_error(first_name, "First name"):
            errors["first_name"] = message
        if not last_name:
            errors["last_name"] = "Enter your last name."
        elif message := _letters_only_error(last_name, "Last name"):
            errors["last_name"] = message
        if errors:
            raise serializers.ValidationError(errors)

        attrs["first_name"] = first_name
        attrs["last_name"] = last_name
        # An organization has no meaning for a person, so any value sent for those
        # fields is discarded rather than stored. A modified frontend cannot use this
        # to make a Holder look like a ministry.
        attrs["organization_name"] = ""
        attrs["organization_type"] = ""

    else:  # ISSUER or VERIFIER
        organization_name = attrs.get("organization_name", "").strip()
        organization_type = attrs.get("organization_type", "").strip()

        errors = {}
        organization_name = " ".join(organization_name.split())
        if not organization_name:
            errors["organization_name"] = "Enter the name of your institution."
        elif message := _letters_only_error(organization_name, "Institution name"):
            errors["organization_name"] = message
        allowed_types = ORGANIZATION_TYPES_FOR_ROLE[role]
        if organization_type not in allowed_types:
            labels = " or ".join(choice.label for choice in allowed_types)
            errors["organization_type"] = f"Choose {labels}."
        if errors:
            raise serializers.ValidationError(errors)

        attrs["organization_name"] = organization_name
        attrs["organization_type"] = organization_type
        attrs["first_name"] = ""
        attrs["last_name"] = ""

    return attrs


class RoleRequestSerializer(serializers.Serializer):
    """Validates the body of POST /api/auth/request-role/.

    WHY IS THERE NO `user` OR `status` FIELD HERE?
        Because the caller must not be allowed to choose either. The user is taken from the
        JWT, and the status is set by the view to PENDING — never sent from the browser.
        A serializer that accepted them would let a modified frontend submit a request that
        was already "approved".

    WHY ONLY THREE CHOICES, AND NOT UNASSIGNED?
        Because UNASSIGNED is not a role a person can ask to be given — it is the state of
        having asked for nothing. Offering it would let a request mean "please make me
        nothing", which the administrator could only treat as noise.
    """

    requested_role = serializers.ChoiceField(
        choices=[
            User.Role.HOLDER,
            User.Role.ISSUER,
            User.Role.VERIFIER,
        ]
    )

    # Name is sent with the request so the admin can see it.
    first_name = serializers.CharField(max_length=50, required=False, allow_blank=True)
    last_name = serializers.CharField(max_length=50, required=False, allow_blank=True)
    organization_name = serializers.CharField(max_length=100, required=False, allow_blank=True)
    organization_type = serializers.ChoiceField(
        choices=User.OrganizationType.choices,
        required=False,
        allow_blank=True,
    )

    def validate(self, attrs):
        return validate_profile_for_role(attrs, attrs["requested_role"])