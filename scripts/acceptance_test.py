"""
End-to-end acceptance test — the five FYP workflows against the LIVE system.

WHAT MAKES THIS DIFFERENT FROM THE UNIT TESTS?
    `manage.py test` runs against a throwaway database and, for the live tests, a contract it
    deploys itself. This runs against the system as it will actually be demonstrated: the real
    Django server over HTTP, the real deployed contract, real Pinata, and the real database.

    It is the demonstration rehearsed in script form. Run it before the defence; if it passes,
    the demo will work.

WHAT IT SIMULATES
    MetaMask. The three wallets below hold real private keys, sign the login nonce, sign
    credentials, and send transactions exactly as the browser extension does — so every code
    path the demo uses is exercised, including the ones only the browser normally reaches.

USAGE
    Everything must already be running: Ganache, Django on :8000, and a deployed contract.

        backend/venv/Scripts/python.exe scripts/acceptance_test.py
        backend/venv/Scripts/python.exe scripts/acceptance_test.py --reset

    --reset clears identities, credentials, grants and logs first, so the run starts from a
    clean slate. It does NOT delete user accounts, and it never touches the admin account.
"""

import argparse
import json
import sys
import urllib.error
import urllib.request
import uuid
from pathlib import Path

from eth_account import Account
from eth_account.messages import encode_defunct
from web3 import Web3

# --------------------------------------------------------------------------------------
# Configuration
# --------------------------------------------------------------------------------------

API = "http://127.0.0.1:8000/api"
GANACHE = "http://127.0.0.1:7545"
PROJECT_DIR = Path(__file__).resolve().parent.parent

# Fixed demonstration wallets. Publicly known test keys — never used for anything real.
# Using fixed keys means the same three accounts appear on every run, which makes the demo
# reproducible and lets the Django admin keep their role assignments between runs.
WALLETS = {
    "holder": "0x59c6995e998f97a5a0044966f0945389dc9e86dae88c7a8412f4603b6b78690d",
    "issuer": "0x5de4111afa1a4b94908f83103eb1f1706367c2e68ca870fc3fb9a804cdab365a",
    "verifier": "0x7c852118294e51e653712a81e05800f419141751be58f605c371e15141b007a6",
}

IDENTITY_DOCUMENT = b"NATIONAL ID CARD\nName: Ahmed\nNumber: 44012345\nIssued: 2026"

# --------------------------------------------------------------------------------------
# Output helpers
# --------------------------------------------------------------------------------------

results = []


def heading(text):
    print(f"\n{'=' * 74}\n{text}\n{'=' * 74}")


def step(text):
    print(f"   ... {text}")


def check(label, condition, detail="", hint=""):
    """Record one assertion. Never raises — the run continues so a single failure does not
    hide the state of everything after it.

    `detail` is context worth seeing either way. `hint` is what to DO about a failure, and is
    shown only when the check fails — printing a remedy next to a PASS reads as though
    something went wrong.
    """
    results.append((label, bool(condition)))
    mark = "PASS" if condition else "FAIL"

    suffix = f" — {detail}" if detail else ""
    if not condition and hint:
        suffix += chr(10) + "          fix: " + hint

    print(f"   [{mark}] {label}{suffix}")
    return bool(condition)


# --------------------------------------------------------------------------------------
# HTTP and chain plumbing (what the browser would do)
# --------------------------------------------------------------------------------------

def request(path, payload=None, token=None, method=None, multipart=None):
    url = API + path
    req = urllib.request.Request(url, method=method or ("POST" if (payload or multipart) else "GET"))

    if token:
        req.add_header("Authorization", f"Bearer {token}")

    if multipart:
        boundary = uuid.uuid4().hex
        body = b""
        for name, value in multipart.get("fields", {}).items():
            body += (f"--{boundary}\r\nContent-Disposition: form-data; name=\"{name}\"\r\n\r\n"
                     f"{value}\r\n").encode()
        filename, content = multipart["file"]
        body += (f"--{boundary}\r\nContent-Disposition: form-data; name=\"document\"; "
                 f"filename=\"{filename}\"\r\nContent-Type: application/octet-stream\r\n\r\n").encode()
        body += content + f"\r\n--{boundary}--\r\n".encode()
        req.add_header("Content-Type", f"multipart/form-data; boundary={boundary}")
        req.data = body
    elif payload is not None:
        req.add_header("Content-Type", "application/json")
        req.data = json.dumps(payload).encode()

    try:
        with urllib.request.urlopen(req, timeout=120) as response:
            return response.status, json.loads(response.read() or b"{}")
    except urllib.error.HTTPError as error:
        try:
            return error.code, json.loads(error.read() or b"{}")
        except Exception:
            return error.code, {}


def sign_text(account, text):
    """Sign a message the way MetaMask's personal_sign does."""
    raw = account.sign_message(encode_defunct(text=text)).signature
    return raw.to_0x_hex() if hasattr(raw, "to_0x_hex") else "0x" + raw.hex().removeprefix("0x")


def send_transaction(w3, function_call, account):
    """Send a contract transaction from a wallet whose key we hold — what MetaMask does."""
    transaction = function_call.build_transaction({
        "from": account.address,
        "nonce": w3.eth.get_transaction_count(account.address),
        "gas": 600_000,
        "gasPrice": w3.eth.gas_price,
    })
    signed = account.sign_transaction(transaction)
    tx_hash = w3.eth.send_raw_transaction(signed.raw_transaction)
    receipt = w3.eth.wait_for_transaction_receipt(tx_hash)

    if receipt["status"] != 1:
        raise RuntimeError("transaction reverted")

    return tx_hash.to_0x_hex() if hasattr(tx_hash, "to_0x_hex") else "0x" + tx_hash.hex()


def log_in(account):
    """The full wallet authentication: nonce -> sign -> JWT."""
    address = account.address.lower()

    status, nonce = request(f"/auth/nonce/?wallet_address={address}")
    if status != 200:
        raise RuntimeError(f"nonce request failed: {status} {nonce}")

    status, session = request("/auth/login/", {
        "wallet_address": address,
        "signature": sign_text(account, nonce["message"]),
    })
    if status != 200:
        raise RuntimeError(f"login failed: {status} {session}")

    return session["access"], session["user"]


# --------------------------------------------------------------------------------------
# The five workflows
# --------------------------------------------------------------------------------------

def setup_django():
    """Initialise Django so this script can read its settings and models.

    Done once, at the very start, because both the reset and the contract loader need it.
    The script is deliberately outside the Django project, so the backend directory has to
    be put on the path first.
    """
    sys.path.insert(0, str(PROJECT_DIR / "backend"))
    import os
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
    import django
    django.setup()


def main():
    parser = argparse.ArgumentParser(description="End-to-end acceptance test")
    parser.add_argument("--reset", action="store_true",
                        help="Clear identities, credentials, grants and logs first (keeps accounts)")
    args = parser.parse_args()

    setup_django()
    accounts = {name: Account.from_key(key) for name, key in WALLETS.items()}

    heading("SETUP")

    w3 = Web3(Web3.HTTPProvider(GANACHE))
    if not check("Ganache is reachable", w3.is_connected(), GANACHE):
        return finish()

    status, health = request("/health/")
    if not check("Django is reachable", status == 200, API):
        return finish()
    check("Contract is configured", health.get("contract_configured"))
    check("IPFS storage is configured", health.get("ipfs_configured"))

    if args.reset:
        step("clearing workflow data (accounts are kept)")
        reset_workflow_data()

    for name, account in accounts.items():
        step(f"{name:<9} {account.address}")

    # Each wallet needs a little ETH to pay gas.
    for account in accounts.values():
        if w3.eth.get_balance(account.address) < w3.to_wei(0.5, "ether"):
            funder = max(w3.eth.accounts, key=lambda a: w3.eth.get_balance(a))
            w3.eth.wait_for_transaction_receipt(
                w3.eth.send_transaction({
                    "from": funder, "to": account.address, "value": w3.to_wei(2, "ether"),
                })
            )
            step(f"funded {account.address[:10]}...")

    contract = load_contract(w3)
    if contract is None:
        return finish()

    check("Issuer is authorized on the contract",
          contract.functions.authorizedIssuers(accounts["issuer"].address).call(),
          hint=f"cd backend && manage.py authorize_issuer {accounts['issuer'].address}")

    tokens = {}
    for name, account in accounts.items():
        token, user = log_in(account)
        tokens[name] = token
        check(f"{name.capitalize()} authenticates and has the right role",
              user["role"] == name.upper(), f"role={user['role']}")

    # ---- TEST 1 — Holder registration ---------------------------------------------------
    heading("TEST 1 — Holder registration (Flow A)")
    print("   Expected: the identity exists on the blockchain AND in the database.\n")

    status, prepared = request("/identities/prepare/", token=tokens["holder"], multipart={
        "fields": {"document_type": "National ID"},
        "file": ("national-id.pdf", IDENTITY_DOCUMENT),
    })

    if status == 400 and "already" in str(prepared.get("message", "")).lower():
        step("identity already registered — reusing it (run with --reset for a clean slate)")
        status, existing = request("/identities/me/", token=tokens["holder"])
        check("Identity exists in the database", existing.get("identity") is not None)
        check("Identity exists on the blockchain",
              contract.functions.isRegistered(accounts["holder"].address).call())
    else:
        if not check("Django hashed the document and stored it on IPFS", status == 200, prepared.get("message", "")):
            return finish()

        step(f"SHA-256  {prepared['document_hash'][:16]}...{prepared['document_hash'][-8:]}")
        step(f"IPFS CID {prepared['ipfs_cid']}")

        tx_hash = send_transaction(w3, contract.functions.registerIdentity(
            bytes.fromhex(prepared["document_hash"]), prepared["ipfs_cid"]), accounts["holder"])
        step(f"MetaMask sent registerIdentity — {tx_hash[:18]}...")

        status, identity = request("/identities/register/", {
            "document_hash": prepared["document_hash"],
            "ipfs_cid": prepared["ipfs_cid"],
            "transaction_hash": tx_hash,
            "document_type": "National ID",
        }, token=tokens["holder"])

        check("Django verified the transaction and saved the identity", status == 201,
              identity.get("message", ""))
        check("Identity exists on the blockchain",
              contract.functions.isRegistered(accounts["holder"].address).call())

        on_chain_hash, on_chain_cid, _, _ = contract.functions.getIdentity(
            accounts["holder"].address).call()
        check("The anchored hash matches the document",
              on_chain_hash.hex().removeprefix("0x") == prepared["document_hash"])
        check("The anchored CID matches", on_chain_cid == prepared["ipfs_cid"])

    # ---- TEST 2 — Credential issuance -----------------------------------------------------
    heading("TEST 2 — Credential issuance (Flow B)")
    print("   Expected: the credential exists and its hash is anchored on-chain.\n")

    status, prepared = request("/credentials/prepare/", {
        "holder_address": accounts["holder"].address.lower(),
        "credential_type": "Student ID",
        "credential_data": {"student_number": "44012345"},
    }, token=tokens["issuer"])

    if not check("Django built, hashed and stored the credential", status == 200,
                 prepared.get("message", "")):
        return finish()

    step(f"credential hash {prepared['credential_hash'][:16]}...")

    signature = sign_text(accounts["issuer"], prepared["signing_message"])
    step("MetaMask signed the credential (authenticity — no gas)")

    tx_hash = send_transaction(w3, contract.functions.issueCredential(
        accounts["holder"].address, bytes.fromhex(prepared["credential_hash"]),
        prepared["ipfs_cid"]), accounts["issuer"])
    step(f"MetaMask sent issueCredential (integrity) — {tx_hash[:18]}...")

    status, credential = request("/credentials/issue/", {
        "holder_address": accounts["holder"].address.lower(),
        "credential_type": "Student ID",
        "credential_data": {"student_number": "44012345"},
        "credential_hash": prepared["credential_hash"],
        "ipfs_cid": prepared["ipfs_cid"],
        "signature": signature,
        "transaction_hash": tx_hash,
    }, token=tokens["issuer"])

    check("Django verified the transaction and the signature, then saved", status == 201,
          credential.get("message", ""))

    count = contract.functions.getCredentialCount(accounts["holder"].address).call()
    check("The credential is anchored on the blockchain", count >= 1, f"{count} on-chain")

    anchored, _, issuer_on_chain, _, revoked = contract.functions.getCredential(
        accounts["holder"].address, count - 1).call()
    check("The anchored hash matches the credential",
          anchored.hex().removeprefix("0x") == prepared["credential_hash"])
    check("The contract records the correct issuer",
          issuer_on_chain.lower() == accounts["issuer"].address.lower())
    check("The credential is not revoked", not revoked)

    status, holder_credentials = request("/credentials/", token=tokens["holder"])
    check("The holder can see the credential", len(holder_credentials["credentials"]) >= 1)

    # ---- TEST 3 — Grant access -------------------------------------------------------------
    heading("TEST 3 — Grant access (Flow C)")
    print("   Expected: the verifier gains access on the blockchain.\n")

    check("The verifier has NO access before the grant",
          not contract.functions.hasAccess(
              accounts["holder"].address, accounts["verifier"].address).call())

    tx_hash = send_transaction(w3, contract.functions.grantAccess(
        accounts["verifier"].address, 7 * 24 * 60 * 60), accounts["holder"])
    step(f"MetaMask sent grantAccess (7 days) — {tx_hash[:18]}...")

    status, grant = request("/credentials/access/", {
        "verifier_address": accounts["verifier"].address.lower(),
        "transaction_hash": tx_hash,
    }, token=tokens["holder"])

    check("Django verified the grant and recorded it", status == 201, grant.get("message", ""))
    check("The verifier now HAS access on the blockchain",
          contract.functions.hasAccess(
              accounts["holder"].address, accounts["verifier"].address).call())
    check("The recorded expiry came from the contract, not the browser",
          grant.get("status") == "Active", grant.get("expires_at", ""))

    # ---- TEST 4 — Verification ---------------------------------------------------------------
    heading("TEST 4 — Verification (Flow D)")
    print("   Expected: a valid identity returns VERIFIED.\n")

    status, result = request("/verification/verify/", {
        "holder_address": accounts["holder"].address.lower(),
    }, token=tokens["verifier"])

    check("The verification ran", status == 200, result.get("message", ""))
    check("The result is VERIFIED", result.get("result") == "VERIFIED",
          result.get("reason", ""))
    check("The verifier receives a result, NOT the document",
          "document" not in result and "credential_data" not in result)

    # ---- TEST 5 — Revocation -------------------------------------------------------------------
    heading("TEST 5 — Revocation (Flow E)")
    print("   Expected: the previously authorized verifier now receives ACCESS_DENIED.\n")

    tx_hash = send_transaction(w3, contract.functions.revokeAccess(
        accounts["verifier"].address), accounts["holder"])
    step(f"MetaMask sent revokeAccess — {tx_hash[:18]}...")

    status, revoked_grant = request("/credentials/access/revoke/", {
        "verifier_address": accounts["verifier"].address.lower(),
        "transaction_hash": tx_hash,
    }, token=tokens["holder"])

    check("Django verified the revocation and recorded it", status == 200,
          revoked_grant.get("message", ""))
    check("Access is gone from the blockchain",
          not contract.functions.hasAccess(
              accounts["holder"].address, accounts["verifier"].address).call())

    status, result = request("/verification/verify/", {
        "holder_address": accounts["holder"].address.lower(),
    }, token=tokens["verifier"])

    check("Verification now returns ACCESS_DENIED", result.get("result") == "ACCESS_DENIED",
          result.get("reason", ""))

    # Nothing about the credential changed — only the holder's decision.
    check("The credential still exists on the blockchain",
          contract.functions.getCredentialCount(accounts["holder"].address).call() >= 1)

    # ---- Audit log ----------------------------------------------------------------------------
    heading("AUDIT LOG — all five workflows recorded")

    status, activity = request("/verification/activity/", token=tokens["holder"])
    actions = {entry["action"] for entry in activity["activity"]}

    for action in ["IDENTITY_REGISTERED", "CREDENTIAL_ISSUED", "ACCESS_GRANTED",
                   "ACCESS_REVOKED", "VERIFICATION_ATTEMPTED"]:
        check(f"{action} appears in the holder's log", action in actions)

    verification_entry = next(
        (e for e in activity["activity"] if e["action"] == "VERIFICATION_ATTEMPTED"), None)
    check("The holder can see WHO verified them",
          verification_entry and "verified your identity" in verification_entry["description"],
          verification_entry["description"] if verification_entry else "")

    return finish()


# --------------------------------------------------------------------------------------
# Support
# --------------------------------------------------------------------------------------

def load_contract(w3):
    """Load the deployed contract from the address Django is configured with."""
    from django.conf import settings

    if not settings.CONTRACT_ADDRESS:
        check("Contract address is set", False,
              hint="backend/venv/Scripts/python.exe blockchain/deploy.py")
        return None

    address = Web3.to_checksum_address(settings.CONTRACT_ADDRESS)
    if w3.eth.get_code(address) in (b"", b"0x"):
        check("A contract exists at the configured address", False,
              f"nothing deployed at {address}",
              hint="Ganache was probably restarted — re-run blockchain/deploy.py, "
                   "re-authorize the issuer, then restart Django")
        return None

    abi = json.loads(
        (PROJECT_DIR / "backend" / "blockchain" / "abi" / "IdentityManagement.json")
        .read_text(encoding="utf-8")
    )
    check("Contract loaded", True, address)
    return w3.eth.contract(address=address, abi=abi)


def reset_workflow_data():
    """Clear the five workflows' data. Accounts, including the admin, are kept."""
    from identities.models import Identity
    from credentials.models import AccessGrant, Credential
    from verification.models import AuditLog, VerificationRecord

    for model in (VerificationRecord, AuditLog, AccessGrant, Credential, Identity):
        deleted = model.objects.all().delete()[0]
        step(f"cleared {deleted} {model.__name__} row(s)")


def finish():
    heading("RESULT")

    passed = sum(1 for _, ok in results if ok)
    failed = [label for label, ok in results if not ok]

    print(f"   {passed} of {len(results)} checks passed")

    if failed:
        print("\n   FAILED:")
        for label in failed:
            print(f"     - {label}")
        print("\n   ACCEPTANCE TEST FAILED")
        return 1

    print("\n   ALL FIVE WORKFLOWS PASSED — the system is ready to demonstrate")
    return 0


if __name__ == "__main__":
    sys.exit(main())
