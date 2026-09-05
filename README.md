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

### 3. Fill in `backend/.env`

Copy `.env.example` and set `PINATA_JWT` (from the Pinata dashboard) and
`BLOCKCHAIN_RPC_URL` (Ganache shows its RPC URL on startup — the GUI uses port 7545, the
CLI uses 8545). `CONTRACT_ADDRESS` is filled in by the deploy script in Phase 4.

---

## Assigning a role

A wallet that signs in for the first time has the role `UNASSIGNED` and sees a "pending
approval" screen. To give it a role:

1. Open http://127.0.0.1:8000/admin/
2. Go to **Users**
3. Set the wallet's **Role** to Holder, Issuer or Verifier and save

An Issuer additionally needs `addIssuer()` called on the smart contract before it can issue
credentials — the database role alone is not enough, by design.

---

## Running the tests

```bash
cd backend && venv/Scripts/python.exe manage.py test
```

```bash
cd frontend && npm run build
```

---

## Project structure

```
backend/     Django + DRF API, SQLite, blockchain and IPFS services
frontend/    React + Vite, plain CSS with design tokens
blockchain/  Hardhat project and IdentityManagement.sol   (from Phase 4)
docs/        Architecture, API, contract and testing documentation
             docs/source/ holds the three original FYP documents
```

---

## Documentation

| File | Contents |
| --- | --- |
| [ARCHITECTURE.md](ARCHITECTURE.md) | How the components fit together and why |
| [IMPLEMENTATION_PROGRESS.md](IMPLEMENTATION_PROGRESS.md) | Phase-by-phase status and test results |
| [CLAUDE.md](CLAUDE.md) | The project's rules and confirmed design decisions |

---

## Security notes for the report

- The application never asks for, receives, or stores a private key or seed phrase.
  MetaMask holds the key and returns only signatures.
- No personal data is written to the blockchain — only SHA-256 hashes and IPFS references.
- Login nonces are single-use, which prevents a captured signature from being replayed.
- **Known limitation:** documents on IPFS are not encrypted, so anyone holding a CID can
  read the document. This is a deliberate scope decision for the prototype.
