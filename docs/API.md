# API Reference

Base URL: `http://127.0.0.1:8000/api`

Every endpoint speaks JSON. Endpoints marked **Auth: required** expect the header:

```
Authorization: Bearer <access token>
```

---

## Health (Phase 1)

### `GET /api/health/`

**Purpose.** Confirm the API is running, and report how it is configured. Useful as the first
thing to check when setting the project up.

**Auth required.** No — it must work before anyone signs in.
**Role required.** None.

**Response `200`**

```json
{
  "status": "ok",
  "service": "Blockchain Identity Management API",
  "contract_configured": true,
  "ipfs_configured": true
}
```

The two flags report only **whether** those values are set, never what they are. Printing the
Pinata token or the contract address in a response that needs no authentication would leak
configuration to anyone who asked.

---

## Authentication (Phase 3)

Login is a two-step challenge–response. There is no password anywhere in this system: you
prove you own a wallet by signing a one-time random number with the private key MetaMask
holds.

```
GET  /api/auth/nonce/    →  Django invents a nonce and returns the message to sign
        ↓                    (MetaMask signs that exact text)
POST /api/auth/login/    →  Django recovers the signer's address and compares it
        ↓
     a JWT is returned; the nonce is marked used and can never work again
```

---

### `GET /api/auth/nonce/`

**Purpose.** Ask for a one-time challenge for a wallet to sign.

**Query parameters**

| Name | Type | Required | Notes |
| --- | --- | --- | --- |
| `wallet_address` | string | yes | `0x` followed by 40 hex characters |

**Auth required.** No — this must work before anyone is signed in.
**Role required.** None.

**Backend processing**

1. `NonceRequestSerializer` checks the address is well-formed and lowercases it.
2. `services.create_nonce()` generates 128 bits of randomness with `secrets.token_hex(16)`
   — a cryptographically secure generator, not `random`, because a predictable nonce could
   be signed in advance.
3. An `AuthNonce` row is saved with `used=False`.
4. The full message to sign is built server-side and returned.

**Response `200`**

```json
{
  "nonce": "f27ad6f32ff1616e2a6ae69db0f9a1a6",
  "message": "Sign in to the Digital Identity System.\n\nWallet: 0x56c8...\nNonce: f27ad6...\n\nSigning this message proves you own this wallet. It is not a transaction and costs no gas."
}
```

The frontend must pass `message` to MetaMask **unchanged**. A signature is only valid for
the exact bytes that were signed, so altering even one character breaks verification.

**Errors**

| Status | Cause |
| --- | --- |
| `400` | The wallet address is missing or malformed |

**Is it safe that anyone can call this?** Yes. A nonce contains no secret. Holding one gets
you nothing, because you still cannot sign it without the wallet's private key.

---

### `POST /api/auth/login/`

**Purpose.** Verify the signature and issue a JWT.

**Request body**

```json
{
  "wallet_address": "0x70997970c51812dc3a010c7d01b50e0d17dc79c8",
  "signature": "0x..."
}
```

**Auth required.** No.
**Role required.** None.

**Backend processing** — `services.verify_signature()` runs four checks in order, and each
one closes a specific hole:

1. **Find an unused nonce for this wallet.** If there is none, the attempt is refused. This
   is the replay protection: a captured signature sent a second time lands here, because its
   nonce was consumed the first time.
2. **Reject it if older than 5 minutes.** Limits how long a leaked challenge is useful.
3. **Recover the signer and compare.** `encode_defunct()` applies the standard
   `"\x19Ethereum Signed Message:\n"` prefix — the same prefix MetaMask applies — and
   `Account.recover_message()` returns the only address that could have produced that
   signature. If it differs from the claimed address, the login is refused.
4. **Mark the nonce used**, only after every check has passed.

The account is created on first sign-in with the role `UNASSIGNED`.

**Response `200`**

```json
{
  "access": "eyJhbGciOiJIUzI1NiIs...",
  "refresh": "eyJhbGciOiJIUzI1NiIs...",
  "user": {
    "id": 2,
    "wallet_address": "0x70997970c51812dc3a010c7d01b50e0d17dc79c8",
    "short_address": "0x7099...79c8",
    "role": "UNASSIGNED",
    "display_name": ""
  }
}
```

**Errors**

| Status | Cause |
| --- | --- |
| `400` | The wallet address or signature is missing or malformed |
| `401` | Verification failed |

**Every `401` returns the identical message**, whatever the real cause — a forged signature,
an expired nonce, a reused nonce, the wrong wallet. Distinguishing them would tell an
attacker which part of their attempt was wrong and help them refine the next one. The
specific reason is written to the server log instead.

---

### `GET /api/auth/me/`

**Purpose.** Return the signed-in user.

**Auth required.** Yes.
**Role required.** None.

**Backend processing.** SimpleJWT reads the `Authorization` header, verifies the token's
signature and expiry, and loads the matching account into `request.user`. If any of that
fails the view never runs — `IsAuthenticated` returns `401` first.

**Response `200`**

```json
{
  "id": 2,
  "wallet_address": "0x70997970c51812dc3a010c7d01b50e0d17dc79c8",
  "short_address": "0x7099...79c8",
  "role": "HOLDER",
  "display_name": "Sara Ahmed",
  "first_name": "Sara",
  "last_name": "Ahmed",
  "organization_name": "",
  "organization_type": "",
  "organization_type_label": "",
  "profile_completed": true
}
```

`profile_completed` is what the frontend checks to decide whether to open the profile dialog.
For an Issuer or a Verifier the organization fields are filled in and the name fields are
blank; for a Holder it is the other way round.

**Errors**

| Status | Cause |
| --- | --- |
| `401` | The token is missing, expired, or has been tampered with |

**Why does the frontend call this on startup when it already saved the user at login?**
Because the saved copy goes stale. Roles are assigned by an administrator, so a user who
signed in as `UNASSIGNED` and was then approved would otherwise stay stuck on the "pending
approval" screen until their token expired. This call also validates the saved token: a
`401` here signs the user out cleanly instead of letting every later request fail.

---

### `PUT /api/auth/profile/`

**Purpose.** Save the user's name (Holder) or institution (Issuer / Verifier), after an
administrator has assigned their role.

**Auth required.** Yes.
**Role required.** Any assigned role. An `UNASSIGNED` wallet is rejected.

**Request — Holder**

```json
{ "first_name": "Sara", "last_name": "Ahmed" }
```

**Request — Issuer or Verifier**

```json
{ "organization_name": "Ministry of Health", "organization_type": "GOVERNMENT" }
```

`organization_type` is one of `GOVERNMENT` or `COMPANY`.

**Backend processing.** `ProfileSerializer` is constructed with the role taken from
`request.user` — never from the request body — and applies the rules for that role. Fields
belonging to the other kind of account are blanked rather than stored, so a Holder cannot use
this endpoint to give itself an institution. On success `profile_completed` is set and
`User.save()` rebuilds `display_name` from the fields, which is why no screen ever has to
assemble a name itself.

**Response `200`** — the full user object, exactly as `GET /api/auth/me/` returns it.

**Errors**

| Status | Cause |
| --- | --- |
| `400` | A required field for this role is missing, or the wallet has no role yet |
| `401` | The token is missing, expired, or has been tampered with |

A `400` carries a per-field breakdown so the dialog can put each message under the right box:

```json
{
  "message": "Please check the details you entered.",
  "errors": { "last_name": ["Enter your last name."] }
}
```

**Why `PUT` and not `POST`?** Because it means "make the profile look like this". Sending the
same body twice leaves the account in exactly the same state, which is what makes it safe to
retry — and it means the same endpoint serves both the first-time dialog and a later
correction, rather than needing two.

---

## Notes on the JWT

`UserSerializer` lists its fields explicitly, so `password`, `is_staff`, `is_superuser` and
the permission tables can never reach the browser by accident.

The token itself is **signed, not encrypted** — anyone can read its contents, which is why
it deliberately carries nothing secret: only a user id and an expiry. Editing it breaks the
signature and Django rejects it.

| Token | Lifetime | Purpose |
| --- | --- | --- |
| `access` | 1 hour | Sent on every request |
| `refresh` | 1 day | Used to obtain a new access token |

---

## Blockchain (Phase 5)

### `GET /api/blockchain/status/`

**Purpose.** Report the state of the blockchain connection. Used by the UI's small
"Blockchain Information" panel and for diagnosing setup problems.

**Auth required.** Yes.
**Role required.** None.

**Response `200`**

```json
{
  "connected": true,
  "rpc_url": "http://127.0.0.1:7545",
  "chain_id": 1337,
  "block_number": 262,
  "contract_address": "0x0a2C0aD00B3befec6b9661648A1c95B10fbCCfB4",
  "contract_deployed": true,
  "error": null
}
```

**Errors**

| Status | Cause |
| --- | --- |
| `401` | No token |

**Why does this return `200` even when the blockchain is unreachable?** Because the request
itself succeeded — we asked a question and got an answer, and the answer happens to be "not
connected". A `500` would make the frontend show a generic failure, when what the user needs
to be told is "Ganache is not running". In that case `connected` is `false` and `error`
carries a readable sentence.

---

## Storage (Phase 6)

### `GET /api/ipfs/status/`

**Purpose.** Report whether document storage is configured and reachable.

**Auth required.** Yes.
**Role required.** None.

**Response `200`**

```json
{
  "configured": true,
  "connected": true,
  "gateway": "https://gateway.pinata.cloud",
  "error": null
}
```

**Errors**

| Status | Cause |
| --- | --- |
| `401` | No token |

Returns `200` even when storage is unreachable, for the same reason as the blockchain status
endpoint: an outage is the information this endpoint exists to deliver. This one makes a real
request to Pinata, so it is slower than a database call — use it on setup and diagnostic
screens, not on every page load.

---

## Identity — Flow A (Phase 7)

Registration is three steps, because MetaMask signs in the browser and Django has no private
key:

```
POST /api/identities/prepare/    file -> { document_hash, ipfs_cid }   nothing saved yet
contract.registerIdentity(...)   MetaMask; the user approves
POST /api/identities/register/   Django verifies on-chain, then saves
```

### `POST /api/identities/prepare/`

**Purpose.** Hash the document and store it on IPFS.
**Auth.** Required. **Role.** HOLDER. **Content type.** `multipart/form-data`.

| Field | Type | Required |
| --- | --- | --- |
| `document` | file | yes |
| `document_type` | string | no |

**Response `200`** — `{ "document_hash": "1e4ac7…73df", "ipfs_cid": "Qmdo…PejN" }`

**Errors:** `400` empty/oversized file, or an identity already exists (checked in the
database *and* on-chain). `403` wrong role. `503` IPFS unavailable.

**Nothing is saved here.** The user has approved nothing yet, so there is no identity to
record — only a hash and a CID they may choose to anchor.

---

### `POST /api/identities/register/`

**Purpose.** Verify the transaction on-chain and save the identity.
**Auth.** Required. **Role.** HOLDER.

```json
{
  "document_hash": "1e4ac7a9…73df",
  "ipfs_cid": "QmdoWYQu…PejN",
  "transaction_hash": "0x2b4613…5049",
  "document_type": "National ID"
}
```

**Every value in that body is a claim made by the browser**, so Django verifies each one
before writing anything:

1. Did the transaction get mined **and succeed**? A reverted transaction is still mined and
   still costs gas — it just changed nothing.
2. Was it sent **by this user's wallet**? Transaction hashes are public, so without this
   someone could submit another person's registration as their own.
3. Does the chain actually hold **this hash and this CID**? The strongest check: it stops
   asking about the transaction and reads the resulting state.

**Response `201`** — the created identity.
**Errors:** `400` transaction not found, not sent by this wallet, hash or CID mismatch, or
already registered. `403` wrong role.

---

### `GET /api/identities/me/`

**Purpose.** The signed-in user's identity, for the Identity page and dashboard.
**Auth.** Required. **Role.** Any.

**Response `200`** — `{ "identity": { … } }` or `{ "identity": null }`.

**Why `null` rather than `404`?** "Not registered yet" is a normal state — it is what every
new user sees. A `404` would trigger the frontend's error handling and show a failure
message, when the correct response is the empty state inviting them to register.

---

## Credentials — Flow B (Phase 8)

Issuance is three steps, and involves **two** MetaMask prompts that do different things:

```
POST /api/credentials/prepare/   build the JSON, hash it, store on IPFS
signMessage(signing_message)     MetaMask: SIGN the credential   (no gas -> authenticity)
contract.issueCredential(...)    MetaMask: SEND a transaction    (gas    -> integrity)
POST /api/credentials/issue/     Django verifies everything, then saves
```

### `GET /api/credentials/holders/`

**Purpose.** Registered holders the issuer can issue to.
**Auth.** Required. **Role.** ISSUER.

**Response `200`** — `{ "holders": [ { wallet_address, short_address, display_name } ] }`

Only holders who have completed Flow A appear: a credential must attach to a registered
identity, and the contract refuses otherwise. Only addresses and display names are returned —
never another user's hashes, CIDs or credentials.

---

### `POST /api/credentials/prepare/`

**Purpose.** Build the credential document, hash it, store it on IPFS.
**Auth.** Required. **Role.** ISSUER.

```json
{ "holder_address": "0x7099…79c8", "credential_type": "Student ID",
  "credential_data": { "student_number": "44012345" } }
```

**Response `200`**

```json
{ "credential_hash": "fe4d5d0e…9099", "ipfs_cid": "QmSchm…6ebE",
  "signing_message": "Issue credential

Holder: 0x7099…
Type: Student ID
Credential hash: fe4d…",
  "credential": { … } }
```

`signing_message` is the exact text MetaMask must sign, and comes from the server so the
frontend cannot accidentally sign something slightly different — a signature is only valid for
the precise bytes signed. It is deliberately rebuildable from stored fields (holder, type,
hash) so verification can reconstruct it months later.

**Errors:** `400` the issuer is not authorized **on the contract**, the holder is not
registered, or the issuer is issuing to themselves. `403` wrong role. `503` IPFS unavailable.

Nothing is saved here.

---

### `POST /api/credentials/issue/`

**Purpose.** Verify the transaction and the signature, then save.
**Auth.** Required. **Role.** ISSUER.

Body: `holder_address`, `credential_type`, `credential_data`, `credential_hash`, `ipfs_cid`,
`signature`, `transaction_hash`.

**Five checks, none of which trusts the browser:**

1. The transaction was mined **and succeeded**.
2. It was sent **from this issuer's wallet**.
3. The contract's own `CredentialIssued` **event** says which credential was created and for
   whom. The event comes from the contract, not the caller — that is why it can be trusted.
4. The **anchored hash and CID** match what we are about to store.
5. The **signature recovers to this issuer**, and that address is authorized on-chain.

**Response `201`** — the created credential. **Errors:** `400` any check failed; `403` role.

---

### `GET /api/credentials/`

**Purpose.** The signed-in user's own credentials.
**Auth.** Required. **Role.** Any.

**Response `200`** — `{ "credentials": [...] }`

The queryset is filtered by `request.user` and the endpoint takes **no holder parameter**, so
asking for someone else's credentials cannot even be expressed.

---

### `GET /api/credentials/issued/`

**Purpose.** What this issuer has issued — their accountability record.
**Auth.** Required. **Role.** ISSUER.

**Response `200`** — `{ "credentials": [...], "holder_count": n, "issued_count": n }`

The two counts feed the issuer dashboard. They come from the same queries as the tables, so
no number on screen is invented.

---

## Access control — Flow C (Phase 9)

```
contract.grantAccess(verifier, durationSeconds)   MetaMask; the holder approves
POST /api/credentials/access/                     Django verifies on-chain, then records it
```

### `GET /api/credentials/verifiers/`

**Purpose.** Verifiers the holder can grant access to.
**Auth.** Required. **Role.** HOLDER.

**Response `200`** — `{ "verifiers": [ { wallet_address, short_address, display_name } ] }`

Only addresses and display names. A holder does not need, and does not get, anything else
about a verifier.

---

### `GET /api/credentials/access/`

**Purpose.** The holder's access grants.
**Auth.** Required. **Role.** HOLDER.

**Response `200`** — `{ "grants": [ { verifier_address, verifier_name, status, is_active,
expires_at, revoked, blockchain_tx_hash, created_at } ] }`

`status` is `Active`, `Expired` or `Revoked`, computed by the model so the UI and the Django
admin can never disagree about what those words mean. The endpoint takes no holder parameter,
so asking whose identity someone else has shared cannot be expressed.

---

### `POST /api/credentials/access/`

**Purpose.** Record a grant after MetaMask has confirmed it.
**Auth.** Required. **Role.** HOLDER.

```json
{ "verifier_address": "0x90f7…b906", "transaction_hash": "0xc666…6911" }
```

**Note what is absent: there is no `duration` field.** Django reads the expiry from the
contract's own `AccessGranted` event instead. Accepting a duration from the browser would let
a modified frontend claim "1 day" while the chain recorded ten years.

**Four checks, none of which trusts the browser:**

1. The transaction was mined **and succeeded**.
2. It was sent **from this holder's wallet** — transactions are public, so otherwise anyone
   could submit someone else's grant as their own.
3. The contract's `AccessGranted` **event** confirms the holder, the verifier, and the expiry.
4. `hasAccess()` confirms the permission is actually **live** on-chain.

Re-granting to the same verifier updates the existing row rather than adding a duplicate,
because the contract overwrites the expiry.

**Response `201`** — the grant. **Errors:** `400` any check failed, the target is not a
verifier, or the holder has no registered identity; `403` wrong role.

---

## Revocation — Flow E (Phase 11)

### `POST /api/credentials/access/revoke/`

**Purpose.** Record a revocation after MetaMask has confirmed it.
**Auth.** Required. **Role.** HOLDER.

```json
{ "verifier_address": "0x90f7...b906", "transaction_hash": "0x8f2a...c31d" }
```

**Four checks, mirroring the grant flow and trusting the browser for none of it:**

1. The transaction was mined **and succeeded**.
2. It was sent **from this holder's wallet**.
3. The contract's `AccessRevoked` **event** names this verifier.
4. **`hasAccess()` now returns false.**

That last check is the one that matters. Recording a revocation that did not really take
effect would show the holder a reassuring "Revoked" while the verifier could still verify
them — the holder would believe they were protected when they were not.

Submitting the earlier *grant* transaction here is refused, because it carries no
`AccessRevoked` event.

**Response `200`** — the updated grant, with `status: "Revoked"`.
**Errors:** `400` no such grant, already revoked, or any check failed; `403` wrong role.

**Only the holder can call this.** The contract keys permissions on `msg.sender`, so the
holder is the only address that can withdraw their own. Granting access again afterwards
simply writes a new expiry over the zeroed one — revocation is not a one-way door.

---

## Verification — Flow D (Phase 10)

Verification is **read-only**: nothing is written to the blockchain, so there is no MetaMask
prompt, no gas and no waiting for a block.

### `GET /api/verification/holders/`

**Purpose.** Holders who have granted this verifier access.
**Auth.** Required. **Role.** VERIFIER.

**Response `200`** — `{ "holders": [ { wallet_address, short_address, display_name } ] }`

Every entry is confirmed with `hasAccess()` on the **contract**, not just read from the
AccessGrant table, so a holder who has revoked or whose grant expired never appears.

---

### `POST /api/verification/verify/`

**Purpose.** Run the verification.
**Auth.** Required. **Role.** VERIFIER.

```json
{ "holder_address": "0x7099...79c8", "credential_id": 3 }
```

`credential_id` is optional; omitted, the holder's most recent credential is checked.

**The seven steps, in this order:**

1. **Access** — `hasAccess()` on the contract. Runs **first**, so a verifier without
   permission learns nothing at all.
2. Find the credential.
3. **Revoked?** — read from the chain, not our `status` column.
4. Fetch the credential from IPFS.
5. Recompute its SHA-256.
6. Compare with the hash anchored on the blockchain.
7. Recover the issuer's signature and confirm that signer is authorized on-chain.

**Response `200`**

```json
{ "result": "VERIFIED", "verified": true,
  "reason": "The identity and credential passed all verification checks.",
  "holder_address": "0x7099...79c8", "credential_type": "Student ID",
  "issuer_name": "University of Example", "credential_hash": "fe4d...9099",
  "issuer_address": "0x3c44...93bc", "blockchain_tx_hash": "0x47b5...5444" }
```

| `result` | Meaning |
| --- | --- |
| `VERIFIED` | Every check passed |
| `NOT_VERIFIED` | The document hash does not match the anchored value — it was modified |
| `ACCESS_DENIED` | No permission, or it was revoked or has expired |
| `CREDENTIAL_INVALID` | Bad signature, wrong signer, or an unauthorized issuer |
| `CREDENTIAL_REVOKED` | The issuer revoked the credential on-chain |

**Why does a failed verification return `200`?** Because the request succeeded — the verifier
asked a question and got an answer. A `4xx` would trigger the frontend's error handling and
show a generic failure, when what must appear is a deliberate NOT VERIFIED result.

**Errors:** `400` malformed address; `403` wrong role; **`503`** the chain or gateway is
unreachable. That last one matters: an outage must never be reported as `NOT_VERIFIED`, which
would falsely accuse a genuine document.

---

### `GET /api/verification/history/`

**Purpose.** This verifier's past verifications.
**Auth.** Required. **Role.** VERIFIER.

**Response `200`** — `{ "verifications": [...], "total": n, "verified_count": n }`

Failures are included deliberately: a rejected verification is evidence too.

---

## Activity log (Phase 12)

### `GET /api/verification/activity/`

**Purpose.** The signed-in user's activity log.
**Auth.** Required. **Role.** Any — every role has a history worth reading.

| Query | Notes |
| --- | --- |
| `limit` | Optional. Shortens the list for a dashboard card; `total` stays the full count |

**Response `200`**

```json
{
  "activity": [
    { "id": 42, "action": "VERIFICATION_ATTEMPTED",
      "description": "Company B verified your identity - VERIFIED",
      "actor_address": "0x90f7...b906", "is_own_action": false,
      "transaction_hash": "", "created_at": "2026-09-06T14:31:00Z" }
  ],
  "total": 15
}
```

**Returns entries where the user is the actor OR the target.** Both are things they have a
right to know about:

- *actor* — things you did: "You granted access to Company B"
- *target* — things done to you: "Company B verified your identity - VERIFIED"

The second half is the point. Chapter 1 of the thesis criticises centralized systems because
users "have no reliable mechanism to audit who has accessed their data" — here, every
verification attempt against a holder appears in the holder's own log, naming who made it.

**`description` is written for whoever is reading it.** One verification row reads "You
verified Ahmed" to the verifier and "Company B verified your identity" to the holder.
`is_own_action` tells the UI which side it is showing.

**`transaction_hash` is empty for verifications**, because verification is read-only and
writes nothing to the chain. The UI shows an em dash rather than a blank.

**Errors:** `401` no token. `405` for any method other than `GET` — an audit log that could
be written through would not be evidence of anything.

---

## Still to come

Every endpoint the FYP requires is now implemented. Phases 13-15 are a security review,
final testing and demonstration preparation — no new endpoints are planned.

---

## Complete endpoint list

| Method | Path | Auth | Role |
| --- | --- | --- | --- |
| `GET` | `/api/health/` | — | — |
| `GET` | `/api/auth/nonce/` | — | — |
| `POST` | `/api/auth/login/` | — | — |
| `GET` | `/api/auth/me/` | ✓ | any |
| `PUT` | `/api/auth/profile/` | ✓ | any assigned |
| `GET` | `/api/blockchain/status/` | ✓ | any |
| `GET` | `/api/ipfs/status/` | ✓ | any |
| `POST` | `/api/identities/prepare/` | ✓ | HOLDER |
| `POST` | `/api/identities/register/` | ✓ | HOLDER |
| `GET` | `/api/identities/me/` | ✓ | any |
| `GET` | `/api/credentials/` | ✓ | any |
| `GET` | `/api/credentials/holders/` | ✓ | ISSUER |
| `POST` | `/api/credentials/prepare/` | ✓ | ISSUER |
| `POST` | `/api/credentials/issue/` | ✓ | ISSUER |
| `GET` | `/api/credentials/issued/` | ✓ | ISSUER |
| `GET` | `/api/credentials/verifiers/` | ✓ | HOLDER |
| `GET` | `/api/credentials/access/` | ✓ | HOLDER |
| `POST` | `/api/credentials/access/` | ✓ | HOLDER |
| `POST` | `/api/credentials/access/revoke/` | ✓ | HOLDER |
| `GET` | `/api/verification/holders/` | ✓ | VERIFIER |
| `POST` | `/api/verification/verify/` | ✓ | VERIFIER |
| `GET` | `/api/verification/history/` | ✓ | VERIFIER |
| `GET` | `/api/verification/activity/` | ✓ | any |

**A pattern worth noticing across the whole API.** Wherever a user's own data is returned —
their identity, their credentials, their grants, their history — the endpoint takes **no**
parameter naming whose data to fetch. The queryset is filtered by `request.user` on the
server. Asking for someone else's records is therefore not merely forbidden; it cannot be
expressed.
