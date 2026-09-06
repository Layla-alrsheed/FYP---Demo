"""
The User model and the login nonce.

WHAT IS models.py?
    It describes the shape of the database using Python classes. One class = one table, one
    class attribute = one column. Django reads this file, works out what SQL is needed, and
    writes it into a "migration" file which then creates the real tables.

WHY IS OUR USER DIFFERENT?
    In a normal website you are identified by a username and prove it with a password. In a
    self-sovereign identity system there is no password anywhere. You are identified by your
    Ethereum WALLET ADDRESS, and you prove you own it by signing a message with the private
    key that MetaMask keeps. So our User has a wallet_address instead of a username, and
    password handling is switched off.
"""

from django.contrib.auth.models import AbstractBaseUser, BaseUserManager, PermissionsMixin
from django.db import models


class UserManager(BaseUserManager):
    """Creates User objects.

    Django requires a "manager" that knows how to build a user, because the built-in
    create_user() expects a username and a password and ours has neither.
    """

    use_in_migrations = True

    def create_user(self, wallet_address, role=None, **extra_fields):
        if not wallet_address:
            raise ValueError("A user must have a wallet address.")

        # Ethereum addresses are case-insensitive but are written in mixed case (EIP-55
        # checksum form). If we stored them exactly as typed, "0xAbC..." and "0xabc..." would
        # look like two different users. Storing everything lowercase makes lookups reliable.
        wallet_address = wallet_address.lower()

        user = self.model(
            wallet_address=wallet_address,
            role=role or User.Role.UNASSIGNED,
            **extra_fields,
        )
        # There is no password to log in with, so we mark the password field unusable.
        # Django then rejects any password login attempt for this account.
        user.set_unusable_password()
        user.save(using=self._db)
        return user

    def create_superuser(self, wallet_address, password=None, **extra_fields):
        """Creates the admin account used to open /admin/ and assign roles.

        This is the one account that DOES have a password, because a human logs into the
        Django admin site with a browser form rather than with MetaMask.
        """
        extra_fields.setdefault("is_staff", True)
        extra_fields.setdefault("is_superuser", True)

        user = self.create_user(wallet_address, role=User.Role.UNASSIGNED, **extra_fields)
        if password:
            user.set_password(password)
            user.save(using=self._db)
        return user


class User(AbstractBaseUser, PermissionsMixin):
    """A person or organization, identified by their Ethereum wallet address."""

    class Role(models.TextChoices):
        # TextChoices gives us a fixed list of allowed values. The database stores the short
        # code ("HOLDER"); the admin dropdown shows the readable label ("Holder").
        HOLDER = "HOLDER", "Holder"
        ISSUER = "ISSUER", "Issuer"
        VERIFIER = "VERIFIER", "Verifier"
        # A wallet that has authenticated but has not yet been given a role by the admin.
        UNASSIGNED = "UNASSIGNED", "Unassigned"

    # unique=True creates a database constraint: two rows can never share a wallet address.
    # This is the guarantee that one wallet is exactly one account.
    wallet_address = models.CharField(max_length=42, unique=True, db_index=True)

    role = models.CharField(
        max_length=16,
        choices=Role.choices,
        default=Role.UNASSIGNED,
    )

    class OrganizationType(models.TextChoices):
        """Whether an Issuer or Verifier is a public body or a private company.

        The thesis distinguishes the two because they carry different weight: a passport
        issued by a government ministry is not the same kind of claim as a staff badge
        issued by a company. Storing it as a fixed choice rather than free text means the
        UI can label it consistently and nobody can type "Gov." one day and "gov" the next.
        """

        GOVERNMENT = "GOVERNMENT", "Government"
        COMPANY = "COMPANY", "Company"

    # ---- Profile ------------------------------------------------------------------------
    #
    # WHY ARE THESE SEPARATE FIELDS INSTEAD OF ONE "name" BOX?
    #     Because the three roles are different KINDS of thing. A Holder is a person and has
    #     a first and last name. An Issuer and a Verifier are organizations: they have one
    #     institution name plus a type. Squashing all of that into a single text field would
    #     lose the distinction, and the UI could no longer show "Government" next to an
    #     issuer's name.
    #
    #     Every one of them is `blank=True` because a wallet row is created the moment it
    #     first authenticates, long before anybody has typed a name. The profile is filled in
    #     afterwards, once the administrator has assigned a role — and it is the role that
    #     decides which of these fields apply.

    # Holder only.
    first_name = models.CharField(max_length=50, blank=True)
    last_name = models.CharField(max_length=50, blank=True)

    # Issuer and Verifier only.
    organization_name = models.CharField(max_length=100, blank=True)
    organization_type = models.CharField(
        max_length=16,
        choices=OrganizationType.choices,
        blank=True,
    )

    # Has the user filled the profile in yet? This is what the frontend checks to decide
    # whether to show the "tell us who you are" dialog.
    #
    # WHY A FLAG RATHER THAN CHECKING WHETHER THE NAME FIELDS ARE EMPTY?
    #     Because "which fields count" depends on the role, and that rule would then have to
    #     be written in Python and again in JavaScript. One boolean, set in one place when
    #     the profile is saved, cannot drift out of step with itself.
    profile_completed = models.BooleanField(default=False)

    # A friendly name shown in the UI (e.g. "University of X"). Kept as one ready-made string
    # because almost every screen wants exactly that — the credential list, the verification
    # result, the holder's "grant access to" dropdown. It is DERIVED from the fields above by
    # sync_display_name() below, never typed independently, so the two cannot disagree.
    display_name = models.CharField(max_length=100, blank=True)

    is_active = models.BooleanField(default=True)
    is_staff = models.BooleanField(default=False)  # can open /admin/
    created_at = models.DateTimeField(auto_now_add=True)

    objects = UserManager()

    # Tells Django which field plays the role a username normally would.
    USERNAME_FIELD = "wallet_address"
    REQUIRED_FIELDS = []

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        # Shown in the admin list and in shell output.
        label = self.display_name or self.wallet_address
        return f"{label} ({self.role})"

    def sync_display_name(self):
        """Rebuild display_name from the structured profile fields.

        This is the ONE place that decides how a user is named on screen:

            Holder              "Sara Ahmed"           first name + last name
            Issuer / Verifier   "Ministry of Health"   the organization name

        It is called from save(), so every code path that writes a user — the API, the Django
        admin, a test, the shell — ends up with the same display name. An existing name is
        left untouched when there is nothing to derive one from, so this can never wipe a
        value a staff member typed by hand in the admin.
        """
        if self.role == self.Role.HOLDER:
            derived = f"{self.first_name} {self.last_name}".strip()
        else:
            derived = self.organization_name.strip()

        if derived:
            self.display_name = derived

    @property
    def organization_type_label(self):
        """'Government', 'Company' or '' — the readable form of organization_type."""
        return self.get_organization_type_display() if self.organization_type else ""

    def save(self, *args, **kwargs):
        # A safety net: even if a wallet address slips in from somewhere other than
        # create_user(), it still gets normalised before it reaches the database.
        if self.wallet_address:
            self.wallet_address = self.wallet_address.lower()
        # Keep the display name in step with the profile fields on every single save.
        self.sync_display_name()
        super().save(*args, **kwargs)

    @property
    def short_address(self):
        """'0x71A3...9A92' — the shortened form the UI displays."""
        if len(self.wallet_address) < 12:
            return self.wallet_address
        return f"{self.wallet_address[:6]}...{self.wallet_address[-4:]}"


class AuthNonce(models.Model):
    """A one-time random number used to log in with a wallet signature.

    WHY DOES THIS EXIST?
        We cannot just ask "are you 0x71A3...?" — anyone could claim to be. Instead:

            1. Django invents a random nonce and stores it here.
            2. MetaMask signs a message containing that nonce.
            3. Django recovers the signing address from the signature and compares it.

        The nonce must be USED ONCE AND THROWN AWAY. If the same nonce stayed valid, an
        attacker who captured one signature could send it again later and get in. That attack
        is called a REPLAY ATTACK, and deleting the nonce after use is what prevents it.
        Phase 13 tests exactly this.
    """

    wallet_address = models.CharField(max_length=42, db_index=True)
    nonce = models.CharField(max_length=64)
    created_at = models.DateTimeField(auto_now_add=True)
    used = models.BooleanField(default=False)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"nonce for {self.wallet_address}"
