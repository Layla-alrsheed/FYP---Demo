"""
Compile IdentityManagement.sol.

WHAT DOES "COMPILING" A CONTRACT MEAN?
    Solidity is a human-readable language. The Ethereum network only understands EVM
    bytecode. The compiler (solc) translates one into the other and produces two outputs
    the rest of the project depends on:

        BYTECODE  the compiled program, sent to the network to deploy the contract
        ABI       the "Application Binary Interface" — a JSON description of every function
                  and event, listing names and parameter types

WHY DOES THE ABI MATTER SO MUCH?
    A deployed contract is just bytes on the chain. It carries no description of itself. So
    any program that wants to call it needs the ABI to know that, say, `grantAccess` takes
    an address and a uint256, and how to encode those into the bytes the network expects.
    web3.py in Django and ethers.js in React both read this same file. If the contract
    changes and the ABI is not regenerated, calls fail in confusing ways — so this script
    always writes a fresh copy to both places.

WHY CALL THE solc BINARY DIRECTLY?
    It is the official compiler, and invoking it needs nothing but the standard library. It
    also keeps this project free of a JavaScript toolchain: Ganache is the only blockchain
    tool installed, exactly as decided.

RUN IT:
    backend/venv/Scripts/python.exe blockchain/compile.py
"""

import json
import subprocess
import sys
import urllib.request
from pathlib import Path

BLOCKCHAIN_DIR = Path(__file__).resolve().parent
PROJECT_DIR = BLOCKCHAIN_DIR.parent
CONTRACT_PATH = BLOCKCHAIN_DIR / "contracts" / "IdentityManagement.sol"
BUILD_DIR = BLOCKCHAIN_DIR / "build"
SOLC_PATH = BLOCKCHAIN_DIR / "bin" / "solc.exe"

# The compiler version is pinned deliberately. Different solc versions can produce different
# bytecode, and an FYP must be reproducible: the same source must compile to the same
# contract on an examiner's machine as on ours.
SOLC_VERSION = "0.8.24"
SOLC_URL = f"https://github.com/argotorg/solidity/releases/download/v{SOLC_VERSION}/solc-windows.exe"


def ensure_compiler():
    """Download solc once if this machine does not have it.

    The binary is ~9 MB, so it is git-ignored rather than committed; this function fetches
    it on a fresh clone.
    """
    if SOLC_PATH.exists():
        return

    print(f"solc not found — downloading {SOLC_VERSION} (~9 MB, one time)...")
    SOLC_PATH.parent.mkdir(parents=True, exist_ok=True)
    urllib.request.urlretrieve(SOLC_URL, SOLC_PATH)
    print(f"  saved to {SOLC_PATH.relative_to(PROJECT_DIR)}")


def compile_contract():
    """Compile the contract and return (abi, bytecode)."""
    ensure_compiler()

    source = CONTRACT_PATH.read_text(encoding="utf-8")

    # The "standard JSON" interface is solc's full API: we describe the sources and exactly
    # which outputs we want, and it replies with one JSON document. Asking only for what we
    # need keeps the result small and readable.
    standard_input = {
        "language": "Solidity",
        "sources": {"IdentityManagement.sol": {"content": source}},
        "settings": {
            "outputSelection": {"*": {"*": ["abi", "evm.bytecode.object"]}},
            # The optimizer makes the deployed contract cheaper to call. 200 runs is the
            # conventional default: it balances deployment cost against per-call cost.
            "optimizer": {"enabled": True, "runs": 200},
            # WHY IS THE EVM VERSION PINNED? THIS ONE LINE MATTERS A LOT.
            #
            # Ethereum gets upgrades ("hard forks"), and each one can add new instructions
            # to the virtual machine. solc 0.8.24 targets "shanghai" by default, which uses
            # an instruction called PUSH0 that was introduced in that upgrade.
            #
            # Ganache's built-in EVM is older and does not know PUSH0. Deploying
            # Shanghai-compiled bytecode to it fails immediately with the unhelpful error
            # "VM Exception: invalid opcode" — the chain literally cannot read the program.
            #
            # Targeting "london" produces bytecode that avoids PUSH0, so the same contract
            # runs on Ganache. This is a real, common compatibility trap, and it is worth
            # understanding: the Solidity source is identical either way, but the machine
            # code it compiles to must match what the target chain can execute.
            "evmVersion": "london",
        },
    }

    result = subprocess.run(
        [str(SOLC_PATH), "--standard-json"],
        input=json.dumps(standard_input),
        capture_output=True,
        text=True,
        check=True,
    )
    output = json.loads(result.stdout)

    # solc reports problems in an "errors" list. Entries with severity "warning" are worth
    # printing but do not stop the build; anything else is fatal, so we stop rather than
    # deploying a contract that did not really compile.
    fatal = []
    for problem in output.get("errors", []):
        if problem.get("severity") == "warning":
            print(f"  warning: {problem.get('formattedMessage', '').strip()}")
        else:
            fatal.append(problem.get("formattedMessage", str(problem)))

    if fatal:
        print("\nCompilation failed:\n" + "\n".join(fatal), file=sys.stderr)
        sys.exit(1)

    contract = output["contracts"]["IdentityManagement.sol"]["IdentityManagement"]
    return contract["abi"], contract["evm"]["bytecode"]["object"]


def main():
    abi, bytecode = compile_contract()

    BUILD_DIR.mkdir(exist_ok=True)

    # The full artifact, used by deploy.py.
    artifact_path = BUILD_DIR / "IdentityManagement.json"
    artifact_path.write_text(
        json.dumps({"abi": abi, "bytecode": bytecode}, indent=2), encoding="utf-8"
    )

    # The ABI alone, copied to the two places that call the contract. Writing it
    # automatically means these copies can never drift out of date with the source.
    abi_json = json.dumps(abi, indent=2)

    backend_abi = PROJECT_DIR / "backend" / "blockchain" / "abi"
    backend_abi.mkdir(parents=True, exist_ok=True)
    (backend_abi / "IdentityManagement.json").write_text(abi_json, encoding="utf-8")

    frontend_abi = PROJECT_DIR / "frontend" / "src" / "contracts"
    frontend_abi.mkdir(parents=True, exist_ok=True)
    (frontend_abi / "IdentityManagement.json").write_text(abi_json, encoding="utf-8")

    functions = sorted(item["name"] for item in abi if item.get("type") == "function")
    events = sorted(item["name"] for item in abi if item.get("type") == "event")

    print(f"Compiled with solc {SOLC_VERSION}")
    print(f"  bytecode:  {len(bytecode) // 2:,} bytes")
    print(f"  functions ({len(functions)}): {', '.join(functions)}")
    print(f"  events    ({len(events)}): {', '.join(events)}")
    print("\nWritten:")
    for path in [
        artifact_path,
        backend_abi / "IdentityManagement.json",
        frontend_abi / "IdentityManagement.json",
    ]:
        print(f"  {path.relative_to(PROJECT_DIR)}")


if __name__ == "__main__":
    main()
