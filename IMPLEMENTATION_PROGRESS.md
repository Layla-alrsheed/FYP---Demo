# Implementation Progress

Status key: `[ ]` not started · `[~]` in progress · `[x]` complete · `[!]` blocked · `[?]` needs decision

| Phase | Title | Status |
| --- | --- | --- |
| 0 | Repository audit and plan | [x] |
| 1 | Backend foundation | [x] |
| 2 | React foundation | [x] |
| 3 | MetaMask authentication | [x] |
| 4 | Smart contract | [x] |
| 5 | Django ↔ blockchain integration | [x] |
| 6 | IPFS integration | [x] |
| 7 | Identity registration (Flow A) | [x] |
| 8 | Credential issuance (Flow B) | [x] |
| 9 | Grant access (Flow C) | [x] |
| 10 | Verification (Flow D) | [x] |
| 11 | Revocation (Flow E) | [x] |
| 12 | Audit log | [x] |
| 13 | Security and validation | [x] |
| 14 | Final testing | [x] |
| 15 | Demonstration preparation | [x] |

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

---

## Phase 3 — MetaMask authentication `[x]`

**Objective.** Let a user sign in by proving they control a wallet, with no password
anywhere, and issue a JWT for subsequent requests.

**Implementation completed.**

*Backend*
- `accounts/services.py` — the security logic. `create_nonce()` generates 128 bits from
  `secrets.token_hex` (cryptographically secure, unlike `random`); `verify_signature()`
  finds an unused nonce, rejects it if older than 5 minutes, recovers the signer with
  `eth_account.Account.recover_message()`, compares it to the claimed address, and only then
  marks the nonce used.
- `accounts/serializers.py` — validates the address shape and normalises the signature.
  `UserSerializer` lists its fields explicitly, so password and permission fields can never
  leak.
- `accounts/views.py` — `GET /api/auth/nonce/`, `POST /api/auth/login/`, `GET /api/auth/me/`.
- Every rejection returns the **same** message; the specific cause goes to the server log
  only, so a failed attempt reveals nothing about which check failed.

*Frontend*
- `lib/wallet.js` — all MetaMask interaction: `connectWallet()`, `signMessage()`,
  `onAccountChanged()`, plus translation of MetaMask's developer-facing errors (code 4001 is
  the user pressing Reject, which is a choice, not a failure).
- `pages/Login.jsx` — the real flow, with four distinct step messages rather than one
  spinner, because "waiting for MetaMask" and "verifying with the server" mean different
  things to the user. The **temporary preview panel from Phase 2 has been deleted.**
- `context/AuthContext.jsx` — stores the JWT pair, re-reads `/auth/me/` on startup so an
  admin's role change is picked up, and signs the user out if they switch accounts in
  MetaMask.
- `lib/routes.js` — one shared `homeFor(role)`, created in response to the bug below.

**Tests.** `manage.py test` → **33 passed, 0 failed** (0.324s), up from 15.

The 18 new tests use `eth_account` to create real wallets and produce real signatures — the
same cryptography MetaMask uses, not mocks. The four scenarios the guide requires:

| Scenario | Test | Proves |
| --- | --- | --- |
| Valid signature succeeds | `test_a_valid_signature_logs_the_user_in` | Ownership can be proven without transmitting anything secret |
| Invalid signature fails | `test_a_forged_signature_is_rejected` | Random bytes cannot pass as a signature |
| Reused nonce fails | `test_the_same_signature_cannot_be_used_twice` | **Replay protection** — a genuine captured signature fails the second time |
| Wrong wallet fails | `test_signing_with_a_different_wallet_is_rejected` | You cannot log in *as* somebody else |

Also covered: a signature over different text is rejected; an expired nonce is rejected;
login without a nonce fails; the failure messages are indistinguishable; a tampered JWT is
rejected; `/me/` requires a token and reflects an admin's role change; and the user response
never contains password or permission fields.

**Live verification.** Beyond the unit tests, the flow was driven end-to-end twice:
1. Against the running server from Python — nonce → sign → login → `/me/` → replay refused
   (401) → wrong wallet refused (401) → `/me/` without a token refused (401).
2. **In a real browser**, with a mock MetaMask provider delegating to a local signer, so the
   actual React code path ran. Result: the step messages appear, login succeeds, an
   `UNASSIGNED` user lands on `/pending`, Disconnect clears the session and returns to
   `/login`, assigning HOLDER in the database moves the user to `/holder` on reload, and a
   HOLDER visiting `/issuer` is redirected to `/holder`. No console errors.

**Bug found and fixed during browser testing.** `App.jsx` and `Login.jsx` each had their own
copy of `homeFor(role)` and they disagreed about `UNASSIGNED`: one returned `/login`, the
other `/`. The result was that a newly authenticated user — which is *every* first-time
user, since all new wallets start unassigned — was bounced back to the login page in a loop
and never saw the "pending approval" screen. Fixed by extracting one shared `homeFor()` into
`lib/routes.js`, giving the pending screen its own `/pending` route so the URL matches what
is on screen, and redirecting away from `/login` when someone is already signed in. The unit
tests did not catch this because it is a routing bug, not an API bug — it only appears when
the real pages are navigated.

**Known issues.**
1. The production bundle is ~500 kB because `ethers` is large. Acceptable for a local
   prototype; code-splitting would be premature optimisation here.
2. `AuthContext.jsx` exports `useAuth` alongside `AuthProvider`, which one lint rule
   dislikes. This is the standard React context pattern and only affects hot-reload in
   development; splitting it would make the file harder for students to follow.
3. Token refresh is stored but not yet used — when the access token expires after an hour
   the user signs in again. Wiring up the refresh endpoint is deferred; it is not required
   by any FYP workflow.

**Next step.** Phase 4 — the `IdentityManagement.sol` smart contract.

---

## Phase 4 — Smart contract `[x]`

**Objective.** Implement, test and deploy `IdentityManagement.sol` with the seven functions
and four events the FYP guide requires.

**Toolchain change (student decision, 2026-09-06).** Hardhat was rejected: **Ganache only**.
The toolchain is therefore Python — the official `solc` binary compiles, and `web3.py`
deploys and tests against a live Ganache chain. This removes an entire JavaScript toolchain
from the project and reuses the exact web3.py code Phase 5 needs. `CLAUDE.md` decision 2 was
updated to record this.

**Implementation completed.**
- `blockchain/contracts/IdentityManagement.sol` — 15 functions (the 7 required plus getters)
  and 7 events (the 4 required plus issuer/credential-revocation events).
- `blockchain/compile.py` — invokes `solc --standard-json`, and writes the ABI to
  `backend/blockchain/abi/` and `frontend/src/contracts/` so those copies cannot drift.
- `blockchain/deploy.py` — compiles, deploys, verifies `owner()` reads back correctly,
  writes `CONTRACT_ADDRESS` into `backend/.env`, and records the deployment.
- `blockchain/tests/test_identity_management.py` — 40 tests.
- `docs/SMART_CONTRACT.md`.

**Tests.** **40 passed, 0 failed** (15.3s), against a live Ganache chain — real transactions,
not simulations. Each test deploys a fresh contract, so none can affect another. The seven
scenarios the guide requires are all covered, including **unauthorized issuer rejected** and
**access expiry** (tested by advancing Ganache's clock with `evm_increaseTime`, with a paired
test proving access is still valid *just before* expiry — otherwise the expiry test could
pass simply because access never worked). `FullWorkflowTest` runs the entire demonstration
sequence in one test: register → authorize → issue → grant → verify → revoke → denied.

**Gate.** Deployed to Ganache at `0x0a2C0aD00B3befec6b9661648A1c95B10fbCCfB4`
(chain 1337, gas 1,255,400). `GET /api/health/` now returns `"contract_configured": true`.

**Two real problems hit and solved.**
1. **`solc-bin.ethereum.org` is unreachable from this environment**, so `py-solc-x` could not
   download the compiler. Fixed by fetching the official binary from GitHub releases instead
   (the repo has moved to `argotorg/solidity`, and the Windows asset is named
   `solc-windows.exe`). This also removed the `py-solc-x` dependency — `compile.py` now calls
   `solc` directly and downloads it on first use.
2. **All 40 tests failed with `VM Exception: invalid opcode`.** solc 0.8.24 targets the
   Shanghai EVM by default, which uses the `PUSH0` instruction; Ganache's older EVM does not
   recognise it, so the bytecode could not even be deployed. Fixed by pinning
   `evmVersion: "london"` in the compiler settings. Documented in `SMART_CONTRACT.md`, since
   it is a trap anyone reusing this project would hit.

**Known issues.**
1. **Ganache's Quickstart creates a new chain on every start, wiping deployed contracts.**
   Re-run `deploy.py` and restart Django when that happens. This must go in the demo runbook.
2. No issuer is authorized on the current deployment yet — `deploy.py --issuer 0x...` does it,
   and Phase 8 will need it.
3. The contract is not upgradeable; fixing a bug means redeploying and losing the old data.
   Deliberately out of scope.

**Next step.** Phase 5 — the Django blockchain service.

---

## Phase 5 — Django ↔ blockchain integration `[x]`

**Objective.** One service module through which Django reads the contract, so no `web3.py`
call is ever scattered through a view.

**Implementation completed.**
- `backend/blockchain/services.py` — the only file in Django that touches web3.py.
  Connection caching (a dead connection is never cached, so Ganache can come back),
  identity/issuer/credential/access reads, transaction-receipt verification, and a status
  summary that reports failures as data instead of raising.
- `backend/blockchain/exceptions.py` — `BlockchainUnavailable`, `ContractNotConfigured`,
  `TransactionNotFound`, `TransactionFailed`. Each carries a `message` safe to show a user
  and a `detail` for the log, so web3.py's developer-facing errors never reach the UI.
- `backend/blockchain/views.py` + `urls.py` — `GET /api/blockchain/status/`.
- `backend/blockchain/management/commands/authorize_issuer.py` — authorizes, removes and
  lists issuers on-chain, using Ganache's unlocked owner account so **no private key is
  stored anywhere**.

**Two design points worth defending.**
1. *The hex/bytes32 conversion lives in one place.* Django stores a SHA-256 as a
   64-character hex string; the contract stores 32 raw bytes. Getting this wrong would make
   a valid document fail verification — the worst kind of bug, because it looks like
   tampering. `to_bytes32`/`from_bytes32` own the conversion and round-trip tests prove it.
2. *`get_contract()` checks that code actually exists at the address.* Ganache's Quickstart
   wipes deployed contracts, leaving `.env` pointing at an empty address. Without this check
   every call would fail incomprehensibly; with it, the message names the cause and the fix.

**Tests.** **63 passed, 0 failed** backend (up from 33), of which 30 are new. Conversion and
misconfiguration tests run anywhere; the live contract tests deploy their own contract on
Ganache and are *skipped, not failed*, when Ganache is not running — with a skip message
saying what to do.

Notable proofs: Django connects and loads the deployed contract (which also proves the ABI
written by `compile.py` matches the deployed bytecode); reads a registered identity and gets
back the same hex string it stores; reads issuer authorization *from the chain* rather than
from the database; verifies a transaction receipt instead of trusting the browser's claim;
and — importantly — **a revocation made on-chain immediately changes what Django sees**,
proving the service reads live state rather than a cached snapshot. A cached result there
would let a revoked verifier keep verifying.

**Gate.** Verified live against a running server:
`GET /api/blockchain/status/` returns 401 anonymously and 200 authenticated with
`connected: true`, `chain_id: 1337`, `contract_deployed: true`.
`manage.py authorize_issuer --list` reads owner and issuer state from the chain;
`manage.py authorize_issuer 0x8baE…75a7` sent a real transaction (block 262) authorizing
**Ganache account 1** as the issuer, and correctly warned that the wallet has no Django
account yet.

**Bug found and fixed.** `get_credential` caught only `ContractLogicError`, but Ganache
reports a revert as a raw JSON-RPC error, which web3.py surfaces as `Web3RPCError`. Reading a
non-existent credential therefore crashed instead of returning `None`. Now both are caught —
and only when the revert reason actually says "does not exist", so a genuine fault such as a
dropped connection is still raised rather than silently disguised as "not found".

**Known issues.**
1. Ganache account 1 (`0x8baE8613674ca4F05dE892363F9C8D4C8d6175a7`) is authorized on-chain
   but has no Django account yet. Once that wallet signs in, its role must be set to ISSUER
   in `/admin/`. Both halves are required by design: the role controls what the UI offers,
   the contract controls what actually succeeds.
2. No caching of contract reads. Correct for security-critical checks like `has_access`, but
   list views in later phases may read the chain more than necessary. Acceptable at
   prototype scale.

**Next step.** Phase 6 — the IPFS service.

---

## Phase 6 — IPFS integration `[x]`

**Objective.** `calculate_sha256()`, `upload_file()`, `get_file()`, and the
`verify_document()` helper that Phase 10 will build on.

**Implementation completed.**
- `backend/ipfs/services.py` — hashing, upload (`pinFileToIPFS`), retrieval via gateway,
  `upload_json()` for credentials, `verify_document()`, and a status check.
- `backend/ipfs/exceptions.py` — `IPFSNotConfigured`, `IPFSUploadFailed`,
  `IPFSRetrievalFailed`, `DocumentTooLarge`, each with a user-safe message and a log detail.
- `backend/ipfs/views.py` + `urls.py` — `GET /api/ipfs/status/`, mirroring the blockchain
  status endpoint so both external dependencies report themselves the same way.

**Four design points worth defending.**
1. *The hash is computed before, and independently of, IPFS.* That is what makes it a check
   **on** the storage rather than a claim **by** it.
2. *We store both a SHA-256 and a CID even though a CID is also content-derived.* A CID is
   produced by IPFS using whichever algorithm and chunking the provider chose; the SHA-256
   is ours, recomputable anywhere. The blockchain anchors the SHA-256, so verification never
   has to trust IPFS's own accounting.
3. *Hashing rewinds the file pointer.* Reading a file moves its cursor to the end; without
   the rewind the subsequent upload would silently store an **empty** file, with no error
   raised, and the problem would only surface at verification looking exactly like tampering.
   A test asserts the file is still readable afterwards, and a second guard rejects
   zero-length uploads.
4. *Credential JSON is serialised canonically* (`sort_keys=True`, fixed separators). The
   issuer signs the hash of these bytes, so the same credential assembled in a different
   dict order must produce identical bytes — otherwise a genuine credential would fail
   verification.

**Tests.** **92 backend tests pass, 0 skipped** (up from 63). The 29 new tests: hashing
determinism; the avalanche effect (changing `44012345` to `44012346` leaves fewer than 20 of
64 hex characters matching, proving the change propagates through the whole digest); our
output matching `hashlib` exactly, so an examiner can reproduce it with any SHA-256 tool;
chunked reading giving the same digest as hashing all at once; the file-pointer rewind;
case- and `0x`-insensitive hash comparison, so a valid document is never falsely accused;
empty hashes never matching each other; canonical JSON ordering; size/empty rejection before
any network call; and the retry behaviour described below.

**Gate — met, with live evidence.** `PINATA_JWT` was supplied and the five live tests now
run. Verified against a running server:

```
/api/health/        -> "ipfs_configured": true
1. SHA-256 computed : e9ccaafda176d3c3...7a855329
2. Uploaded to IPFS : Qmd2qE63p4yZgx8mbCsbEhXfYqj3jWGE7m7WfeWjj1mUbE
3. Retrieved        : 48 bytes; identical: True
4. verify_document  : MATCH
5. Tampered hash    : correctly rejected
```

**Two real problems hit and solved.**

1. **Every HTTPS call from Python failed with `CERTIFICATE_VERIFY_FAILED`,** while `curl`,
   the browser and `npm install` all worked on the same machine. Cause: **AVG Antivirus
   inspects HTTPS traffic**, re-encrypting it with its own certificate. Windows trusts AVG's
   root CA because AVG installed it into the system store, but Python does not read that
   store — it ships its own `certifi` bundle of public CAs. Fixed by adding `truststore` and
   calling `truststore.inject_into_ssl()` at the top of `settings.py`, which makes Python use
   the operating system's certificate store exactly as curl and browsers do. **Certificate
   verification is still fully enforced** — disabling it would have been a genuine security
   hole and would let anyone impersonate Pinata.
2. **An intermittent test failure** where a document uploaded moments earlier returned 404
   from the gateway. Freshly pinned content is not instantly available everywhere. This
   matters beyond the tests: in the demonstration a verifier may check a credential issued
   seconds before, and a transient 404 would look exactly like tampering — the most
   misleading failure this system could produce. `get_file()` now retries 404 and server
   errors three times with growing backoff, but **not** 401, since a bad token will still be
   bad in two seconds. Three mocked tests cover success-after-retry, bounded give-up, and
   no-retry-on-401.

**Known issues.**
1. **Documents are uploaded unencrypted** (decision 8). A CID is not secret: anyone who
   learns one can fetch the document from any public gateway. This must appear as a
   limitation in the final report.
2. IPFS does not guarantee availability — content survives only while a node pins it.
   Pinata provides that guarantee here, so the demo depends on Pinata being up and on an
   internet connection.
3. **The Pinata credentials were pasted into a chat transcript** and should be rotated in
   the Pinata dashboard before the project is submitted or shared.

**Next step.** Phase 7 — identity registration (Flow A).

---

## Phase 7 — Identity registration, Flow A `[x]`

**Objective.** The first complete workflow: a Holder uploads a document, Django hashes it and
stores it on IPFS, MetaMask anchors the hash and CID on-chain, and Django verifies the
transaction before saving the record.

**Why registration is three steps, not one request.** Signing happens in the browser, because
Django has no private key and must not have one. So the flow has to pause while MetaMask
waits for approval, and no single HTTP request can wait for that:

```
POST /api/identities/prepare/    file -> hash + IPFS CID   (nothing saved yet)
contract.registerIdentity(...)   MetaMask; the user approves
POST /api/identities/register/   Django verifies on-chain, then saves
```

**The security idea in step 3.** Everything arriving there comes from the browser, which the
user controls. So Django believes none of it and reads the chain instead: did the transaction
succeed, was it sent by *this* wallet, and does the chain actually hold this hash and CID? The
last check is the strongest — even if all three values were forged, the on-chain record would
not match.

**Files created.** `accounts/permissions.py` (IsHolder/IsIssuer/IsVerifier),
`identities/{serializers,services,views,urls}.py`, `frontend/src/lib/contract.js`,
`frontend/src/components/ui/TransactionStatus.{jsx,css}`, and rewrites of
`HolderIdentity.jsx` and `HolderDashboard.jsx`.

**Tests.** **116 backend tests pass** (up from 92). The 24 new ones are mostly negative, since
step 3 is where the security sits: an invented transaction hash is rejected; **another
wallet's transaction cannot be claimed** (transactions are public, so this is a real attack);
a hash that does not match the chain is rejected; a mismatched CID is rejected; registering
twice is refused; and role enforcement is proven on the server, because React's route guard is
only a convenience.

**Gate — met, verified in a real browser.** The full flow was driven through the actual React
UI (a local wallet proxy stood in for MetaMask, signing with a real key and forwarding to
Ganache, so the app's own code path ran unchanged). Result: document uploaded, transaction
mined, record saved, and the Identity page rendering the real values. Cross-checked afterwards:

```
database hash   == blockchain hash   == SHA-256 recomputed from the IPFS download
1e4ac7a9281d7b577566ebbc892c17299a732c2726f7f03e5e880e7acb2073df
CID  QmdoWYQuoTM97Fwh1UufdsYe1yu6H6CZKYhVfdzuBbPejN   (matches on-chain)
tx   0x2b4613705aa338acd448a869898de0140acedd6baf9e38ccceddf54ddd745049
audit log: IDENTITY_REGISTERED
```

**Bug found in browser testing, fixed.** `HolderIdentity.jsx` chose its error message with
`error?.message || describeContractError(error)`. Almost every JavaScript error has a
`message`, so the translation essentially never ran — and an ethers failure put its raw
internal dump on screen: *"could not coalesce error (error={ code: -32000 …"*. Exactly what
the UI brief forbids. Now `ApiError` and `WalletError` (ours, already user-facing) use their
own message and everything else is translated. **The unit tests could not have caught this** —
it only appears when a real chain error reaches a real screen.

**Known issues.**
1. **The Pinata gateway is slow.** During verification the first two download attempts timed
   out after 30s each before the third succeeded. The retry added in Phase 6 saved it, but a
   verification could take a minute. Worth reducing `DOWNLOAD_TIMEOUT` before the demo, and
   worth warming the gateway by fetching each CID once beforehand.
2. Credential and access tiles are deliberately absent from the dashboard until Phases 8 and
   9 supply real numbers. Showing "0" for something we cannot yet count would present a guess
   as a fact.

**Next step.** Phase 8 — credential issuance (Flow B).

---

## Phase 8 — Credential issuance, Flow B `[x]`

**Objective.** An authorized issuer creates a credential, signs it, and anchors its hash on
the blockchain; the holder then sees it.

**The new idea in this phase: digital signatures.** Phase 7 gave us *integrity* — a hash
proves a document has not changed. That is not enough on its own: anyone could invent a
credential, hash it, and anchor it, and the hash would match perfectly. It would prove only
that the document had not changed since the forger wrote it.

A signature adds *authenticity* — proof of **who** issued it. Together they answer the only
question that matters: "did this specific organization issue this specific document, and is
this it, unaltered?" Students should be able to explain why neither property alone suffices.

**Why the issuer signs in MetaMask rather than Django signing for them.** The signature *is*
the issuer's authority. If Django held an issuer key, anyone who compromised the server could
forge credentials from any issuer. Keeping the key in MetaMask means an issuer's power never
leaves their own device.

**Why there are two MetaMask prompts.** They do different things:

| | What it does | Cost | Proves |
| --- | --- | --- | --- |
| Sign a message | Produces the signature over the credential hash | No gas | Authenticity |
| Send a transaction | Writes the hash on-chain | Gas | Integrity |

**Files created.** `credentials/{services,serializers,views,urls}.py`,
`frontend/src/lib/format.js`, and rewrites of `IssuerIssue.jsx`, `IssuerCredentials.jsx`,
`IssuerHolders.jsx`, `IssuerDashboard.jsx` and `HolderCredentials.jsx`. Added
`blockchain.get_event_from_transaction()`.

**Why read the contract's event rather than the credential count.** The credential's index
exists only in the `CredentialIssued` event. Reading the holder's count and assuming the
newest is ours would be a guess — if two issuers issued at almost the same moment, the newest
might be someone else's. An event is written by the **contract**, which is exactly why it can
be trusted when the browser cannot.

**Tests.** **142 backend tests pass** (up from 116). The 26 new ones centre on signatures:
a genuine signature recovers to the signer; a forged one recovers to the *attacker's* address,
not the issuer's; and the signature is bound to the credential hash, the holder **and** the
type, so a signature collected for one credential cannot be moved to another. Also proven:
an issuer whose Django role is ISSUER but who is **not authorized on the contract** is still
refused; a holder cannot issue; an issuer cannot issue to themselves (which would collapse
the SSI trust triangle into self-assertion); and a real transaction that was *not* an issuance
is rejected because it carries no `CredentialIssued` event.

**Gate — met, verified in a real browser.** Two wallet proxies stood in for MetaMask (one per
role, each holding a real key), so the app's own code path ran unchanged. The issuer signed
and sent, and the holder then saw the credential:

```
transaction states: Preparing document -> Waiting for your wallet -> Confirming -> Confirmed

INTEGRITY    re-downloaded from IPFS, recomputed SHA-256
             fe4d5d0ece8b32e2c312f7ac3c53c5e27b8e1ec88bafaa693d26ed1c37b49099
             == anchored hash on-chain                                    True
AUTHENTICITY signature recovers to 0x3c44...93bc == issuer wallet         True
             that signer is authorized on the contract                    True
holder's Credentials page: Student ID | University of Example | Valid | 06 Sept 2026
```

**Ganache restarted mid-phase and wiped the chain.** This is the known Quickstart behaviour,
and it is worth recording that it happened in practice: the contract was gone and the database
still referenced it. Recovery was to redeploy, re-authorize the issuer, and re-anchor the
holder's identity using the hash and CID already stored, so database and chain agreed again.
**This must be in the demo runbook** — if Ganache restarts between rehearsal and presentation,
the demo is broken until those steps are repeated.

**Known issues.**
1. Ganache's Quickstart wipes deployed contracts and all on-chain state. Any stored credential
   then points at a contract that no longer exists. Recovery requires redeploying and
   re-anchoring; credentials cannot be restored, only reissued.
2. The issuer's display name is stored in Django only, not on-chain. A verifier trusts the
   *address*; the name is a convenience for the UI — worth stating plainly in the report.

**Next step.** Phase 9 — granting a verifier time-limited access (Flow C).

---

## Phase 9 — Grant access, Flow C `[x]`

**Objective.** A holder grants a chosen verifier time-limited permission to verify their
identity, recorded on-chain.

**Why this is the centre of the project.** Everything before it proved what an identity *is*.
This is where the **user** — not an institution, not our server — decides who may see it. The
contract stores permissions as `accessExpiry[msg.sender][verifier]`, so because the holder is
always `msg.sender`, granting access to *someone else's* identity cannot be expressed at all.
Not by an administrator, not by anyone holding our database. It is unrepresentable, not merely
forbidden.

**Why access carries an expiry rather than a true/false flag.** Permission lapses on its own
even if the holder forgets to revoke it — the "selective, time-bounded disclosure" of Chapter 3.
A forgotten grant is therefore safe by construction.

**Files created.** `credentials/access.py`, plus access serializers, views and routes; a
rewritten `HolderAccess.jsx`; and `HolderDashboard.jsx` now showing real credential and
active-grant counts.

**The design decision worth defending: Django never receives the duration.** The holder picks
one in the UI and MetaMask sends it to the contract, but Django reads the resulting expiry from
the contract's own `AccessGranted` event. If we accepted a duration back from the browser, a
modified frontend could report "1 day" while the chain recorded ten years — and the Access page
would display a comforting lie. `ConfirmGrantSerializer` deliberately has no duration field.

**Tests.** **166 backend tests pass** (up from 142). The 24 new ones prove the claim rather
than just exercising the endpoint: a verifier cannot grant (they could otherwise award
themselves access to anyone); an **issuer** cannot grant, so issuing a credential confers no
power over the holder's data; grants do not leak between holders; a grant applies to exactly
one verifier and no other (selective disclosure); another wallet's grant transaction cannot be
claimed; a transaction that is not a grant is rejected because it carries no `AccessGranted`
event; the stored expiry equals the block timestamp plus the duration exactly; and access
**expires on its own** on the real chain, verified by advancing Ganache's clock.

**Gate — met, verified in a real browser.**

```
transaction states: Waiting for your wallet -> Confirming -> Confirmed
  (no "Preparing document" step, correctly - granting moves no document)

Access page:  Company B | ✓ Active | 15 Sept 2026        "1 active of 1"
database expiry   2026-09-15 10:18:20+00:00
on-chain expiry   2026-09-15 10:18:20+00:00   identical
hasAccess(holder, verifier)        True
hasAccess(holder, someone else)    False      <- selective disclosure
audit log: ACCESS_GRANTED
```

**Test bug found and fixed.** `test_the_expiry_comes_from_the_contract` compared the stored
expiry against wall-clock time and failed with 48 hours instead of 24. The cause is that
`evm_increaseTime` shifts a Ganache chain's clock **permanently**, so a test that advanced time
left the chain ahead of real time for every later test — making the result depend on execution
order. Fixed by comparing against the transaction's own block timestamp, which is both
order-independent and the more honest assertion: the contract computed
`block.timestamp + duration`, so that is exactly the arithmetic worth verifying.

**Known issues.**
1. Revoking is Phase 11. The Access page shows a "Revoked" status because the model already
   supports it, but there is no revoke button yet.
2. The verifier's display name lives in Django only, not on-chain — the address is what the
   contract knows, and the name is a UI convenience.

**Next step.** Phase 10 — verification (Flow D).

---

## Phase 10 — Verification, Flow D `[x]`

**Objective.** A verifier checks a holder's identity, and the system returns one of five
clearly distinguished outcomes.

**This is where every part of the project converges:** access control (Phase 9), IPFS
(Phase 6), SHA-256 (Phase 6), the anchored hash (Phases 4-5) and the issuer's signature
(Phase 8).

**The order of the checks is itself a security decision.** Access is checked FIRST, before
anything is fetched from IPFS and before any credential is looked at. A verifier without
permission must learn *nothing* — not the document, not the CID, not even whether the
credential is valid. Checking access last would return the same answer but leak information
along the way. A test asserts IPFS is never touched when access is denied.

**Where the trust actually sits.** We do not ask IPFS whether the document is genuine — it
just hands over bytes. We do not ask our own database — a row can be edited. We take the
bytes, judge them ourselves, and compare against a value stored somewhere nobody can quietly
change. That sentence is the whole project.

**The distinction that matters most: failing the check versus being unable to run it.** If
the chain or the gateway is unreachable, the service raises `VerificationUnavailable` and the
API returns **503** — never `NOT_VERIFIED`. Reporting an outage as tampering would be a false
accusation against a document that may be perfectly genuine.

**Files created.** `verification/{services,serializers,views,urls}.py`, the
`VerificationRecord` model and migration, `VerificationResult.{jsx,css}`, and rewritten
`VerifierVerify.jsx`, `VerifierHistory.jsx`, `VerifierDashboard.jsx`.

**Why a new model.** `AuditLog` is a free-text activity feed; the history needs to be
queryable by *result*. Storing the outcome inside a sentence and matching on strings would
break the moment anyone reworded the message. Both are written on every verification.

**Tests.** **188 backend tests pass** (up from 166). All five required scenarios are covered,
plus `CREDENTIAL_REVOKED`, revocation read from the chain rather than our `status` column, a
de-authorized issuer being rejected at verification time, and the unavailability distinction
in both directions (chain and storage).

**Gate — met, verified in a real browser and against the live system.**

```
Verifier dashboard:  Holders you can verify: 1

IDENTITY VERIFIED   "The identity and credential passed all verification checks."
   Holder      0x7099...79c8      Credential  Student ID
   Issuer      University of Example
   Credential hash  fe4d5d0e...9099    Transaction  0x47b5f1...5444

Negative outcomes, proven against the running system:
   modified document      -> NOT_VERIFIED        hash does not match the blockchain
   verifier with no grant -> ACCESS_DENIED       the holder must grant access first
   wrong signature        -> CREDENTIAL_INVALID  not signed by the recorded issuer
   restored afterwards    -> VERIFIED
```

**Two serious problems found — the test suite was damaging the environment.**

Django rolls the database back after every test. **Nothing rolls the blockchain back**, so
anything a live test did to the chain was permanent and leaked into the running application.

1. **Funds drained.** Each live test class funded fresh wallets with 5 ETH from
   `accounts[0]`. That account fell from 100 ETH to under 2, and the whole suite began
   failing with an insufficient-funds error. Fixed with `blockchain/testing.fund_account()`,
   which tops up only when a wallet is short, sends a small amount, and draws from whichever
   account currently has the most.
2. **The chain clock drifted forward, permanently.** `evm_increaseTime`, used to test expiry,
   is cumulative. Enough runs pushed Ganache's clock **nine days** into the future — and the
   real 7-day access grant made for the demo silently expired. This one is nastier because
   nothing looks broken: the application correctly reported that access had expired. The data
   was never wrong; the clock was.

   Fixed with `ChainSnapshotMixin`, which snapshots before each live test and calls
   `evm_revert` afterwards, restoring balances, contract state and the clock together.
   Measured after the fix: a full run advanced the chain by about 12 real minutes instead of
   days.

**An instructive side effect worth showing in the report.** While the chain was nine days
ahead, the holder's Access page showed the grant as **Active** (the database mirror) while
verification correctly returned **ACCESS_DENIED** (the chain). That divergence is exactly why
the database is never the authority for a security decision.

**Known issues.**
1. The existing clock drift is permanent until Ganache restarts — Ganache has no
   `evm_decreaseTime`. Restarting Ganache resets it, but also wipes the contract, so the
   deploy-and-re-anchor recovery is needed afterwards.
2. Verification checks the holder's most recent credential when none is specified. The API
   accepts `credential_id`, but the UI does not yet offer a chooser; a holder with several
   credentials would need one.

**Next step.** Phase 11 — revocation (Flow E).

---

## Phase 11 — Revocation, Flow E `[x]`

**Objective.** A holder withdraws a verifier's access, and verification stops working
immediately. This closes the demonstration loop.

**Why this flow matters more than its size suggests.** Granting access is a promise any
system can make cheaply. Being able to **take it back**, unilaterally and immediately, is what
makes the promise mean anything. The holder needs nobody's cooperation — not the verifier's,
not an administrator's, not ours. The contract keys permissions on `msg.sender`, so the
holder is the only address that can withdraw their own.

**The check that matters most.** `confirm_revoke` finishes by asserting `hasAccess()` now
returns **false**. Recording a revocation that did not really take effect would show the
holder a reassuring "Revoked" while the verifier could still verify them — the worst failure
this flow could have, because the holder would believe they were protected when they were not.

**Files changed.** `credentials/access.py` (`check_can_revoke`, `confirm_revoke`), a new
`POST /api/credentials/access/revoke/`, `credentials/test_revocation.py`, and the revoke
button, confirmation dialog and handler in `HolderAccess.jsx`.

**Tests.** **204 backend tests pass** (up from 188). The 16 new ones prove the guarantee
rather than just the endpoint: a verifier cannot revoke; another wallet's revocation cannot be
claimed; **a transaction that is not a revocation is rejected** (submitting the earlier *grant*
transaction is refused, because there is no `AccessRevoked` event — marking a live permission
as withdrawn is the dangerous direction to be wrong in); a verifier cannot restore their own
access; and access can be granted again afterwards, so revocation is not a one-way door.

`test_the_complete_five_workflow_sequence` runs all five FYP workflows in a single test —
register, issue, grant, verify VERIFIED, revoke, verify ACCESS_DENIED — and asserts both
outcomes appear in the verification history, the refusal as well as the success.

**Gate — met, verified in a real browser.** The full demonstration loop, driven through the
actual UI with three wallet proxies standing in for MetaMask:

```
1. Verifier verifies          ->  IDENTITY VERIFIED  (green, all checks passed)
2. Holder clicks Revoke       ->  "Company B will no longer be able to verify your identity."
                                  states: wallet -> submitted -> confirming -> confirmed
3. Holder's Access page       ->  Company B | Revoked | -- | (no button)   "0 active of 1"
4. Verifier's dashboard       ->  Holders you can verify: 0
5. Verifier verifies again    ->  ACCESS_DENIED
                                  "You do not currently have permission to verify this
                                   identity. The holder must grant you access first."
```

Nothing about the credential changed — the same document, the same hash, the same signature,
still anchored on the same chain. Only the holder's decision changed, and that alone stopped
the verification. That is the argument of the whole project in one sequence.

**Bug found and fixed during the browser test.** `TransactionStatus` showed a fixed list of
five steps, so granting and revoking displayed **"✓ Preparing document"** as *completed* —
even though neither flow prepares a document. A progress indicator that claims a step
happened when it did not is worse than no indicator at all. The step list is now per-flow:
registration and issuance show all five, access changes show four. Re-checked in the browser:
4 steps, starting at "Waiting for your wallet".

**Known issues.**
1. Re-granting after a revocation clears the `revoked` flag on the same row, so the Access
   page shows one row per verifier rather than a full history of every grant and revocation.
   The individual transactions remain on-chain and in the audit log; only the table is
   collapsed. Acceptable for a prototype, worth naming in the report.
2. Revocation is per-verifier. There is no "revoke everything" button; a holder with many
   verifiers would revoke each in turn, each costing a separate transaction.

**Next step.** Phase 12 — the audit log.

---

## Phase 12 — Audit log `[x]`

**Objective.** Surface the activity feed that every earlier flow has been writing, on all
three dashboards and a full page per role.

**The requirement this satisfies.** Chapter 1 of the thesis criticises centralized identity
systems because individuals "have no reliable mechanism to audit who has accessed their
data". This phase is the answer — and the important half is not the actions the user took,
it is **the ones taken about them**. A holder sees every verification attempt made against
their identity: who looked, when, and what the answer was.

**The design decision worth defending: an audit entry has two sides.** The feed returns rows
where the user is the actor **or** the target, and each row is described from the reader's
point of view. The same verification event reads:

| Holder sees | Verifier sees |
| --- | --- |
| "Company B verified your identity — VERIFIED" | "You verified 0x7099...79c8 — VERIFIED" |
| "You granted access to Company B" | "0x7099...79c8 granted you access" |
| "You revoked access from Company B" | "0x7099...79c8 revoked your access" |

Showing the actor's wording to the target would read as nonsense — a holder told
"Verification result: VERIFIED" with no hint that somebody had looked at *them*. The
description is computed server-side from `context["user"]`, so the logic lives in one place
instead of a growing if/else in React.

**Files created.** `ActivitySerializer`, `services.get_activity()`,
`GET /api/verification/activity/`, `verification/test_activity.py`, a rewritten
`Activity.jsx`, and a shared `RecentActivity` component used by all three dashboards.

**Nothing new is recorded.** Every action has been writing `AuditLog` rows since Phase 7;
this phase only reads them back. That is why it is short.

**Tests.** **219 backend tests pass** (up from 204). The 15 new ones prove: activity does not
leak between accounts; every role can read their own; **a holder sees verification attempts
made against them**; all five workflows appear; the same event is worded differently for each
side; own actions are distinguished from things done to you; a read-only verification
correctly shows no transaction hash; `limit` shortens the list but not the `total`, so a
dashboard can honestly say "5 of 23"; the log survives deletion of the other party; and the
endpoint rejects writes — a log that could be edited would not be evidence.

**Gate — met, verified in a real browser.** The holder's Activity page shows 15 entries
covering all five action types:

```
06 Sept 14:42  Access granted   You granted access to Company B                    0x77e5...603b
06 Sept 14:36  Verification     Company B verified your identity - ACCESS_DENIED   --
06 Sept 14:33  Access revoked   You revoked access from Company B                  0x2faa...9ae6
06 Sept 14:31  Verification     Company B verified your identity - VERIFIED        --
06 Sept 14:00  Verification     Unauthorized Co verified your identity - ACCESS_DENIED
```

That last line is the clearest demonstration of the point: the holder is told about an
attempt by a party they never authorized, and that it was refused.

**Known issues.**
1. The feed is not paginated. A user with thousands of entries would receive them all; the
   `limit` parameter exists for the dashboards but the full page has no paging. Fine at
   prototype scale, worth naming in the report.
2. Verification attempts have no transaction hash, because verification is read-only and
   writes nothing to the chain. The table shows an em dash, which is correct but worth
   explaining if an examiner asks why some rows have no proof link.

**Next step.** Phase 13 — security and validation.

---

## Phase 13 — Security and validation `[x]`

**Objective.** Audit the ten scenarios the FYP guide requires, close any genuine gaps, and
check the built system against the thesis.

**Tests.** **271 total** — 231 Django, 40 contract. Up from 259.

### The security checklist

Nine of the ten scenarios were already covered by the phase that introduced the behaviour.
The full mapping is in `docs/TESTING.md`. **Item 9, duplicate submissions, was a genuine gap
and a real vulnerability.**

**What was wrong.** Registration refused a second submission (it checks whether an `Identity`
row exists) and revocation refused one (it checks whether the grant is already revoked).
Granting was harmless because it uses `update_or_create`.

Credential issuance had no such guard. Every check in `confirm_issuance` asks the **chain** —
did the transaction succeed, was it sent by this issuer, does the anchored hash match — and
every one of them **passes** on a second submission, because the chain genuinely does contain
that credential. Submitting the same transaction hash twice created two database rows for one
on-chain credential: the holder's list showed a duplicate and the issuer's count was wrong.

A test was written first that reproduced it (second POST returned `201`), then the fix:

1. `confirm_issuance` refuses a transaction hash it has already stored.
2. A database `UniqueConstraint` on `blockchain_tx_hash` (excluding blanks) makes it absolute,
   because two simultaneous requests could both pass the application check before either had
   written.

**The lesson worth stating in the report:** checking the chain is not the same as checking
what we have already recorded.

### Items 10 — invalid input

A new sweep posts fourteen hostile values (wrong types, empty, 5000 characters, SQL-injection
and XSS strings, path traversal) at every write endpoint and asserts **none returns a 5xx**. A
500 means the server crashed on input someone else chose, and a stack trace leaks file paths,
library versions and query structure. A second test asserts no response body contains a
traceback, a file path or SQL.

Two further sweeps were added because a missing permission class fails silently: every
role-restricted endpoint is checked against both wrong roles, and every protected endpoint is
checked anonymously.

### Checking the implementation against the thesis

`docs/REQUIREMENTS_CHECK.md` walks Chapter 3 clause by clause. **All 13 functional
requirements are met**, and three deviations are documented honestly:

1. **Flow D — the contract does not fetch from IPFS or compare hashes.** The thesis draws it
   that way; it is not possible, because a contract has no network access and every EVM
   operation must be reproducible by every node. Django does the fetching and comparing; the
   chain stores the trusted value. The security property is unchanged — and this is the single
   most likely viva question.
2. **Selective disclosure is per-verifier and time-bounded, not per-attribute.** Proving "over
   18" without revealing a date of birth needs zero-knowledge proofs, explicitly out of scope.
3. **Documents on IPFS are unencrypted**, a deliberate scope decision. A CID is not a secret.

**A second real gap was found by that check.** Requirement 5 asks the dashboard to show each
credential's *current* status. `Credential.status` was written once at issuance and never
updated — the issuer revokes by sending a transaction straight to the contract, so our server
is never told. A revoked credential still displayed as **Valid** to its holder. Verification
was never fooled (it reads the chain), but the holder's own page was telling them something
untrue, which is arguably worse: they would present a dead credential believing it was good.

Fixed by reading the status from the chain when the list is rendered. A test asserts the
stored column still says `VALID` while the API correctly reports `REVOKED` — the truth comes
from the chain, not the database.

**Files created.** `accounts/test_security.py`, `docs/TESTING.md`,
`docs/REQUIREMENTS_CHECK.md`, `credentials/services.get_revocation_status`, and a migration
adding the uniqueness constraint.

**Known issues** (all listed in `docs/TESTING.md`): no rate limiting; no token refresh;
unencrypted IPFS documents; unpaginated activity feed; verification uses the newest credential
because the UI has no chooser.

**Next step.** Phase 14 — final testing.

---

## Phase 14 — Final testing `[x]`

**Objective.** Run the five workflows end to end against the system as it will actually be
demonstrated, on a clean chain, and leave behind something repeatable.

**What was built.** `scripts/acceptance_test.py` — the demonstration rehearsed in script form.

It differs from `manage.py test` in a way that matters: the unit tests run against a throwaway
database and a contract they deploy themselves. This runs against the **real** Django server
over HTTP, the **real** deployed contract, **real** Pinata and the **real** database. Three
wallets hold real private keys and sign the login nonce, sign credentials and send
transactions exactly as MetaMask does, so every code path the demo uses is exercised.

```bash
backend/venv/Scripts/python.exe scripts/acceptance_test.py --reset
```

`--reset` clears identities, credentials, grants and logs first. It does **not** delete user
accounts and never touches the admin account.

**The run also rehearsed the Ganache-restart recovery**, deliberately. Ganache was stopped and
restarted to get a chain at block 0 — which wiped the deployed contract, exactly as it will if
it restarts before the defence. The recovery is three steps and took under a minute:

```
1.  blockchain/deploy.py                     redeploy; writes CONTRACT_ADDRESS to .env
2.  manage.py authorize_issuer <address>     re-authorize the issuer on the new contract
3.  restart Django                           so it reads the new address
```

**Result: 38 of 38 checks passed on a completely fresh chain.**

| Test | Guide's expectation | Result |
| --- | --- | --- |
| 1. Registration | Identity exists on the blockchain and in the database | PASS — anchored hash and CID both match the uploaded document |
| 2. Issuance | Credential exists and its hash is anchored | PASS — contract records the correct issuer; not revoked |
| 3. Grant access | Verifier gains blockchain access | PASS — no access before, access after; expiry came from the contract |
| 4. Verification | Valid identity returns VERIFIED | PASS — and the verifier receives a result, not the document |
| 5. Revocation | Previously authorized verifier receives ACCESS_DENIED | PASS — and the credential still exists on-chain |

The run also asserts that all five workflows appear in the holder's audit log, and that the
holder can see **who** verified them.

**Browser confirmation.** The Holder dashboard afterwards showed the whole demonstration as a
single narrative, which is worth a screenshot in the report:

```
Identity status        Registered
Credentials            2
Active access grants   0     "Nobody can verify your identity."

Recent activity
  Company B verified your identity - ACCESS_DENIED
  You revoked access from Company B
  Company B verified your identity - VERIFIED
  You granted access to Company B
  University of Example issued you Student ID
```

**Two defects in the script itself, found and fixed.** A remedy hint was printed next to
passing checks, which reads as though something failed — `check()` now takes a separate `hint`
shown only on failure. An unused import was removed. Neither affected the system under test,
but a test harness that reports confusingly is a liability of its own.

**Unit tests.** 231 Django + 40 contract, all passing, unchanged by this phase.

**Known issues.**
1. Running the script twice without `--reset` issues a second credential, so the holder ends
   with two. Harmless, and the script says so, but use `--reset` before the real demonstration.
2. The script needs Ganache, Django and a deployed contract already running. It reports
   clearly which is missing and how to fix it, rather than starting them itself — starting
   services from a test script would hide exactly the setup problems it exists to catch.

**Next step.** Phase 15 — demonstration preparation.

---

## Phase 15 — Demonstration preparation `[x]`

**Objective.** Everything needed to present the project on the day: the accounts, the runbook,
the sequence, and what to do when something goes wrong.

**Files created.**
- `docs/DEMO_RUNBOOK.md` — setup, MetaMask, the eight-step sequence with suggested wording,
  expected questions, what not to claim, and troubleshooting.
- `scripts/prepare_demo.py` — one command that leaves the system READY to demonstrate.
- `manage.py simulate_tampering` — the tamper demonstration, and its undo.
- `docs/demo/national-id.txt` — the document to upload.

### The hard part: demonstrating NOT_VERIFIED

The guide's sequence says "modify the document and show NOT_VERIFIED". **You cannot edit a
document on IPFS** — the CID is derived from the bytes, so changing one character produces a
different CID and the original stays put. That is not a limitation to apologise for; it is the
property that makes the scheme work.

So `simulate_tampering` performs the realistic attack instead: it **substitutes** the document,
the way an attacker who could reach the database but not the blockchain would. It downloads the
credential, forges it (student number `44012345` → `99999999`), uploads the forgery, and points
the database row at it. The anchored hash is untouched — it could not be touched — so
verification recomputes, compares, and refuses.

The undo is worth showing too: `--restore` recovers the original CID **by reading it back off
the chain**. There is no backup, because there does not need to be one. The blockchain is not
only how the substitution is detected, it is how it is reversed.

Proved live end to end: `VERIFIED → tamper → NOT_VERIFIED → restore → VERIFIED`.

### Why prepare_demo.py is separate from acceptance_test.py

They leave the system in opposite states, deliberately:

- `acceptance_test.py` **runs** the five workflows to prove they work, finishing with access
  revoked and everything done.
- `prepare_demo.py` leaves the system **ready for a human** to run those workflows live:
  accounts with roles, funded, issuer authorized, and **nothing registered yet**.

Run the acceptance test to gain confidence, then `prepare_demo.py` for the clean slate.

`--check` reports without changing anything, and it catches the trap that would break a live
demonstration: *"The demo holder is ALREADY registered on this chain"* — because a blockchain
cannot be rewound, only a Ganache restart clears that.

### The whole runbook was rehearsed from a cold start

Ganache was stopped and restarted, and every step run in order:

```
restart Ganache -> deploy.py -> restart Django -> prepare_demo.py -> READY
acceptance_test.py --reset -> 38 of 38 checks passed
```

**A finding worth having: Ganache takes about 25 seconds to start serving RPC**, and it briefly
answers one request before settling — which fooled a quick check during the rehearsal and made
`deploy.py` report that it could not reach the chain. Measured at 24 seconds and written into
the runbook, so it does not cause a panic on the day.

Two more troubleshooting entries came from problems hit during the build: a stale second
`runserver` holding port 8000 and answering with old code, and MetaMask's "nonce too high"
after a Ganache restart.

### Also in the runbook

- **Five questions to expect**, with answers — including why the contract does not do the hash
  comparison, which is the most likely one.
- **What not to claim.** Local chain only, unencrypted IPFS, disclosure is per-verifier rather
  than per-attribute, no key recovery, no rate limiting. Being precise about the limits is more
  convincing than overselling, and a supervisor will probe them anyway.

**Known issues.**
1. The demonstration needs an internet connection for Pinata, and the gateway is occasionally
   slow. Verifying once during setup warms it.
2. The three demo keys are publicly known test keys. Fine for a local chain, and the runbook
   says so explicitly, but they must never be reused.

---

## Enhancement after Phase 15 — wallet choice and account profiles

Requested by the student once the fifteen phases were finished. Two changes, neither of which
alters any of the five workflows.

### 1. Two wallets on the login page

The single **Connect Wallet** button became **Continue with MetaMask** and **Continue with
Trust Wallet**, each with its own logo.

The problem this solves is real rather than cosmetic. There is only one `window.ethereum`, and
every installed wallet tries to claim it — whichever loads last wins, and the page cannot even
see the others. A second button that called `window.ethereum` would therefore have opened
MetaMask while claiming to open Trust Wallet.

`lib/wallet.js` now uses **EIP-6963 wallet discovery**: the page dispatches
`eip6963:requestProvider`, every installed wallet answers with `eip6963:announceProvider`
carrying **its own** provider object, and the button the user presses hands that specific
provider to `connectWallet()`. The choice is remembered in `localStorage` and read back by
`lib/contract.js`, which matters more than it first appears: the transaction must be signed by
the same address that signed the login, because the contract checks `msg.sender` against the
holder or issuer it has on record.

`window.ethereum` is kept as a fallback for an older extension that announces nothing, so a
wallet is never unreachable. A wallet that is not installed shows an install link rather than a
dead disabled button.

**Not demonstrated:** every end-to-end run used MetaMask. The Trust Wallet path is the same
code with a different provider object; both buttons were verified with simulated
announcements. This is listed in `docs/TESTING.md` under Known limitations.

### 2. A name, asked once, after the role is assigned

Assigning a role answers *what may this wallet do*. It does not answer *who is it* — and until
somebody says, every screen can only show `0x71a3…9a92`, which tells a Verifier nothing about
the institution it is being asked to trust.

So `User` gained `first_name` / `last_name` (Holder), `organization_name` /
`organization_type` (Issuer and Verifier, Government or Company), and `profile_completed`. The
first time a user arrives with a role, `ProfileDialog` asks the questions that fit that role
and does not let them past until it has an answer.

Three decisions worth defending:

- **Separate fields, not one "name" box.** A Holder is a person; an Issuer is an institution.
  One text field would lose that distinction, and no screen could then show "Government" beside
  an issuer's name.
- **`display_name` is derived, never typed.** `User.save()` rebuilds it from the fields on
  every write, so the database, the admin and every screen agree by construction.
- **The role is read from `request.user`, never from the request body.** Otherwise a user
  would be choosing which validation rules to be judged by. `test_a_holder_cannot_claim_to_be_
  an_institution` proves the organization fields are discarded for a Holder.

The gate itself is **enforced in the browser**, by decision: Django validates what a profile
may contain, but does not block the other endpoints while one is incomplete. Nothing is exposed
by dismissing the dialog — a missing name only means screens fall back to the wallet address.
This is stated plainly in `docs/TESTING.md` rather than implied to be a security control.

Names now appear wherever an address used to stand alone: the issuer's credential list, the
verifier's history and result screen, the holder's "grant access to" picker (with the
institution type, which is the fact the holder is actually weighing up), and the top bar. In
every case the name is shown **above** the truncated address, never instead of it — the address
is what the blockchain acts on, and hiding it would leave the user unable to confirm which
account is about to sign.

A `/profile` page reuses the same dialog so a typo can be corrected later.

**Tests.** **243 backend tests pass** (up from 231). The 12 new ones: 9 on the profile
endpoint, 3 opening the admin's user pages — the admin is how roles are assigned, so a broken
form there would block a demonstration before it starts. `npm run build` and `oxlint` are clean.
Both login states and both dialog variants were checked in a browser at 1440px and 375px.

**Known issue.** A name is self-declared and verified by nobody. What the system proves
cryptographically is the credential and the issuer's signature; `addIssuer()` on the contract
is still the real authorization. The runbook says this out loud, because a supervisor will ask.

---

## All phases complete

| | |
| --- | --- |
| Tests | 243 Django + 40 contract, plus a 38-check acceptance run |
| Endpoints | 22, all documented and cross-checked against the URL resolver |
| Workflows | all five, proven end to end in a browser and by script |
| Documentation | architecture, API, contract, testing, requirements check, demo runbook |
