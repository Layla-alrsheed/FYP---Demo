# Architecture

Blockchain-Based Personal Digital Identity Management System (FYP prototype).

This document explains **how the pieces fit together**. Read it before reading any code.

---

## 1. The idea in one paragraph

A person (the **Holder**) owns their identity. They upload an identity document; the system
computes a SHA-256 fingerprint of it, stores the document off-chain on IPFS, and writes only
the fingerprint and the IPFS address onto the Ethereum blockchain. An authorized organization
(the **Issuer**) can issue them a signed credential, anchored the same way. When someone (a
**Verifier**) wants to check the identity, the Holder must first grant them time-limited
access through a blockchain transaction. The Verifier then asks the system to verify; the
system re-downloads the document, re-computes the hash, and compares it against the hash on
the blockchain. If the document was tampered with, the hashes will not match and verification
fails. The Holder can revoke access at any moment, and the Verifier immediately loses the
ability to verify.

No personal data is ever written to the blockchain — only hashes and references.

---

## 2. Component map

```
┌──────────────────────────────────────────────────────────────────┐
│                          BROWSER                                 │
│                                                                  │
│   React + Vite  ◄──────────►  MetaMask                           │
│   (the UI)                    (holds the private key,            │
│      │                         signs messages + transactions)    │
│      │                              │                            │
└──────┼──────────────────────────────┼────────────────────────────┘
       │ HTTP + JWT                   │ ethers.js
       │ (JSON REST)                  │ (writes to the chain)
       ▼                              │
┌───────────────────────────┐         │
│   Django + DRF            │         │
│                           │         │
│   accounts/      auth     │         │
│   identities/    Flow A   │         │
│   credentials/   Flow B   │         │
│   verification/  Flow D   │         │
│   blockchain/    web3.py  │─────────┤ (reads only)
│   ipfs/          Pinata   │         │
│         │                 │         │
│         ▼                 │         │
│     SQLite (metadata)     │         │
└─────────┬─────────────────┘         │
          │                           │
          │ HTTPS                     ▼
          ▼                  ┌──────────────────────┐
   ┌─────────────┐           │  Ganache             │
   │  Pinata     │           │  (local Ethereum)    │
   │  (IPFS)     │           │                      │
   │             │           │  IdentityManagement  │
   │  documents  │           │  .sol                │
   └─────────────┘           └──────────────────────┘
```

## 3. Who is responsible for what

| Layer | Responsibility | Explicitly NOT responsible for |
| --- | --- | --- |
| **React** | Screens, forms, showing results, asking MetaMask to sign | Hashing, uploading to IPFS, deciding if something is verified |
| **MetaMask** | Storing the private key, signing the login nonce, signing and sending transactions | Anything the app can do without a key |
| **Django** | REST API, roles, metadata, SHA-256, IPFS upload/download, verification logic, reading the chain | Holding user private keys, sending user transactions |
| **Smart contract** | The trusted record: who is registered, who is an authorized issuer, which hashes are anchored, who has access and until when | Downloading files, computing SHA-256 over an IPFS document |
| **IPFS (Pinata)** | Storing the actual documents off-chain | Access control |
| **SQLite** | A convenient, queryable copy of the metadata for the UI | Being the source of truth — the chain is |

### The most important architectural constraint

**Solidity cannot fetch an IPFS file, and cannot hash one.** A smart contract has no network
access. So the hash comparison is *not* done on-chain, even though `phase1.md`'s Flow D
diagram draws it that way. The real flow is:

```
Django downloads the document from IPFS
        ↓
Django computes SHA-256 over the bytes
        ↓
Django reads the anchored hash FROM the contract
        ↓
Django compares the two
```

The blockchain's job is to be the tamper-proof place the trusted hash is *stored*, not the
thing that does the comparing. Students must be able to explain this distinction — it is the
most likely question a supervisor will ask.

## 4. Trust model — why the chain is the source of truth

SQLite is convenient but a database row can be edited by anyone with server access. The
blockchain record cannot. So for any security decision the code reads the **contract**, never
the database:

- "Does this verifier have access?" → `hasAccess()` on the contract.
- "Is this hash the real one?" → the hash stored in the contract.
- "Is this address an authorized issuer?" → the issuer registry in the contract.

The database is used for listing, filtering and display only.

## 5. Data model (SQLite)

```
User                Identity              Credential            AccessGrant
────                ────────              ──────────            ───────────
id                  id                    id                    id
wallet_address ◄─┐  owner ──────────────► holder                holder
role             ├─ document_hash         issuer ───────────►   verifier
created_at       │  ipfs_cid              credential_type       expires_at
                 │  blockchain_tx_hash    credential_hash       revoked
                 │  created_at            ipfs_cid              blockchain_tx_hash
                 │                        signature
                 └────────────────────────issued_at        AuditLog
                                          status           ────────
                                          blockchain_tx_hash  actor
                                                              action
                                                              transaction_hash
                                                              created_at

AuthNonce                 VerificationRecord
─────────                 ──────────────────
wallet_address            verifier
nonce                     holder
used                      credential
created_at                credential_type
                          result
                          reason
                          created_at
```

`wallet_address` is the identity of a user — there is no password anywhere in this system.

**Why `VerificationRecord` is separate from `AuditLog`.** `AuditLog` is a free-text activity
feed — "who did what, when". A verification history has to be queryable by *result*
("show me the failed ones"), and that needs the outcome as a field with fixed choices rather
than a phrase parsed out of a sentence. Both rows are written on every verification.

**Why `AuthNonce` exists.** A login challenge is stored so it can be used exactly once; see
§6. Deleting or marking it used is what prevents a captured signature being replayed.

## 6. Authentication flow (no passwords)

```
React: "connect wallet"  →  MetaMask returns the address
        ↓
GET  /api/auth/nonce/?wallet_address=0x...   →  Django creates a random nonce, stores it
        ↓
MetaMask signs the nonce message (personal_sign)
        ↓
POST /api/auth/login/  { wallet_address, signature }
        ↓
Django recovers the signer address from the signature (eth_account)
        ↓
recovered == wallet_address ?  →  yes: issue JWT, delete the nonce
                                  no: 401
```

The nonce is single-use, so a captured signature cannot be replayed.

## 7. The five workflows

```
A. REGISTER      Holder → upload doc → Django: SHA-256 + Pinata → CID
                 → MetaMask: registerIdentity(hash, cid) → tx hash saved

B. ISSUE         Issuer → fills credential → Django: hash + Pinata
                 → MetaMask: issuer signs the hash, then issueCredential(...)
                 → Django recovers signer, checks it is an authorized issuer

C. GRANT         Holder → picks verifier + duration
                 → MetaMask: grantAccess(verifier, expiry) → recorded on-chain

D. VERIFY        Verifier → asks to verify a holder
                 → Django: hasAccess()? → fetch from IPFS → SHA-256
                 → compare with on-chain hash → check issuer signature
                 → VERIFIED / NOT_VERIFIED / ACCESS_DENIED /
                   CREDENTIAL_INVALID / CREDENTIAL_REVOKED

E. REVOKE        Holder → MetaMask: revokeAccess(verifier)
                 → the same verification in D now returns ACCESS_DENIED
```

## 8. Repository layout

```
FYP - Demo/
├── backend/            Django project
│   ├── config/         settings, root urls
│   ├── accounts/       User model, wallet auth, roles
│   ├── identities/     Flow A
│   ├── credentials/    Flow B
│   ├── verification/   Flow D
│   ├── blockchain/     web3.py service (all chain reads live here)
│   └── ipfs/           Pinata service + SHA-256
├── frontend/           React + Vite
├── blockchain/         IdentityManagement.sol + compile/deploy/test (Python + solc)
├── docs/
│   ├── source/         the three original FYP documents
│   ├── ARCHITECTURE.md (this file, mirrored at repo root)
│   ├── API.md
│   ├── SMART_CONTRACT.md
│   └── TESTING.md
├── CLAUDE.md
├── IMPLEMENTATION_PROGRESS.md
└── .env.example
```

## 9. Known limitations (be honest about these in the report)

- **Documents on IPFS are not encrypted.** Anyone who learns a CID can read the document.
- **Ganache is a local chain.** It resets when restarted; this is not a public deployment.
- **Pinata is a hosted gateway**, so the demo needs an internet connection.
- **Selective disclosure is coarse.** Access is granted per-verifier for a time window, not
  per-attribute. True attribute-level disclosure would need ZK proofs, which are out of scope.
- **SQLite and the single Django process** are fine for a prototype, not for scale.
