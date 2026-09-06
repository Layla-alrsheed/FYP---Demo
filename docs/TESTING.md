# Testing

**283 automated tests** — 243 Django tests and 40 smart-contract tests — plus an
end-to-end acceptance run of 38 checks against the live system.

```bash
cd backend && venv/Scripts/python.exe manage.py test
```

```bash
backend/venv/Scripts/python.exe blockchain/tests/test_identity_management.py
```

```bash
cd frontend && npm run build
```

Tests that need Ganache are **skipped, not failed**, when it is not running — a missing local
chain is not a defect in the code. The skip message says what to start.

---

## What the tests are for

A test in this project is written to prove a *claim*, not to exercise a line. Each one names
the property it establishes, so the suite doubles as an argument that the system does what
the thesis says it does.

The distinction matters most in the negative tests. `test_a_modified_document_is_not_verified`
is not checking that an `if` statement works — it is demonstrating that tampering is
detectable, which is the entire premise of Chapter 3.

---

## The security checklist

The FYP guide lists ten scenarios that must be tested. All ten are covered:

| # | Scenario | Proven by | Where |
| --- | --- | --- | --- |
| 1 | Unauthorized issuer | `test_an_unauthorized_issuer_cannot_issue_a_credential` | contract |
| | | `test_an_issuer_not_authorized_on_chain_is_refused` | `credentials/tests.py` |
| 2 | Unauthorized verifier | `test_a_verifier_without_access_is_denied` | `verification/tests.py` |
| 3 | Invalid wallet signature | `test_a_forged_signature_is_rejected` | `accounts/test_auth.py` |
| 4 | Replayed nonce | `test_the_same_signature_cannot_be_used_twice` | `accounts/test_auth.py` |
| 5 | Expired access | `test_expired_access_is_denied` | `verification/tests.py` |
| 6 | Revoked access | `test_verification_fails_after_revocation` | `credentials/test_revocation.py` |
| 7 | Modified document | `test_a_modified_document_is_not_verified` | `verification/tests.py` |
| 8 | Invalid credential signature | `test_a_credential_signed_by_the_wrong_key_is_invalid` | `verification/tests.py` |
| 9 | Duplicate submissions | `test_the_same_issuance_transaction_cannot_be_recorded_twice` | `accounts/test_security.py` |
| 10 | Invalid input | `test_no_endpoint_returns_a_server_error_for_bad_input` | `accounts/test_security.py` |

### What the review actually found

Nine of the ten were already covered by the phase that introduced the behaviour. **Item 9 was
a genuine gap, and it was a real vulnerability.**

Registration refused a second submission (it checks whether an `Identity` row exists) and
revocation refused one (it checks whether the grant is already revoked). Granting was harmless
because it uses `update_or_create`.

**Credential issuance had no such guard.** Every check in `confirm_issuance` asks the *chain* —
did the transaction succeed, was it sent by this issuer, does the anchored hash match — and
every one of them **passes** on a second submission, because the chain genuinely does contain
that credential. Submitting the same transaction hash twice created two database rows for one
on-chain credential: the holder's list showed a duplicate and the issuer's count was wrong.

The lesson is worth stating in the report: *checking the chain is not the same as checking
what we have already recorded.* The fix is in two places:

1. `confirm_issuance` refuses a transaction hash it has already stored, giving a clear message.
2. A database `UniqueConstraint` on `blockchain_tx_hash` (excluding blanks) makes the rule
   absolute, because two simultaneous requests could both pass the application check before
   either had written.

---

## Coverage by area

### Smart contract — 40 tests
Run against a live Ganache chain with real transactions, not simulations. Each test deploys a
fresh contract, so none can affect another.

Registration, issuer authorization, credential issuance, granting, revocation and expiry.
Notable: `test_you_can_only_register_your_own_identity` and
`test_a_grant_only_applies_to_the_granting_holder` prove self-sovereignty is *structural* —
the functions take no holder parameter, so acting on someone else's identity is
unrepresentable, not merely forbidden.

`test_access_is_still_valid_just_before_it_expires` is paired with the expiry test on purpose:
without it, the expiry test could pass simply because access never worked at all.

### Authentication — 45 tests
Real wallets and real signatures via `eth_account` — the same cryptography MetaMask uses, not
mocks. Covers the four required scenarios plus: a signature over different text is rejected;
an expired nonce is rejected; every failure returns an identical message so an attacker
cannot learn which check failed; a tampered JWT is rejected.

Nine of these cover the **profile step** (`accounts/test_profile.py`) — the name a user enters
once an administrator has assigned their role. The rules are enforced in the React dialog for
speed, and again in Django because the dialog runs on the user's own machine:

- a Holder must give both a first and a last name; an Issuer or Verifier must give an
  institution name **and** a type;
- a wallet with no role yet cannot complete a profile at all, because the role is what decides
  which questions apply;
- `test_a_holder_cannot_claim_to_be_an_institution` sends organization fields as a Holder and
  asserts they are discarded — a modified frontend cannot use this endpoint to make a person
  look like a ministry;
- a rejected submission does **not** mark the profile complete, so a failed save cannot lock a
  user out of the dialog with no name stored;
- `display_name` is derived, never typed, so the database and every screen agree by
  construction.

Three more (`accounts/test_admin_smoke.py`) simply open the Django admin's user list, edit and
add pages. The admin is how roles are assigned, so a broken form there blocks the whole
demonstration before it starts — and a mistake in a fieldset would otherwise only appear when
a human clicked the page.

### Hashing and storage — 29 tests
`test_changing_one_byte_changes_the_hash_completely` asserts that changing `44012345` to
`44012346` leaves fewer than 20 of 64 hex characters matching — the avalanche effect,
measured rather than asserted.

`test_the_file_can_still_be_read_after_hashing` guards a real bug: reading a file moves its
cursor, so without a rewind the upload would silently store an **empty** file, and the problem
would only surface at verification looking exactly like tampering.

### The five workflows — 100+ tests
Each flow's negative cases are the substantial ones. Across all of them, the same principle
recurs: **Django never trusts the browser for a fact the chain can confirm.** Another wallet's
transaction cannot be claimed as your own in any flow, and a transaction that did not do what
is claimed is rejected by looking for the contract's own event.

### Verification — 22 tests
All five outcomes, plus the distinction that matters most: an unreachable chain or gateway
raises `VerificationUnavailable` and returns **503**, never `NOT_VERIFIED`. Reporting an
outage as tampering would be a false accusation against a document that may be genuine.

`test_nothing_is_fetched_when_access_is_denied` proves the *order* of the checks protects
privacy — a verifier without permission must learn nothing, so IPFS is never touched.

---

## Testing against a blockchain: two traps

Django rolls the database back after every test. **Nothing rolls a blockchain back.** Both of
the following actually happened during development and are worth describing in the report.

**Funds drained.** Each live test class funded fresh wallets with 5 ETH from `accounts[0]`.
That account fell from 100 ETH to under 2 and the whole suite began failing with
*insufficient funds*. Fixed by `blockchain/testing.fund_account()`, which tops up only when a
wallet is short and draws from whichever account has the most.

**The chain's clock drifted, permanently.** `evm_increaseTime`, used to test expiry, is
cumulative. Enough runs pushed Ganache's clock **nine days** into the future — and a real
7-day access grant made for the demo silently expired. Nothing looked broken: the application
correctly reported that access had expired. *The data was never wrong; the clock was.*

Fixed by `ChainSnapshotMixin`, which snapshots before each live test and calls `evm_revert`
afterwards, restoring balances, contract state and the clock together. A full run now advances
the chain by about 12 real minutes instead of days.

That episode produced an instructive artefact: while the clock was ahead, the holder's Access
page showed a grant as **Active** (the database mirror) while verification correctly returned
**ACCESS_DENIED** (the chain). That divergence is exactly why the database is never the
authority for a security decision.

---

## The acceptance test

`scripts/acceptance_test.py` runs the five workflows against the system as it will be
demonstrated — real server, real contract, real Pinata, real database — with three wallets
that sign and transact exactly as MetaMask does.

```bash
backend/venv/Scripts/python.exe scripts/acceptance_test.py --reset
```

It is the demonstration rehearsed in script form. **Run it before the defence; if it passes,
the demo will work.** `--reset` clears the workflow data first and never touches user accounts.

Last full run on a clean chain: **38 of 38 checks passed.**

---

## Browser verification

Automated tests cover the API and the contract. Every workflow was **also** driven through the
real React UI, because some defects only appear there. Three local wallet proxies stood in for
MetaMask — each holding a real private key and forwarding to Ganache — so the application's own
code path ran unchanged.

Two bugs were found this way and could not have been caught by the API tests:

- `HolderIdentity.jsx` chose its error message with `error?.message || describeContractError(error)`.
  Almost every JavaScript error has a `message`, so the translation never ran and an ethers
  failure put its raw internal dump on screen — exactly what the UI brief forbids.
- `TransactionStatus` showed a fixed list of five steps, so granting and revoking displayed
  **"✓ Preparing document"** as *completed* when neither flow prepares a document. A progress
  indicator that claims a step happened when it did not is worse than none.

---

## Known limitations

These are real and belong in the final report.

| Limitation | Consequence |
| --- | --- |
| **Documents on IPFS are unencrypted** | Anyone who learns a CID can read the document |
| **No rate limiting** | Login and verification can be called repeatedly; fine locally, not for deployment |
| **Ganache resets on restart** | The contract and all on-chain state are wiped; see the runbook |
| **No token refresh** | After an hour the user signs in again |
| **Activity feed is not paginated** | Every entry is returned at once |
| **Verification uses the newest credential** | The API accepts `credential_id` but the UI has no chooser |
| **Only the MetaMask path was tested against a real extension** | The login page offers MetaMask and Trust Wallet through EIP-6963 wallet discovery, and both buttons were verified with simulated announcements, but every end-to-end run used MetaMask. The Trust Wallet path is the same code with a different provider object, so it is expected to work — it has not been demonstrated |
| **The profile gate is enforced in the browser** | Django validates the profile *contents* on every save, but it does not block the other endpoints while a profile is incomplete. A user editing their own JavaScript could dismiss the dialog and use the system without a name; nothing is exposed by that, because a missing name only means screens fall back to showing the wallet address |
| **A name is self-declared** | Nobody checks that the wallet calling itself "Ministry of Health" is one. What the system verifies cryptographically is the *credential*, not the label its issuer chose. On-chain `addIssuer()` remains the real authorization — the name is for the reader |

### Deliberately out of scope

The guide is explicit that this is an FYP prototype and must not grow into a production
platform. Not attempted: zero-knowledge proofs, W3C DID/VC infrastructure, multi-chain
support, key recovery, HSM key storage, formal contract verification, or a security audit of
the contract by a third party.
