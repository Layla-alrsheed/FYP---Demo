# Implementation Progress

Status key: `[ ]` not started · `[~]` in progress · `[x]` complete · `[!]` blocked · `[?]` needs decision

| Phase | Title | Status |
| --- | --- | --- |
| 0 | Repository audit and plan | [x] |
| 1 | Backend foundation | [x] |
| 2 | React foundation | [x] |
| 3 | MetaMask authentication | [ ] |
| 4 | Smart contract | [ ] |
| 5 | Django ↔ blockchain integration | [ ] |
| 6 | IPFS integration | [ ] |
| 7 | Identity registration (Flow A) | [ ] |
| 8 | Credential issuance (Flow B) | [ ] |
| 9 | Grant access (Flow C) | [ ] |
| 10 | Verification (Flow D) | [ ] |
| 11 | Revocation (Flow E) | [ ] |
| 12 | Audit log | [ ] |
| 13 | Security and validation | [ ] |
| 14 | Final testing | [ ] |
| 15 | Demonstration preparation | [ ] |

---

## Phase 0 — Repository audit and plan `[x]`

**Objective.** Understand the starting point and record the architecture before writing code.

**Findings.**
- `C:\FYP - Demo` was completely empty. This is a greenfield build — there is no existing
  code, no conflicting stack, and nothing to migrate.
- Environment: Python 3.13.5 (on PATH as `py`, **not** `python`), Node 26.3.1, npm 11.16.0,
  git 2.53. Docker is **not** installed. No IPFS binary is installed.
- Three source documents were supplied and are now stored in `docs/source/`.
- Two genuine contradictions were found between the documents and resolved with the student
  (recorded in `CLAUDE.md`):
  1. *Who signs transactions* — `phase1.md` says MetaMask, the implementation guide says
     Django. **Resolved: MetaMask signs all writes; Django only reads.**
  2. *Where hashing and IPFS upload happen* — `phase1.md` says the frontend, the guide says
     Django. **Resolved: Django.**
- A third conflict needs no decision but must be understood: `phase1.md` Flow D draws the
  smart contract fetching from IPFS and comparing hashes. **Solidity cannot do this.** The
  comparison happens in Django. Documented in `ARCHITECTURE.md` §3.

**Files created.** `CLAUDE.md`, `ARCHITECTURE.md`, `IMPLEMENTATION_PROGRESS.md`,
`README.md`, `.env.example`, `.gitignore`, `docs/source/*`.

**Tests.** None — no code yet. Gate is documentation-only.

**Result.** Architecture documented, stack confirmed, ten open questions answered.

**Known issues.** None.

**Next step.** Phase 1.

---

## Phase 1 — Backend foundation `[x]`

**Objective.** A running Django + DRF project with the five models and a health endpoint.

**Planned files.** `backend/config/*`, `backend/accounts/*`, `backend/identities/*`,
`backend/credentials/*`, `backend/verification/*`, `backend/blockchain/*`, `backend/ipfs/*`,
`backend/requirements.txt`.

**Implementation completed.**
- Django 5 project `config` with DRF, SimpleJWT, CORS for `localhost:5173`, SQLite.
- Custom `User` model keyed on `wallet_address` (no username, no password) with a `role`
  field of HOLDER / ISSUER / VERIFIER / UNASSIGNED.
- Models `Identity`, `Credential`, `AccessGrant`, `AuditLog`, `AuthNonce`.
- Admin registered for every model so roles can be assigned from `/admin/` (decision 5).
- `GET /api/health/` returning service status.

**Tests.** `manage.py test` → **15 passed, 0 failed** (0.022s). They prove: wallet addresses
are normalised to lowercase so one wallet is one account; the database rejects a duplicate
wallet address; users have no usable password; all three SSI roles exist; the five models
create and link correctly; a grant is inactive when revoked *and* when expired (tested
separately, because checking only one condition would leave a hole); the audit log survives
deletion of its actor; and `/api/health/` responds without authentication while not leaking
any secret.

**Result.** `manage.py runserver` starts; `/api/health/` returns
`{"status":"ok",...}`; `/admin/login/` returns HTTP 200; all migrations apply.

**Known issues.** None.

**Next step.** Phase 2.

---

## Phase 2 — React foundation `[x]`

**Objective.** A running Vite + React app with routing, the shared layout, the design tokens,
and placeholder pages for all three roles. No blockchain yet.

**Planned files.** `frontend/src/*`.

**Implementation completed.**
- Vite + React 19, React Router, plain CSS with design tokens (decision 9).
- `styles/tokens.css` — the whole color/spacing/type system in one readable file.
- Shared UI components: Button, Input, Select, Card, StatusBadge, HashDisplay, EmptyState,
  LoadingState, ErrorMessage, Modal, PageHeader.
- Layout with sidebar (desktop) / menu (mobile), role-aware navigation.
- Login page and placeholder dashboards for Holder, Issuer and Verifier.

**Tests.** `npm run build` succeeds (54 modules, 12.09 kB CSS, 247 kB JS). Every route was
opened in a real browser and checked:

- Login, and all four Holder pages, all four Issuer pages, all four Verifier pages render
  with their intended empty states.
- Desktop (1440px): sidebar measured at 208 × 794px — full height beside the content.
- Mobile (375px): sidebar collapses to a slide-in menu; the menu button toggles it and the
  transform reaches `translateX(0)`; the scrim appears; `scrollWidth === innerWidth`, so
  there is **no horizontal page scroll**.
- Top bar measured at exactly 56px on mobile after a fix (see below).
- Browser console: no errors or warnings.

**Result.** Frontend starts and every page loads at all three breakpoints.

**Bug found and fixed during testing.** At 375px the product name wrapped onto a second line
and overflowed the fixed-height top bar, pushing the wallet address out of view. Fixed in
`Layout.css` by making the brand truncate with an ellipsis instead of wrapping, and reducing
its font size on mobile. Re-measured at 56px afterwards.

**Known issues.** Two, both intentional at this gate:
1. Pages show placeholder empty states with hard-coded zeros; they are wired to real API
   data from Phase 7 onward. No fake data is displayed as though it were real.
2. `Login.jsx` contains a **temporary preview panel** that signs in with a chosen role and
   no JWT, so the interface could be reviewed before wallet login exists. It is clearly
   marked and **must be deleted in Phase 3**.

**Next step.** Phase 3 — MetaMask authentication.
