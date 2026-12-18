# Blockchain-Based Personal Digital Identity Management System

A Final Year Project prototype implementing Self-Sovereign Identity (SSI) with Ethereum
smart contracts, IPFS off-chain storage, and SHA-256 integrity checking.

**Roles:** Holder · Issuer · Verifier
**Workflows:** register identity → issue credential → grant access → verify → revoke

---

## Requirements

| Tool | Version | Notes |
| --- | --- | --- |
| Python | 3.13 | On Windows it is on PATH as `py`, not `python` |
| Node.js | 20+ | Node 26 is installed on the development machine |
| Ganache CLI | latest | The local Ethereum network. Install once with `npm install -g ganache` |
| MetaMask | latest | Browser extension — the only supported wallet |
| Pinata account | free tier | For IPFS storage |

---

## Quick start

After the one-time setup below (virtual environment, `backend/.env`, Ganache CLI), the whole
system starts with one command from the project root:

```powershell
.\start.bat
```

It starts everything in the only order that works:

1. **Ganache CLI** on `http://127.0.0.1:7545` (chain id 1337)
2. **Smart contract** — deployed only if it is not already on the chain
3. **Database migrations** — applied automatically, so a fresh `git pull` never breaks on a
   missing column
4. **Django** on `http://127.0.0.1:8000`
5. **React (Vite)** on `http://localhost:5173`
6. **`scripts/prepare_demo.py`** — creates the demo accounts and checks the system is ready

To force a brand-new contract deployment:

```powershell
.\start.bat /fresh
```

Closing the launcher window does **not** stop the servers — close the "Ganache",
"Django backend" and "React frontend" windows for that.

---

## Setup

### 1. Backend

```bash
cd backend
py -m venv venv
venv/Scripts/python.exe -m pip install -r requirements.txt
cp ../.env.example .env
venv/Scripts/python.exe manage.py migrate
venv/Scripts/python.exe manage.py createsuperuser
```

`createsuperuser` asks for a **wallet address** rather than a username — that is expected,
because users in this system are identified by their Ethereum address. Any placeholder
address works for the admin account.

Run it:

```bash
cd backend && venv/Scripts/python.exe manage.py runserver
```

- API: http://127.0.0.1:8000/api/health/
- Admin (where roles are assigned): http://127.0.0.1:8000/admin/

### 2. Frontend

```bash
cd frontend
npm install
npm run dev
```

Opens at http://localhost:5173.

### 3. Blockchain

Ganache runs as a **command-line process**, not the desktop app. `start.bat` launches it
for you with:

```bash
ganache --db ganache-data --wallet.mnemonic "test test test test test test test test test test test junk" --port 7545 --chain.chainId 1337
```

- `--db ganache-data` keeps the chain in the `ganache-data/` folder inside the project, so
  deployed contracts and on-chain data **survive restarts**.
- The fixed mnemonic gives the same ten accounts every run, on every teammate's machine.

To start from an empty chain, close the Ganache window, delete `ganache-data/`, then run
`start.bat` again — it notices the contract is missing and redeploys it.

To compile, test and deploy the contract by hand (Ganache must be running):

```bash
backend/venv/Scripts/python.exe blockchain/compile.py
```

```bash
backend/venv/Scripts/python.exe blockchain/tests/test_identity_management.py
```

```bash
backend/venv/Scripts/python.exe blockchain/deploy.py
```

`deploy.py` writes `CONTRACT_ADDRESS` into `backend/.env` for you. Restart Django afterwards
so it picks up the new address — Django reads it only once, at startup.

There is no Hardhat or Truffle in this project — `solc` is called directly from Python, and
`compile.py` downloads the compiler on first use.

### 4. Document storage (Pinata / IPFS)

Identity documents are stored on IPFS, not on the blockchain — only their SHA-256 hash and
CID go on-chain.

1. Create a free account at [pinata.cloud](https://pinata.cloud).
2. Go to **API Keys → New Key**, enable **Admin** (or at minimum `pinFileToIPFS`), and copy
   the **JWT** it shows you. The JWT is only displayed once.
3. Put it in `backend/.env`:

```
PINATA_JWT=eyJhbGciOi...your-token-here
```

Verify it works — the five live storage tests only run once the token is present:

```bash
cd backend && venv/Scripts/python.exe manage.py test ipfs
```

`.env` is git-ignored, so the token is never committed.

**If Python reports `CERTIFICATE_VERIFY_FAILED` while curl and your browser work fine**, it
means antivirus or corporate software is inspecting HTTPS traffic. Python does not read the
operating system's certificate store by default. The project installs `truststore` and
enables it at the top of `config/settings.py` to fix this; make sure dependencies are
installed. Note this does **not** disable certificate checking — it only tells Python where
the machine keeps its trusted authorities.

> **Note for the report:** documents are uploaded unencrypted. A CID is not secret — anyone
> who learns one can fetch the document from a public gateway. This is a deliberate scope
> decision for the prototype and is listed as a known limitation.

`BLOCKCHAIN_RPC_URL` already defaults to Ganache's port 7545, and `CONTRACT_ADDRESS` is
written automatically by `deploy.py`.

---

## Roles: request and approval

Users sign in with **MetaMask** (wallet signature, then a JWT). A wallet that signs in for the
first time has no role yet:

1. **The user requests a role.** The Role Selection page asks which role they want and who
   they are:

   | Requested role | Details asked for | Organization type |
   | --- | --- | --- |
   | Holder | First and last name | — |
   | Issuer | Organization name | **University** only |
   | Verifier | Organization name | **Government** or **Company** |

   The organization-type rule is enforced in both the React form and the Django serializer.
2. **The request waits for review.** The user sees a "pending approval" screen.
3. **The admin decides.** In http://127.0.0.1:8000/admin/ → **Users**, select the account(s)
   and run the **Approve** or **Reject** requests action. Approval copies the requested role
   into the account's role; rejection clears the request so the user can submit a new one.

An approved Issuer additionally needs authorizing **on the smart contract**:

```bash
cd backend && venv/Scripts/python.exe manage.py authorize_issuer 0xTheIssuerWallet
```

```bash
cd backend && venv/Scripts/python.exe manage.py authorize_issuer --list
```

**Both halves are required, by design.** The Django role decides what the interface offers
them; the contract decides whether their transaction actually succeeds. Setting only the role
gives an issuer whose transactions revert; authorizing only on-chain gives a wallet the
contract trusts but the UI provides no way to use. The contract must never depend on our
database for a security decision, which is exactly why they are separate.

`--list` shows both columns side by side and flags any mismatch.

---

## Running the tests

```bash
cd backend && venv/Scripts/python.exe manage.py test
```

```bash
cd frontend && npm run build
```

Smart contract tests need Ganache running:

```bash
backend/venv/Scripts/python.exe blockchain/tests/test_identity_management.py
```

---

## Project structure

```
backend/     Django + DRF API, SQLite, blockchain and IPFS services
frontend/    React + Vite, plain CSS with design tokens
blockchain/  IdentityManagement.sol, plus compile/deploy/test scripts (Python + solc)
```

---

## Before a demonstration

```bash
backend/venv/Scripts/python.exe scripts/prepare_demo.py
```

```bash
backend/venv/Scripts/python.exe scripts/acceptance_test.py --reset
```

The first leaves the system ready to present (`start.bat` already runs it as its last step);
the second proves all five workflows work.

To wipe the local database records (identities, credentials, grants, verification logs)
while keeping the accounts, add `--reset-local`:

```bash
backend/venv/Scripts/python.exe scripts/prepare_demo.py --reset-local
```

If it reports that the demo holder is already registered on-chain, close the Django window,
run `start.bat /fresh` to deploy a new contract, then run the command above again.
