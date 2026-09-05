# Smart Contract — `IdentityManagement.sol`

Solidity `^0.8.20`, compiled with **solc 0.8.24** targeting the **London** EVM.

---

## What the contract is for

It holds the facts the system must be able to trust:

- who has registered an identity, and the fingerprint of their document
- which addresses are authorized to issue credentials
- the fingerprint of every issued credential, and who issued it
- who may verify whom, and until when

**It holds no personal data.** Everything written to a blockchain is public and permanent,
so names, documents and credential contents stay off-chain on IPFS. Only SHA-256 hashes and
IPFS references go on-chain.

**It cannot fetch or hash an IPFS file.** A contract has no network access. The hash
*comparison* happens in Django; the contract's job is to be the tamper-proof place the
trusted hash is *stored*. The thesis's Flow D diagram draws this the other way round — be
ready to explain the difference, as it is the most likely question in a viva.

---

## Toolchain

No Hardhat, no Truffle. Ganache is the only blockchain tool installed.

| Step | Command |
| --- | --- |
| Compile | `backend/venv/Scripts/python.exe blockchain/compile.py` |
| Test | `backend/venv/Scripts/python.exe blockchain/tests/test_identity_management.py` |
| Deploy | `backend/venv/Scripts/python.exe blockchain/deploy.py` |

`compile.py` calls the official `solc` binary directly and writes the ABI to
`backend/blockchain/abi/` and `frontend/src/contracts/` automatically, so those copies can
never drift out of date with the source.

### Why the EVM version is pinned to London

solc 0.8.24 targets the *Shanghai* EVM by default, which uses an instruction called `PUSH0`
introduced in that upgrade. Ganache's EVM is older and does not recognise it — deploying
Shanghai bytecode fails immediately with the unhelpful error
`VM Exception: invalid opcode`. Targeting London produces bytecode that avoids `PUSH0`.

The Solidity source is identical either way; only the machine code differs. **This actually
happened during Phase 4** and cost a full test run before it was diagnosed.

---

## State

```solidity
address public immutable owner;                                  // set once, at deployment

mapping(address => Identity) private identities;
mapping(address => bool) public authorizedIssuers;
mapping(address => Credential[]) private credentials;
mapping(address => mapping(address => uint256)) private accessExpiry;  // holder => verifier => expiry
```

**Why `Identity` has an `exists` flag.** In Solidity every possible mapping key already
"exists" and returns a zero-filled value — there is no such thing as a missing key. Without
the flag, "never registered" and "registered with a zero hash" would be indistinguishable.

**Why `bytes32` for hashes.** A SHA-256 digest is exactly 32 bytes. `bytes32` fits it
precisely, costs far less gas than a `string`, and makes a wrong-length hash unrepresentable.

**Why the access map stores an expiry, not a boolean.** Access is time-limited by design, so
it lapses on its own even if the holder never revokes. A value of `0` means no access — which
is also exactly what revoking sets it to, so one comparison covers *never granted*, *revoked*
and *expired* at once.

---

## Functions

| Function | Who may call | Enforces | Emits |
| --- | --- | --- | --- |
| `registerIdentity(bytes32, string)` | anyone, for themselves | not already registered; hash and CID non-empty | `IdentityRegistered` |
| `addIssuer(address)` | owner only | not already authorized | `IssuerAdded` |
| `removeIssuer(address)` | owner only | currently authorized | `IssuerRemoved` |
| `issueCredential(address, bytes32, string)` | authorized issuers only | holder is registered | `CredentialIssued` |
| `revokeCredential(address, uint256)` | the issuing issuer only | not already revoked | `CredentialRevoked` |
| `grantAccess(address, uint256)` | registered holders, for themselves | verifier ≠ self, ≠ zero; duration > 0 | `AccessGranted` |
| `revokeAccess(address)` | the holder | a grant exists | `AccessRevoked` |
| `hasAccess(address, address)` | anyone (`view`) | — | — |

Read-only helpers: `getIdentity`, `isRegistered`, `getCredential`, `getCredentialCount`,
`getAccessExpiry`, `owner`, `authorizedIssuers`.

### The three security ideas worth defending

**`msg.sender` cannot be faked.** The network derives it from the transaction's signature,
so claiming to be someone else would require their private key. Every access rule rests on
this one property.

**Self-sovereignty is structural, not a rule.** `registerIdentity` and `grantAccess` take no
`holder` parameter — they always act on `msg.sender`. Registering an identity for someone
else, or granting access to someone else's identity, is not *forbidden*; it is
**impossible**. No administrator and no compromised server can do it either.

**Issuer authorization lives on-chain.** Even if an attacker fully compromised the Django
server, they still could not anchor a credential: `onlyAuthorizedIssuer` is enforced by the
contract, where our server has no authority.

### `view` versus a transaction

`hasAccess` and the getters are `view`: they change nothing, are answered from a node's local
copy of the chain, cost no gas, and return instantly. Everything else is a transaction —
signed, mined into a block, permanent, and it costs gas. Students should be able to explain
this distinction clearly.

---

## Events

`IdentityRegistered` · `CredentialIssued` · `CredentialRevoked` · `AccessGranted` ·
`AccessRevoked` · `IssuerAdded` · `IssuerRemoved`

A contract cannot call out to an application, so events are how it announces that something
happened. Django reads them to build the audit log in Phase 12. Parameters marked `indexed`
can be searched (for example, every `AccessGranted` where `holder == 0x71a3…`); Solidity
allows at most three per event.

---

## Tests

**40 tests, all passing**, run against a live Ganache chain with real transactions — not
simulations. Each test deploys a fresh contract, so no test can affect another.

The seven scenarios the FYP guide requires:

| Required | Test |
| --- | --- |
| Registration | `test_a_holder_can_register_an_identity` |
| Authorized issuer | `test_an_authorized_issuer_can_issue_a_credential` |
| **Unauthorized issuer** | `test_an_unauthorized_issuer_cannot_issue_a_credential` |
| Credential issuance | `test_the_issuer_recorded_is_the_caller` |
| Grant access | `test_a_holder_can_grant_access` |
| Revocation | `test_a_holder_can_revoke_access` |
| **Access expiration** | `test_access_expires_on_its_own` |

Expiry is tested by moving Ganache's clock forward with `evm_increaseTime` rather than
waiting a real day. A paired test (`test_access_is_still_valid_just_before_it_expires`)
confirms access expires at the *right* moment — without it, the expiry test could pass
simply because access never worked at all.

`FullWorkflowTest` runs the entire demonstration sequence in one test:
register → authorize → issue → grant → verify → revoke → denied.

---

## Deployment

```bash
backend/venv/Scripts/python.exe blockchain/deploy.py --issuer 0xYourIssuerWallet
```

The script compiles, deploys, reads `owner()` back as a sanity check, writes
`CONTRACT_ADDRESS` into `backend/.env`, and saves a record to `blockchain/build/deployment.json`.

A contract's address is derived from the deployer's address and transaction count, so
**every deployment produces a new address** and the old contract keeps existing with its old
data. That is why the address is written to configuration rather than hard-coded.

> **Ganache's Quickstart creates a new chain each time it starts, wiping every deployed
> contract.** If the application suddenly cannot find the contract, re-run `deploy.py` and
> restart Django.

### First deployment on this machine

```
address:  0x0a2C0aD00B3befec6b9661648A1c95B10fbCCfB4
deployer: 0xC8a1AcC3bBA096CBf1a27936E9e48D28cfF577a3   (Ganache account 0, contract owner)
chain id: 1337
gas used: 1,255,400
```

---

## Known limitations (be honest about these in the report)

- **Ganache is a local chain.** It resets on restart; this is not a public deployment.
- **The contract is not upgradeable.** Fixing a bug means deploying a new contract, and the
  old data does not come with it. Upgrade proxies are deliberately out of scope.
- **`block.timestamp` can be nudged by a few seconds** by a miner. Irrelevant here because
  access windows are measured in days, but students should know the limitation.
- **Credential lists grow without bound.** A holder with thousands of credentials would make
  `getCredentialCount` loops expensive. Not a concern at prototype scale.
