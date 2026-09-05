"""
Authorize a wallet to issue credentials, on-chain.

    python manage.py authorize_issuer 0xIssuerWalletAddress
    python manage.py authorize_issuer 0xIssuerWalletAddress --remove
    python manage.py authorize_issuer --list

WHAT IS A MANAGEMENT COMMAND?
    A script you run with `manage.py`. Django loads the full project first, so the command
    has the settings, the database and our services available — exactly like a view, but run
    from a terminal instead of by an HTTP request. It is the right home for administrative
    jobs that no user should be able to trigger from the web.

WHY IS THIS THE ONLY PLACE DJANGO SENDS A TRANSACTION?
    Everywhere else, the user signs with MetaMask and Django only reads. But authorizing an
    issuer can only be done by the contract's OWNER — the account that deployed it, which is
    Ganache's account 0, not any user's wallet.

    Ganache unlocks its own accounts, so we can send as the owner without storing a private
    key anywhere. That matters: a private key in .env would be a real weakness in an FYP
    that is fundamentally about key custody, and a reviewer would rightly ask about it.

WHY IS THIS SEPARATE FROM ASSIGNING THE ISSUER ROLE IN THE DJANGO ADMIN?
    Because they are two different permissions, and BOTH are required:

        Django admin role = ISSUER  ->  the app shows them the issuing screens
        addIssuer() on-chain        ->  the contract will accept their transaction

    Setting only the role produces an issuer whose transactions revert. Doing only this
    produces a wallet the contract trusts but the UI gives no way to use. The separation is
    deliberate — the contract must never depend on our database for a security decision.
"""

from django.core.management.base import BaseCommand, CommandError

from accounts.models import User
from blockchain import services
from blockchain.exceptions import BlockchainError


class Command(BaseCommand):
    help = "Authorize (or remove) a wallet as a credential issuer on the smart contract."

    def add_arguments(self, parser):
        parser.add_argument(
            "wallet_address",
            nargs="?",
            help="The issuer's wallet address (0x...).",
        )
        parser.add_argument(
            "--remove",
            action="store_true",
            help="Withdraw authorization instead of granting it.",
        )
        parser.add_argument(
            "--list",
            action="store_true",
            dest="list_issuers",
            help="List the wallets Django knows about and whether the contract trusts them.",
        )

    def handle(self, *args, **options):
        try:
            if options["list_issuers"]:
                return self.list_issuers()

            wallet_address = options["wallet_address"]
            if not wallet_address:
                raise CommandError(
                    "Give a wallet address, or use --list.\n"
                    "  python manage.py authorize_issuer 0xYourIssuerWallet"
                )

            if options["remove"]:
                self.remove_issuer(wallet_address)
            else:
                self.add_issuer(wallet_address)

        except BlockchainError as error:
            # BlockchainError already carries a message written for a human.
            raise CommandError(f"{error.message}\n  {error.detail or ''}") from error

    # -- actions ------------------------------------------------------------------------

    def list_issuers(self):
        """Show every user Django knows, and what the CONTRACT thinks of them.

        The two columns can disagree, and seeing that side by side is the fastest way to
        diagnose "why does issuing keep failing?".
        """
        self.stdout.write(f"Contract owner: {services.get_contract_owner()}\n")
        self.stdout.write(f"{'Wallet':<44} {'Django role':<12} {'On-chain issuer'}")
        self.stdout.write("-" * 76)

        for user in User.objects.all().order_by("role", "wallet_address"):
            authorized = services.is_authorized_issuer(user.wallet_address)
            marker = "yes" if authorized else "no"

            # Flag the mismatch that actually breaks issuance.
            if user.role == User.Role.ISSUER and not authorized:
                marker = "NO  <-- role is ISSUER but the contract will reject them"

            self.stdout.write(f"{user.wallet_address:<44} {user.role:<12} {marker}")

    def add_issuer(self, wallet_address):
        contract = services.get_contract()
        address = services.to_address(wallet_address)

        if services.is_authorized_issuer(address):
            self.stdout.write(self.style.WARNING(f"{address} is already an authorized issuer."))
            return

        receipt = self._send_as_owner(contract.functions.addIssuer(address))

        self.stdout.write(self.style.SUCCESS(f"Authorized {address} as an issuer."))
        self.stdout.write(f"  transaction: {receipt['transactionHash'].hex()}")
        self.stdout.write(f"  block:       {receipt['blockNumber']}")
        self._warn_if_role_missing(address)

    def remove_issuer(self, wallet_address):
        contract = services.get_contract()
        address = services.to_address(wallet_address)

        if not services.is_authorized_issuer(address):
            self.stdout.write(self.style.WARNING(f"{address} is not an authorized issuer."))
            return

        receipt = self._send_as_owner(contract.functions.removeIssuer(address))

        self.stdout.write(self.style.SUCCESS(f"Removed issuer authorization from {address}."))
        self.stdout.write(f"  transaction: {receipt['transactionHash'].hex()}")
        self.stdout.write(
            "  Note: credentials they already issued remain anchored. "
            "The blockchain is append-only, so history is never rewritten."
        )

    # -- helpers ------------------------------------------------------------------------

    def _send_as_owner(self, function_call):
        """Send a transaction from the contract owner's (unlocked Ganache) account."""
        w3 = services.get_web3()
        owner = services.get_contract_owner()

        # Guard against a confusing revert: if the owner is not one of this node's unlocked
        # accounts, we cannot sign as them. Say so plainly rather than letting the
        # transaction fail with "unknown account".
        unlocked = [account.lower() for account in w3.eth.accounts]
        if owner.lower() not in unlocked:
            raise CommandError(
                f"The contract owner ({owner}) is not an unlocked account on this node.\n"
                "This usually means Ganache was restarted and the contract was deployed by a\n"
                "different account. Re-run blockchain/deploy.py."
            )

        tx_hash = function_call.transact({"from": owner})
        return w3.eth.wait_for_transaction_receipt(tx_hash)

    def _warn_if_role_missing(self, address):
        """Remind the operator about the other half of the permission."""
        user = User.objects.filter(wallet_address=address.lower()).first()

        if user is None:
            self.stdout.write(
                self.style.WARNING(
                    "\n  This wallet has not signed in yet, so Django has no account for it.\n"
                    "  After they connect their wallet, set their role to ISSUER in /admin/."
                )
            )
        elif user.role != User.Role.ISSUER:
            self.stdout.write(
                self.style.WARNING(
                    f"\n  Django still has this wallet as {user.role}.\n"
                    "  Set their role to ISSUER in /admin/ or the UI will not offer the\n"
                    "  issuing screens."
                )
            )
