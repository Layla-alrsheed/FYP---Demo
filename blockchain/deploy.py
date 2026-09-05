"""
Deploy IdentityManagement.sol to Ganache and record the address.

WHAT DOES "DEPLOYING" MEAN?
    Sending a transaction whose payload is the compiled bytecode, with no recipient. The
    network executes the constructor and stores the resulting program at a brand-new
    address. From then on, that address IS the contract — every later call is a transaction
    sent to it.

    A contract's address is not chosen; it is derived from the deployer's address and their
    transaction count. So redeploying always produces a NEW address, and the old contract
    keeps existing with its old data. That is why the address must be written into
    configuration rather than hard-coded anywhere.

WHAT THIS SCRIPT DOES
    1. Compiles the contract (so the deployed code always matches the source).
    2. Deploys it to Ganache.
    3. Writes CONTRACT_ADDRESS into backend/.env, so Django and React pick it up.
    4. Optionally authorizes an issuer address in the same run.

RUN IT:
    backend/venv/Scripts/python.exe blockchain/deploy.py
    backend/venv/Scripts/python.exe blockchain/deploy.py --issuer 0xYourIssuerWallet

IMPORTANT: Ganache's Quickstart creates a NEW chain each time it starts, which wipes every
deployed contract. If the app suddenly cannot find the contract, re-run this script.
"""

import argparse
import json
import re
import sys
from pathlib import Path

from web3 import Web3

import compile as compiler  # reuse the compile step, so source and deployment never drift

BLOCKCHAIN_DIR = Path(__file__).resolve().parent
PROJECT_DIR = BLOCKCHAIN_DIR.parent
ENV_PATH = PROJECT_DIR / "backend" / ".env"
DEPLOYMENT_PATH = BLOCKCHAIN_DIR / "build" / "deployment.json"

GANACHE_URL = "http://127.0.0.1:7545"


def connect():
    """Connect to Ganache, with a clear message if it is not running."""
    w3 = Web3(Web3.HTTPProvider(GANACHE_URL))

    if not w3.is_connected():
        print(
            f"Cannot reach Ganache at {GANACHE_URL}.\n\n"
            "Open the Ganache application and click QUICKSTART, then run this again.\n"
            'To launch it:  Start-Process "shell:AppsFolder\\GanacheUI_rb4352f0jd4m2!GanacheUI"',
            file=sys.stderr,
        )
        sys.exit(1)

    return w3


def update_env_file(address):
    """Write CONTRACT_ADDRESS into backend/.env, replacing any previous value.

    WHY WRITE IT TO A FILE INSTEAD OF PRINTING IT?
        Because a human copying a 42-character address between windows will eventually get
        it wrong, and a single wrong character means Django silently talks to an address
        where no contract exists. Automating it removes that whole class of mistake.
    """
    if not ENV_PATH.exists():
        print(f"  ! {ENV_PATH} does not exist — copy .env.example to backend/.env first")
        return False

    content = ENV_PATH.read_text(encoding="utf-8")
    line = f"CONTRACT_ADDRESS={address}"

    if re.search(r"^CONTRACT_ADDRESS=.*$", content, flags=re.MULTILINE):
        content = re.sub(r"^CONTRACT_ADDRESS=.*$", line, content, flags=re.MULTILINE)
    else:
        content = content.rstrip("\n") + f"\n{line}\n"

    ENV_PATH.write_text(content, encoding="utf-8")
    return True


def main():
    parser = argparse.ArgumentParser(description="Deploy IdentityManagement to Ganache")
    parser.add_argument(
        "--issuer",
        help="A wallet address to authorize as an issuer immediately after deployment.",
    )
    args = parser.parse_args()

    w3 = connect()

    # Ganache unlocks its accounts, so we can send transactions as any of them without
    # handling private keys. Account 0 deploys, and therefore becomes the contract owner —
    # the only address allowed to authorize issuers.
    deployer = w3.eth.accounts[0]

    print(f"Network:   {GANACHE_URL}  (chain id {w3.eth.chain_id})")
    print(f"Deployer:  {deployer}")
    print(f"Balance:   {w3.from_wei(w3.eth.get_balance(deployer), 'ether'):.2f} ETH\n")

    print("Compiling...")
    abi, bytecode = compiler.compile_contract()

    print("Deploying...")
    factory = w3.eth.contract(abi=abi, bytecode=bytecode)
    tx_hash = factory.constructor().transact({"from": deployer})

    # A transaction is not finished when it is sent — it is finished when it is MINED into a
    # block. This waits for the receipt, which is also the only place the new contract's
    # address appears.
    receipt = w3.eth.wait_for_transaction_receipt(tx_hash)
    address = receipt.contractAddress

    print(f"  address:  {address}")
    print(f"  tx:       {receipt.transactionHash.hex()}")
    print(f"  block:    {receipt.blockNumber}")
    print(f"  gas used: {receipt.gasUsed:,}\n")

    contract = w3.eth.contract(address=address, abi=abi)

    # A sanity check: read something back. If the constructor did not run correctly, or the
    # ABI does not match the deployed code, this is where it shows up — immediately, rather
    # than as a confusing failure in Django later.
    on_chain_owner = contract.functions.owner().call()
    assert on_chain_owner == deployer, "owner mismatch — deployment did not work as expected"
    print(f"Verified:  owner() returns {on_chain_owner}")

    # Optionally authorize an issuer in the same run, since a fresh contract has none and
    # nothing can be issued until one exists.
    if args.issuer:
        issuer = Web3.to_checksum_address(args.issuer)
        issuer_receipt = w3.eth.wait_for_transaction_receipt(
            contract.functions.addIssuer(issuer).transact({"from": deployer})
        )
        print(f"Authorized issuer: {issuer}")
        print(f"  tx: {issuer_receipt.transactionHash.hex()}")

    # A record of this deployment, useful when writing up the project.
    DEPLOYMENT_PATH.parent.mkdir(exist_ok=True)
    DEPLOYMENT_PATH.write_text(
        json.dumps(
            {
                "address": address,
                "deployer": deployer,
                "transactionHash": receipt.transactionHash.hex(),
                "blockNumber": receipt.blockNumber,
                "chainId": w3.eth.chain_id,
                "network": GANACHE_URL,
            },
            indent=2,
        ),
        encoding="utf-8",
    )

    if update_env_file(address):
        print(f"\nWrote CONTRACT_ADDRESS to backend/.env")
    print(f"Wrote deployment record to {DEPLOYMENT_PATH.relative_to(PROJECT_DIR)}")
    print("\nRestart the Django server so it reads the new address.")


if __name__ == "__main__":
    main()
