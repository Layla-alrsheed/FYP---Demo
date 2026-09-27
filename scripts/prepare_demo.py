"""
Prepare the system for a live demonstration.

WHAT THIS DOES, AND HOW IT DIFFERS FROM acceptance_test.py
    `acceptance_test.py` RUNS the five workflows to prove they work, and leaves the system
    in the finished state (access revoked, everything done).

    This leaves the system READY for a human to run those workflows live: three accounts with
    the right roles, funded, the issuer authorized on-chain, and **nothing registered yet** —
    so the presenter performs every step in front of the audience.

    Run this last, immediately before presenting.

USAGE
    backend/venv/Scripts/python.exe scripts/prepare_demo.py
    backend/venv/Scripts/python.exe scripts/prepare_demo.py --check     (verify only)

It never deletes user accounts and never touches the admin account.
"""

import argparse
import json
import sys
from pathlib import Path

from eth_account import Account
from web3 import Web3

PROJECT_DIR = Path(__file__).resolve().parent.parent
GANACHE = "http://127.0.0.1:7545"

# The three demonstration wallets. These are publicly known test keys — they exist in
# countless tutorials — and hold nothing of value on any real network. Fixed keys mean the
# same three accounts appear every time, so MetaMask only needs importing once and the roles
# assigned in the Django admin persist between runs.
# Each entry also carries the PROFILE fields, so the demonstration accounts start with a
# completed profile and nobody is stopped by the "complete your profile" dialog in the middle
# of a live demo. `name` is left as the value display_name is expected to end up with, and it
# is derived from these fields by User.save() rather than set independently.
#
# To demonstrate the profile step itself, open the Django admin, untick "profile completed"
# on one of these accounts, and sign in as it — the dialog appears again.
DEMO_ACCOUNTS = [
    {
        "role": "HOLDER",
        "name": "Sara Ahmed",
        "profile": {"first_name": "Sara", "last_name": "Ahmed"},
        "key": "0x59c6995e998f97a5a0044966f0945389dc9e86dae88c7a8412f4603b6b78690d",
    },
    {
        "role": "ISSUER",
        "name": "University of Example",
        "profile": {
            "organization_name": "University of Example",
            "organization_type": "GOVERNMENT",
        },
        "key": "0x5de4111afa1a4b94908f83103eb1f1706367c2e68ca870fc3fb9a804cdab365a",
    },
    {
        "role": "VERIFIER",
        "name": "Company B",
        "profile": {"organization_name": "Company B", "organization_type": "COMPANY"},
        "key": "0x7c852118294e51e653712a81e05800f419141751be58f605c371e15141b007a6",
    },
]

problems = []


def ok(text):
    print(f"   [ok]   {text}")


def did(text):
    print(f"   [done] {text}")


def bad(text, fix=""):
    problems.append((text, fix))
    print(f"   [FAIL] {text}")
    if fix:
        print(f"          fix: {fix}")


def heading(text):
    print(f"\n{'=' * 74}\n{text}\n{'=' * 74}")


def main():
    parser = argparse.ArgumentParser(description="Prepare the system for a demonstration")
    parser.add_argument(
        "--check",
        action="store_true",
        help="Only report the state; change nothing",
    )

    parser.add_argument(
        "--reset-local",
        action="store_true",
        help="Delete local Django mirror data. Never use this for normal startup.",
    )
    args = parser.parse_args()

    sys.path.insert(0, str(PROJECT_DIR / "backend"))
    import os
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
    import django
    django.setup()

    from django.conf import settings
    from accounts.models import User
    from credentials.models import AccessGrant, Credential
    from identities.models import Identity
    from verification.models import AuditLog, VerificationRecord

    heading("1. SERVICES")

    w3 = Web3(Web3.HTTPProvider(GANACHE))
    if w3.is_connected():
        ok(f"Ganache is running — chain {w3.eth.chain_id}, block {w3.eth.block_number}")
    else:
        bad("Ganache is not running",
            'open the Ganache app and click QUICKSTART')
        return finish()

    import urllib.request
    try:
        with urllib.request.urlopen("http://127.0.0.1:8000/api/health/", timeout=5) as response:
            health = json.loads(response.read())
        ok("Django is running")
        if health.get("ipfs_configured"):
            ok("IPFS storage is configured")
        else:
            bad("PINATA_JWT is missing", "add it to backend/.env")
    except Exception:
        bad("Django is not running",
            "cd backend && venv/Scripts/python.exe manage.py runserver")
        return finish()

    heading("2. CONTRACT")

    if not settings.CONTRACT_ADDRESS:
        bad("No contract address configured",
            "backend/venv/Scripts/python.exe blockchain/deploy.py")
        return finish()

    address = Web3.to_checksum_address(settings.CONTRACT_ADDRESS)
    if w3.eth.get_code(address) in (b"", b"0x"):
        bad(f"Nothing deployed at {address}",
            "Ganache was restarted. Re-run blockchain/deploy.py, re-authorize the issuer, "
            "then restart Django")
        return finish()

    ok(f"Contract deployed at {address}")

    abi = json.loads(
        (PROJECT_DIR / "backend" / "blockchain" / "abi" / "IdentityManagement.json")
        .read_text(encoding="utf-8")
    )
    contract = w3.eth.contract(address=address, abi=abi)

    heading("3. DEMONSTRATION ACCOUNTS")

    for entry in DEMO_ACCOUNTS:
        account = Account.from_key(entry["key"])
        entry["address"] = account.address

        # -- Django account and role --
        user = User.objects.filter(wallet_address=account.address.lower()).first()
        if user is None:
            if args.check:
                bad(f"{entry['role']} has no Django account", "run without --check")
                continue
            user = User.objects.create_user(
                wallet_address=account.address.lower(),
                role=entry["role"],
                profile_completed=True,
                **entry["profile"],
            )
            did(f"created {entry['role']} account")
        elif (
            user.role != entry["role"]
            or user.display_name != entry["name"]
            or not user.profile_completed
        ):
            if args.check:
                bad(
                    f"{entry['role']} has the wrong role or an incomplete profile "
                    f"({user.role})",
                    "run without --check",
                )
                continue
            user.role = entry["role"]
            for field, value in entry["profile"].items():
                setattr(user, field, value)
            user.profile_completed = True
            # No update_fields here: save() also rebuilds display_name from the profile
            # fields, and listing columns by hand would eventually miss one.
            user.save()
            did(f"corrected the {entry['role']} role and profile")

        # -- gas --
        balance = w3.eth.get_balance(account.address)
        if balance < w3.to_wei(1, "ether"):
            if args.check:
                bad(f"{entry['role']} has only {w3.from_wei(balance, 'ether'):.2f} ETH")
                continue
            funder = max(w3.eth.accounts, key=lambda a: w3.eth.get_balance(a))
            w3.eth.wait_for_transaction_receipt(w3.eth.send_transaction({
                "from": funder, "to": account.address, "value": w3.to_wei(5, "ether"),
            }))
            did(f"funded {entry['role']} with 5 ETH")

        label = f"{entry['role']:<9} {account.address}"
        ok(f"{label}  {entry['name']}")

    # -- the issuer also needs authorizing ON THE CONTRACT --
    issuer = next(e for e in DEMO_ACCOUNTS if e["role"] == "ISSUER")
    if contract.functions.authorizedIssuers(issuer["address"]).call():
        ok("Issuer is authorized on the contract")
    elif args.check:
        bad("Issuer is NOT authorized on the contract",
            f"cd backend && manage.py authorize_issuer {issuer['address']}")
    else:
        owner = contract.functions.owner().call()
        if owner.lower() not in [a.lower() for a in w3.eth.accounts]:
            bad("The contract owner is not an unlocked Ganache account",
                "re-run blockchain/deploy.py")
        else:
            w3.eth.wait_for_transaction_receipt(
                contract.functions.addIssuer(issuer["address"]).transact({"from": owner})
            )
            did("authorized the issuer on the contract")

    heading("4. LOCAL DATA")

    counts = {
        "identities": Identity.objects.count(),
        "credentials": Credential.objects.count(),
        "access grants": AccessGrant.objects.count(),
        "verifications": VerificationRecord.objects.count(),
        "activity entries": AuditLog.objects.count(),
    }

    existing = ", ".join(
        f"{v} {k}" for k, v in counts.items() if v
    )

    if args.reset_local:
        for model in (
            VerificationRecord,
            AuditLog,
            AccessGrant,
            Credential,
            Identity,
        ):
            model.objects.all().delete()

        did("cleared local identities, credentials, grants and logs")

    elif existing:
        ok(f"Existing local data preserved: {existing}")

    else:
        ok("Local database is empty")

    if args.check:
        ok("Check-only mode: no local data was changed")
        print()
        print("   NOTE: on-chain state cannot be cleared — the blockchain is append-only.")
        print("   If this chain already has an identity for the demo holder, registration")
        print("   will be refused. Restart Ganache and redeploy for a truly clean run.")

    # On-chain state matters as much as the database.
    holder = next(e for e in DEMO_ACCOUNTS if e["role"] == "HOLDER")
    if contract.functions.isRegistered(holder["address"]).call():
        bad("The demo holder is ALREADY registered on this chain",
            "restart Ganache, re-run blockchain/deploy.py, re-authorize the issuer, "
            "restart Django, then run this again")
    else:
        ok("The demo holder is not yet registered on-chain")

    heading("5. METAMASK")

    print("   Import these three private keys into MetaMask, then add the Ganache network:\n")
    print("     Network name     Ganache")
    print("     RPC URL          http://127.0.0.1:7545")
    print("     Chain ID         1337")
    print("     Currency         ETH\n")

    for entry in DEMO_ACCOUNTS:
        print(f"     {entry['role']:<9} {entry['key']}")

    print("\n   These are publicly known test keys. They hold nothing on any real network,")
    print("   and must never be reused for anything that matters.")

    return finish()


def finish():
    heading("READY?")

    if problems:
        print(f"   {len(problems)} problem(s) to fix before demonstrating:\n")
        for text, fix in problems:
            print(f"     - {text}")
            if fix:
                print(f"       {fix}")
        print("\n   NOT READY")
        return 1

    print("   Everything is in place.\n")
    print("   Next: follow docs/DEMO_RUNBOOK.md from step 1.")
    return 0


if __name__ == "__main__":
    sys.exit(main())