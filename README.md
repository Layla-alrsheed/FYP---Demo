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
| Ganache | latest | The local Ethereum network (needed from Phase 4) |
| MetaMask | latest | Browser extension (needed from Phase 3) |
| Pinata account | free tier | For IPFS storage (needed from Phase 6) |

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

Open the **Ganache** app and click **QUICKSTART**. It runs on `http://127.0.0.1:7545`
(chain id 1337). To launch it from a terminal:

```bash
powershell -c "Start-Process 'shell:AppsFolder\GanacheUI_rb4352f0jd4m2!GanacheUI'"
```

Then compile, test and deploy the contract:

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
so it picks up the new address.

> **Ganache's Quickstart creates a fresh chain every time it starts**, which wipes every
> deployed contract. If the app suddenly cannot find the contract, re-run `deploy.py`.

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

## Assigning a role

A wallet that signs in for the first time has the role `UNASSIGNED` and sees a "pending
approval" screen. To give it a role:

1. Open http://127.0.0.1:8000/admin/
2. Go to **Users**
3. Set the wallet's **Role** to Holder, Issuer or Verifier and save

An Issuer additionally needs authorizing **on the smart contract**:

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
docs/        Architecture, API, contract and testing documentation
             docs/source/ holds the three original FYP documents
```

---

## Documentation

| File | Contents |
| --- | --- |
| [ARCHITECTURE.md](ARCHITECTURE.md) | How the components fit together and why |
| [docs/API.md](docs/API.md) | Every endpoint, with the reasoning behind each check |
| [docs/SMART_CONTRACT.md](docs/SMART_CONTRACT.md) | The contract, its rules and its tests |
| [docs/TESTING.md](docs/TESTING.md) | Test coverage, the security checklist, known limitations |
| [docs/REQUIREMENTS_CHECK.md](docs/REQUIREMENTS_CHECK.md) | The build checked against the thesis |
| **[docs/DEMO_RUNBOOK.md](docs/DEMO_RUNBOOK.md)** | **Setup, the demonstration sequence, troubleshooting** |
| [IMPLEMENTATION_PROGRESS.md](IMPLEMENTATION_PROGRESS.md) | Phase-by-phase status and test results |
| [CLAUDE.md](CLAUDE.md) | The project's rules and confirmed design decisions |

## Before a demonstration

```bash
backend/venv/Scripts/python.exe scripts/prepare_demo.py
```

```bash
backend/venv/Scripts/python.exe scripts/acceptance_test.py --reset
```

The first leaves the system ready to present; the second proves all five workflows work. See
[docs/DEMO_RUNBOOK.md](docs/DEMO_RUNBOOK.md) for the full procedure.

---

## Security notes for the report

- The application never asks for, receives, or stores a private key or seed phrase.
  MetaMask holds the key and returns only signatures.
- No personal data is written to the blockchain — only SHA-256 hashes and IPFS references.
- Login nonces are single-use, which prevents a captured signature from being replayed.
- **Known limitation:** documents on IPFS are not encrypted, so anyone holding a CID can
  read the document. This is a deliberate scope decision for the prototype.
