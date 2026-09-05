# CLAUDE.md — Project Rules

## Project

**Blockchain-Based Personal Digital Identity Management System** — a Final Year Project
(FYP) academic prototype based on the Self-Sovereign Identity (SSI) model.

Three roles: **Holder**, **Issuer**, **Verifier**.

Five core workflows, in order:

1. Holder identity registration
2. Credential issuance by an authorized Issuer
3. Holder grants a Verifier time-limited access
4. Verifier verifies the identity
5. Holder revokes access → verification then fails

## Source documents

These three files define the project. Re-read them when a requirement is unclear.

| File | Role |
| --- | --- |
| `docs/source/phase1.md` | The FYP thesis (chapters 1–3): abstract, literature review, requirements, architecture, sequence diagrams, security mechanisms. **The source of truth for what the system must do.** |
| `docs/source/UIUX_DESIGN_MASTER_PROMPT.md` | Binding UI/UX rules. |
| `docs/source/IMPLEMENTATION_GUIDE.md` | The 15-phase roadmap and the teaching requirements. |

## Technology stack — do not add to this

Django + Django REST Framework + SQLite · React + Vite · Solidity + Hardhat + Ganache ·
MetaMask · web3.py + ethers.js · Pinata (IPFS) · SHA-256.

**Explicitly banned** unless the user asks: Kubernetes, Docker, microservices, Redis,
Celery, zero-knowledge proofs, DID/W3C-VC infrastructure, multi-chain support, Tailwind,
MUI/Chakra, any UI component library, any state-management library beyond React Context.

## Confirmed decisions

These were decided by the student on 2026-09-06. Do not silently change any of them; if one
looks wrong, explain the problem and wait.

1. **IPFS = Pinata (hosted).** API key/JWT lives in `backend/.env`. Wrap all Pinata calls in
   one `ipfs` service so the provider can be swapped in a single file. Needs internet during
   the demo — say so in the demo runbook.
2. **Blockchain = Ganache only** (Ganache UI 2.7.1, AppX package, RPC on
   `http://127.0.0.1:7545`). **Do not install Hardhat, Truffle, or any JavaScript
   blockchain toolchain** — the student explicitly rejected them on 2026-09-06.

   The toolchain is therefore Python: `solcx` compiles the Solidity, and `web3.py` deploys
   and tests it against a running Ganache chain. This keeps one language for all backend and
   contract work, and reuses the exact web3.py code Phase 5 needs anyway.

   Contract tests live in `blockchain/tests/` and require Ganache to be running. Launch the
   GUI with:
   `Start-Process "shell:AppsFolder\GanacheUI_rb4352f0jd4m2!GanacheUI"` then click QUICKSTART.
3. **MetaMask signs every state-changing transaction** (register, issue, grant, revoke) from
   React via ethers.js. Django **reads** the chain with web3.py and stores metadata. Django
   never holds a user private key. Exception: the one-time `addIssuer()` setup may use the
   deployer account.
4. **Django computes SHA-256 and uploads to IPFS.** The file is POSTed to Django; Django
   returns `{document_hash, ipfs_cid}`; React then sends those to the contract through
   MetaMask. Verification re-hashes server-side using the same code path.
5. **Roles are assigned by the Django admin.** A wallet that authenticates but has no role
   sees a "pending role assignment" screen. Issuers additionally need `addIssuer()` called
   on-chain before they can issue — keep both checks, because "unauthorized issuer is
   rejected" is a required test.
6. **Auth = JWT (djangorestframework-simplejwt)** after nonce-signature verification. React
   stores the token and sends `Authorization: Bearer <token>`.
7. **The Issuer signs the credential hash in MetaMask.** Django recovers the signer address
   with `eth_account` and confirms it is an authorized issuer.
8. **Documents are uploaded to IPFS unencrypted.** Note this as a known limitation in
   `docs/TESTING.md` and the final report — anyone holding the CID can read the document.
9. **Styling = plain CSS with design tokens.** One `styles/tokens.css` holding CSS variables
   for color/spacing/type, plus small per-component `.css` files. No CSS framework.
10. **Pacing: phases 0–2 run together, then stop after every phase** for approval.

## Working rules

### Phase discipline
- Follow the 15-phase roadmap in `docs/source/IMPLEMENTATION_GUIDE.md` in order.
- Before a phase: state what is being built, which files change, how it will be tested.
- After a phase: run the tests, report real pass/fail output, update
  `IMPLEMENTATION_PROGRESS.md`, produce the completion report using the guide's template,
  then **stop and wait**.
- Never mark a phase complete without test evidence. Never skip a phase silently.

### Teaching requirement (this is not optional)
The students must be able to defend this code to a supervisor. For every phase, explain the
concept in plain language *before or beside* the code: what it is, why it exists, which file
owns it, how the data flows, what could go wrong. Explain the lines that carry the real
logic — hashing, signature recovery, `require` statements, access checks — not trivial
syntax. Prefer explicit, readable code over clever abstractions.

### UI rules (from the UI/UX master prompt)
- No gradients, glassmorphism, neon, hero sections, floating blobs, decorative 3D, or fake
  charts and statistics. Every number on screen must come from real system data.
- One primary color (deep blue/navy). Semantic colors only: green = verified, red = revoked
  or error, orange = pending, gray = secondary.
- Sidebar + main content layout on desktop; sidebar becomes a menu on mobile. Test at
  1440px, 768px, 375px.
- Truncate hashes and addresses visually (`0x71A3...9A92`) with a copy button.
- Every list needs an empty state, every async action a loading state, every failure a plain
  human-language error. Never surface `execution reverted` or a raw stack trace to the user.
- Status must never be conveyed by color alone — pair it with text (`✓ Verified`).
- Do not invent screens or features that are not in the FYP requirements.

### Code
- Keep Django apps few: `config`, `accounts`, `identities`, `credentials`, `verification`,
  `blockchain`, `ipfs`.
- Keep all web3.py calls inside the `blockchain` service — never scattered through views.
- Secrets go in `.env` (git-ignored) with a committed `.env.example`. Never commit a key.

### Environment (Windows)
- Python 3.13 is on PATH as `py`, not `python`. Use `py -m venv`, then the venv's `python`.
- Node 26 / npm 11 are installed. Docker is not installed and must not be required.
- Ganache and MetaMask are installed by the student, not by the agent.
