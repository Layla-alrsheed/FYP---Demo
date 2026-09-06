"""
Demonstrate tamper detection — for FYP demonstration steps 7 and 8.

THE PROBLEM THIS SOLVES
    The demonstration sequence asks you to "modify the document and show NOT_VERIFIED". But
    IPFS is content-addressed: the CID is derived from the bytes, so you cannot edit a
    document in place. Changing one character produces a completely different CID, and the
    original stays exactly where it was.

    That is not a limitation to apologise for — it is the property that makes the whole scheme
    work. So the demonstration has to simulate the realistic attack instead.

WHAT THIS SIMULATES
    A SUBSTITUTED DOCUMENT. An attacker who could edit our database — but not the blockchain —
    swaps the stored CID so it points at a forged document. This is exactly the threat model
    the project is built for: the database is the part an attacker can reach, and the chain is
    the part they cannot.

    Verification then downloads the forged document, recomputes its SHA-256, compares it with
    the hash anchored on-chain at issuance, and refuses. The forged document is perfectly
    valid JSON and hashes perfectly well — it simply hashes to the wrong value.

WHAT IT DOES NOT DO
    It does not touch the blockchain, and it could not. The anchored hash stays exactly as the
    issuer left it, which is why the substitution is detectable at all. Say this during the
    demonstration: *the attacker changed everything they could reach, and it still failed.*

USAGE
    python manage.py simulate_tampering --holder 0x7099...
    python manage.py simulate_tampering --holder 0x7099... --restore
"""

import json

from django.core.management.base import BaseCommand, CommandError

from accounts.models import User
from blockchain import services as blockchain
from blockchain.exceptions import BlockchainError
from credentials.models import Credential
from ipfs import services as ipfs
from ipfs.exceptions import IPFSError


class Command(BaseCommand):
    help = "Point a credential at a forged document, to demonstrate tamper detection."

    def add_arguments(self, parser):
        parser.add_argument("--holder", required=True, help="The holder's wallet address.")
        parser.add_argument(
            "--restore",
            action="store_true",
            help="Undo it: put the credential back to the document recorded on-chain.",
        )

    def handle(self, *args, **options):
        holder = User.objects.filter(wallet_address=options["holder"].lower()).first()
        if holder is None:
            raise CommandError(f"No account for {options['holder']}")

        credential = Credential.objects.filter(holder=holder).order_by("-issued_at").first()
        if credential is None:
            raise CommandError(f"{holder.short_address} has no credential to tamper with.")

        try:
            if options["restore"]:
                self.restore(credential)
            else:
                self.tamper(credential)
        except (BlockchainError, IPFSError) as error:
            raise CommandError(f"{error.message}\n  {error.detail or ''}") from error

    # -----------------------------------------------------------------------------------

    def tamper(self, credential):
        """Upload a forged document and point the database row at it."""
        self.stdout.write(f"Credential: {credential.credential_type} for {credential.holder.short_address}")
        self.stdout.write(f"  anchored hash (on-chain, unchangeable): {credential.credential_hash}")
        self.stdout.write(f"  current CID:                            {credential.ipfs_cid}\n")

        original = ipfs.get_file(credential.ipfs_cid)
        document = json.loads(original)

        # Change one value — the smallest edit that still matters. A forged credential that
        # claims a different student number is exactly what this system exists to catch.
        before = json.dumps(document.get("data", {}))
        if "student_number" in document.get("data", {}):
            document["data"]["student_number"] = "99999999"
        else:
            document.setdefault("data", {})["tampered"] = True
        after = json.dumps(document.get("data", {}))

        self.stdout.write(f"  forging the document:  {before}  ->  {after}")

        forged = ipfs.upload_json(document, name="forged-credential.json")

        self.stdout.write(f"  forged document hash:  {forged['document_hash']}")
        self.stdout.write(f"  forged document CID:   {forged['ipfs_cid']}\n")

        credential.ipfs_cid = forged["ipfs_cid"]
        credential.save(update_fields=["ipfs_cid"])

        self.stdout.write(self.style.WARNING(
            "The database now points at the forged document.\n"
            "The blockchain was NOT touched — the anchored hash is still the original."
        ))
        self.stdout.write(
            "\nVerify this holder now. It will return NOT_VERIFIED, because the document that\n"
            "comes back from storage no longer hashes to the value anchored at issuance.\n"
        )
        self.stdout.write(self.style.SUCCESS(
            f"To undo:  manage.py simulate_tampering --holder {credential.holder.wallet_address} --restore"
        ))

    def restore(self, credential):
        """Put the credential back, using the CID recorded on-chain.

        THIS IS WORTH POINTING OUT DURING THE DEMONSTRATION: we do not need a backup of the
        original CID, because the contract recorded it at issuance and nobody can change it
        there. The blockchain is not only how we DETECT the substitution — it is also how we
        RECOVER from it.
        """
        on_chain = None
        for entry in blockchain.get_credentials(credential.holder.wallet_address):
            if ipfs.hashes_match(entry["credential_hash"], credential.credential_hash):
                on_chain = entry
                break

        if on_chain is None:
            raise CommandError(
                "That credential is not anchored on this chain, so the original CID cannot "
                "be recovered. Ganache may have been restarted since it was issued."
            )

        credential.ipfs_cid = on_chain["ipfs_cid"]
        credential.save(update_fields=["ipfs_cid"])

        self.stdout.write(self.style.SUCCESS(
            f"Restored from the blockchain record.\n  CID: {on_chain['ipfs_cid']}"
        ))
        self.stdout.write("Verification will return VERIFIED again.")
