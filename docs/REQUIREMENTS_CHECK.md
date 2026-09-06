# Implementation vs. the thesis

A clause-by-clause check of the built system against `docs/source/phase1.md` (Chapter 3,
Analysis). Written to be honest rather than flattering: where the implementation differs from
the thesis, the difference is stated plainly along with the reason, because a supervisor is
more likely to ask about the gaps than the matches.

**Summary: all 13 functional requirements are met. Three deviations from the thesis text are
described in §3 — two are corrections of things the thesis describes incorrectly, and one is a
deliberate scope decision.**

---

## 1. Functional requirements

| # | Requirement (abridged) | Status | Where it lives |
| --- | --- | --- | --- |
| 1 | **User Registration** — register by connecting a MetaMask wallet | Met | `lib/wallet.js`, `accounts/services.py` |
| 2 | **Wallet Authentication** — sign a unique nonce; succeed only if cryptographically verified against the registered address | Met | `accounts/services.verify_signature` |
| 3 | **Document Upload and Storage** — documents on IPFS; only hash and reference on-chain; no personal data on-chain | Met | `ipfs/services.py`, `identities/services.py` |
| 4 | **Credential Issuance** — authorized issuers issue digitally signed credentials; stored on IPFS, hash anchored on-chain | Met | `credentials/services.py` |
| 5 | **Credential Management** — dashboard showing type, issuer, issuance date and **current status (active or revoked)** | Met *(gap found and fixed — see §2)* | `HolderCredentials.jsx` |
| 6 | **Grant Access Control** — grant a specific verifier time-limited access, recorded on-chain | Met | `credentials/access.py`, `IdentityManagement.sol` |
| 7 | **Revoke Access Control** — revoke at any time; verifier immediately loses access; recorded on-chain | Met | `credentials/access.confirm_revoke` |
| 8 | **Identity Verification** — confirm the verifier holds valid access, retrieve the credential, compare its hash with the on-chain value; verifier receives only a result | Met | `verification/services.verify` |
| 9 | **Data Integrity Verification** — recompute the hash and compare; reject on mismatch and notify | Met | `ipfs/services.verify_document` |
| 10 | **Transaction Recording** — registration, issuance, grant and revocation as immutable on-chain entries with actor, operation and timestamp | Met | contract events + `AuditLog` |
| 11 | **Issuer Authorization** — a registry of authorized issuers; issuance from an unregistered address rejected | Met | `authorizedIssuers` mapping; `onlyAuthorizedIssuer` |
| 12 | **Audit Log** — read-only activity log of all blockchain events associated with the account | Met | `GET /api/verification/activity/` |
| 13 | **Error Notifications** — clear messages in plain language, no technical detail exposed | Met | `ApiError`, `describeContractError`, `WalletError` |

### Requirement 8, read carefully

> *"The verifier shall receive only a verification result (Verified or Not Verified) without
> access to the full identity document."*

This is honoured exactly. `POST /api/verification/verify/` returns a result, a reason, and
metadata (credential type, issuer, hash) — **never the document itself and never its
contents**. Django downloads the document to hash it and then discards it; the bytes never
reach the verifier.

---

## 2. A gap this review found, and closed

**Requirement 5** asks the dashboard to display each credential's *"current status (active or
revoked)"*.

The `Credential.status` column was written once at issuance and **never updated**. An issuer
revokes by sending a transaction straight to the contract — our server is not involved and
receives no notification — so there was no moment at which that row could reliably be updated.
A credential the issuer had revoked still displayed as **Valid** to its holder.

Verification was never fooled, because it reads the chain (Phase 10) and correctly returned
`CREDENTIAL_REVOKED`. But the holder's own page was telling them something untrue, which is
arguably worse: they would have believed a dead credential was good and presented it
somewhere.

**Fixed** by reading the status from the chain when the list is displayed
(`services.get_revocation_status`), consistent with the principle used everywhere else in this
project: *for anything that must be true, ask the chain.* Two tests cover it, including one
asserting that the stored column still says `VALID` while the API correctly reports `REVOKED`.

---

## 3. Where the implementation differs from the thesis

### 3.1 Flow D — the smart contract does not fetch from IPFS or compare hashes

**The thesis (Figure 3.6 and §3.4.3.4)** describes the contract retrieving the document from
IPFS, recomputing its SHA-256, and comparing it with the on-chain hash.

**This is not possible.** A smart contract has no network access: it cannot make an HTTP
request, cannot read from IPFS, and cannot hash a file it has not been given. Every EVM
operation must be deterministic and reproducible by every node on the network, and a network
fetch is neither.

**What was built instead:**

```
Django reads hasAccess() from the contract          <- the access decision is on-chain
Django downloads the document from IPFS
Django computes SHA-256 over the bytes
Django reads the anchored hash FROM the contract    <- the trusted value is on-chain
Django compares the two
```

The security property is unchanged. The blockchain's role is to be the tamper-proof place the
trusted hash is **stored**; the comparison is arithmetic that can happen anywhere, because a
wrong answer is detectable by anyone who repeats it. What must be tamper-proof is the value
being compared against, and that is on-chain.

*This is the single most likely question in a viva, and the answer above is the one to give.*

### 3.2 Selective disclosure is per-verifier and time-bounded, not per-attribute

**The thesis (§3.4.3.4)** says *"no identity attribute can be accessed unless the identity
owner has explicitly granted permission on-chain"*, and §1.4 describes sharing *"only the
necessary parts"* of an identity.

**What was built:** access is granted to a named verifier for a chosen duration, and the
verifier receives only a verification result — never the document or its attributes. So
disclosure is genuinely selective (per verifier) and time-bounded (per grant).

**What was not built:** *attribute-level* disclosure — proving "over 18" without revealing the
date of birth. That requires zero-knowledge proofs, which the implementation guide explicitly
places out of scope. The literature review notes several reviewed systems using ZK-SNARKs for
exactly this, so it is a reasonable line for the future-work section.

### 3.3 Documents on IPFS are unencrypted

**The thesis (§3.4.2, Flow B)** mentions the issuer uploading *"an encrypted copy"* to IPFS.

**What was built:** documents are uploaded unencrypted. This was a deliberate decision taken
at the start of the project to keep the prototype's scope contained.

**The consequence, stated plainly:** a CID is not a secret. Anyone who learns one can fetch
the document from any public gateway. The on-chain privacy claim still holds — no personal
data is on the blockchain — but off-chain confidentiality relies on the CID not being shared.

This is listed as a known limitation in `docs/TESTING.md` and should appear in the final
report.

---

## 4. Non-functional requirements

| Requirement | Assessment |
| --- | --- |
| **Security** — SHA-256 before storage; all transactions signed by the user's wallet; only the owner controls access | Met. The application never holds a private key; `msg.sender` makes acting on another's identity unrepresentable |
| **Privacy** — no PII on-chain; documents off-chain; verifiers receive only a result | Met on-chain. Off-chain confidentiality is limited by §3.3 |
| **Performance** — UI loads promptly; confirmation depends on the network | Met locally. The Pinata gateway is the slow component — a retrieval took two 30s timeouts before succeeding during testing |
| **Scalability** — on-chain and off-chain separated to limit blockchain storage costs | Met architecturally. Only 32-byte hashes and CIDs go on-chain |
| **Usability** — simple interface usable without blockchain experience; status messages for all actions | Met. Every workflow shows named transaction stages; every failure is written in plain language |
| **Reliability** — handle errors gracefully; if IPFS is unavailable, notify the user and prevent incomplete operations | Met, and strengthened: an unreachable chain or gateway returns **503**, never `NOT_VERIFIED`, so an outage is never reported as tampering |
| **Availability** — inform users when external dependencies are unavailable | Met. `/api/blockchain/status/` and `/api/ipfs/status/` report outages as data rather than failing |
| **Maintainability** — modular, documented; contract functions documented; frontend independently modifiable | Met. Seven Django apps by concern; all web3 calls confined to `blockchain/services.py`; all Pinata calls to `ipfs/services.py` |

---

## 5. The five workflows (§3.4.2)

| Flow | Thesis figure | Built | Proven end to end by |
| --- | --- | --- | --- |
| A — User Registration | 3.3 | Yes | `LiveRegistrationTests` + browser |
| B — Credential Issuance | 3.4 | Yes | `LiveIssuanceTests` + browser |
| C — Grant Verifier Access | 3.5 | Yes | `LiveGrantTests` + browser |
| D — Identity Verification | 3.6 | Yes *(see §3.1)* | `LiveVerificationTests` + browser |
| E — Revoke Verifier Access | 3.7 | Yes | `LiveRevocationTests` + browser |

`test_the_complete_five_workflow_sequence` runs all five in a single test:
register → issue → grant → verify **VERIFIED** → revoke → verify **ACCESS_DENIED**.

---

## 6. Roles (§2.2.5, the SSI trust triangle)

All three roles from the thesis are implemented, and the separation between them is enforced
rather than assumed:

- An **issuer cannot grant access** to a holder's identity — issuing a credential confers no
  power over who may see it.
- An **issuer cannot issue to themselves**, which would collapse the trust triangle into
  self-assertion.
- A **verifier cannot revoke or restore** their own access.
- A wallet that authenticates but has no role assigned can do nothing at all — proving you own
  a wallet is not the same as being authorized to use the system.
