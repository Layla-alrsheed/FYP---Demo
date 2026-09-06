# Demonstration runbook

Everything needed to present the project, in the order you need it.

**The single most useful thing in this document is §7, Troubleshooting.** Read it before the
day, not during.

---

## 1. Thirty minutes before

Run these in order. Each takes seconds; together they are the difference between a smooth
demonstration and a scramble.

### 1.0 The short way: `start.bat`

Double-click **`start.bat`** in the project root, or run it from a terminal:

```bash
start.bat
```

It does §1.1 to §1.3 for you, in the only order that works, and stops with a clear message
if any step fails. The one thing it cannot do is click **QUICKSTART** for you — it launches
Ganache, tells you to click it, then waits up to three minutes for the chain to answer.

It is deliberately careful about the two things that go wrong most often:

- **It only redeploys when it has to.** It checks whether code actually exists at the
  `CONTRACT_ADDRESS` in `backend/.env` *on the chain that is currently running*. A fresh
  Ganache means a fresh deployment; an untouched chain keeps the contract and the demo data
  you already have. Force a new deployment with `start.bat /fresh` — which is what you want
  after rehearsing with `acceptance_test.py`.
- **It starts Django only after deploying.** Django reads `CONTRACT_ADDRESS` once, at
  startup, so a server started too early points at an address where nothing exists.

Django and React each get their own window, so **closing the launcher does not stop them** —
close the "Django backend" and "React frontend" windows for that.

> If port 8000 is already taken, the script says so and continues rather than killing your
> server. Close that window yourself and run the script again: a Django left over from
> before a Ganache restart is holding a contract address that no longer exists, and every
> blockchain call will fail in a confusing way.

Read §1.1 to §1.3 anyway. In a viva you may well be asked what the script is doing, and
"it starts three services and deploys a contract, in that order, because Django reads the
address at startup" is a much better answer than "I double-click it".

### 1.1 Start the services

**Ganache** — open the app and click **QUICKSTART**. It listens on `http://127.0.0.1:7545`.

```bash
powershell -c "Start-Process 'shell:AppsFolder\GanacheUI_rb4352f0jd4m2!GanacheUI'"
```

> **Give it about 25 seconds.** Measured on this machine, Ganache took 24 seconds from launch
> to actually serving RPC — and it briefly answers one request before settling, which can
> fool a quick check. If `deploy.py` says it cannot reach Ganache, wait and try again before
> assuming anything is wrong.

**Django**

```bash
cd backend && venv/Scripts/python.exe manage.py runserver
```

**React**

```bash
cd frontend && npm run dev
```

### 1.2 Deploy the contract

Ganache's Quickstart creates a **brand-new chain every time it starts**, so the previously
deployed contract is gone. This is not optional.

```bash
backend/venv/Scripts/python.exe blockchain/deploy.py
```

It writes `CONTRACT_ADDRESS` into `backend/.env`. **Restart Django afterwards** so it reads
the new address.

### 1.3 Prepare the accounts and the clean slate

```bash
backend/venv/Scripts/python.exe scripts/prepare_demo.py
```

This creates the three demonstration accounts with their roles, funds them, authorizes the
issuer on the contract, and clears any leftover data. It ends with **READY** or a list of
exactly what is wrong and how to fix it.

### 1.4 Rehearse it once, automatically

```bash
backend/venv/Scripts/python.exe scripts/acceptance_test.py --reset
```

This runs all five workflows against the live system in about a minute. **If it prints
"ALL FIVE WORKFLOWS PASSED", your demonstration will work.** If it does not, fix that before
going any further.

Then run `prepare_demo.py` again to return to a clean slate — the acceptance test leaves
everything done, and you want to do it live.

> The acceptance test registers the holder **on-chain**, and a blockchain cannot be rewound.
> So after rehearsing you must **restart Ganache and redeploy** for a truly clean run. Budget
> two minutes for this.

---

## 2. MetaMask

Only needed once per machine.

**Add the network** — MetaMask → Networks → Add network manually:

| Field | Value |
| --- | --- |
| Network name | Ganache |
| RPC URL | `http://127.0.0.1:7545` |
| Chain ID | `1337` |
| Currency symbol | ETH |

**Import the three accounts** — MetaMask → Account menu → Import account → Private key:

| Role | Private key |
| --- | --- |
| Holder | `0x59c6995e998f97a5a0044966f0945389dc9e86dae88c7a8412f4603b6b78690d` |
| Issuer | `0x5de4111afa1a4b94908f83103eb1f1706367c2e68ca870fc3fb9a804cdab365a` |
| Verifier | `0x7c852118294e51e653712a81e05800f419141751be58f605c371e15141b007a6` |

Rename them in MetaMask to **Holder**, **Issuer (University)** and **Verifier (Company B)** —
switching accounts mid-demonstration is far less error-prone when they are labelled.

> These are publicly known test keys used in countless tutorials. They hold nothing on any
> real network. **Never reuse them for anything that matters**, and say so if asked — it shows
> you understand what a private key is.

---

## 3. The accounts

| Role | Address | Name shown |
| --- | --- | --- |
| Holder | `0x7099…79c8` | — |
| Issuer | `0x3C44…93BC` | University of Example |
| Verifier | `0x90F7…b906` | Company B |

Your Django admin account is separate and unaffected by any of the scripts.

**The identity document** to upload is `docs/demo/national-id.txt`. Any file works — a PDF or
image is more convincing on screen — but this one is small, opens instantly, and its contents
are readable if someone asks what was hashed.

---

## 4. The demonstration sequence

The whole story takes about eight minutes. Switch MetaMask accounts between each actor.

### Step 1 — The Holder signs in *(no password anywhere)*

Open `http://localhost:5173`, select the **Holder** account in MetaMask, click **Continue
with MetaMask**, and approve the signature request.

> Worth saying: *"There is no password in this system. MetaMask is proving I control this
> wallet by signing a one-time random number. Nothing secret is ever sent."*

**The login page offers two wallets.** Only the ones actually installed are clickable; the
other shows *"Not installed — get it"*. If asked why there are two buttons rather than one
generic *Connect*: a browser can hold several wallets and they all compete for the same
`window.ethereum` object, so a generic button opens whichever one won that race. The page uses
**EIP-6963 wallet discovery**, where each wallet announces itself with its own provider, and
the button you press is the wallet you get — for the login signature and for every later
transaction.

Demonstrate with MetaMask. Only the MetaMask path has been driven end to end (`docs/TESTING.md`
lists this under Known limitations); do not claim the Trust Wallet path has been rehearsed.

### Step 2 — Register the identity *(Flow A)*

**Identity → Register Identity →** choose `docs/demo/national-id.txt` → **Continue** →
approve in MetaMask.

Point at the transaction stages as they appear. When it finishes, show the Identity page:

> *"The document itself is on IPFS. Only its fingerprint and storage address went on the
> blockchain — no personal data is on-chain."*

### Step 3 — The Issuer issues a credential *(Flow B)*

Switch MetaMask to **Issuer**, click **Disconnect**, then **Connect Wallet**.

**Issue Credential →** select the holder → Student ID → student number `44012345` →
**Issue Credential** → review → **Continue**.

**MetaMask asks twice.** This is the moment to explain the difference:

> *"The first prompt is a signature — it costs nothing and proves who issued this. The second
> is a transaction that writes the fingerprint to the blockchain. The hash proves the document
> hasn't changed; the signature proves who created it. You need both: without the signature
> anyone could invent a credential and hash it."*

### Step 4 — The Holder grants access *(Flow C)*

Switch to **Holder**. **Access → Grant Access →** Company B → 7 days → **Grant Access** →
**Continue** → approve.

> *"This is the heart of the project. The permission is stored against my wallet address, so
> only I can give it — not an administrator, not the server. And it expires by itself."*

### Step 5 — The Verifier verifies *(Flow D)* → **VERIFIED**

Switch to **Verifier**. **Verify Identity → Verify Identity**.

The green **✓ IDENTITY VERIFIED** panel appears.

> *"Behind that: the server checked the blockchain for permission, downloaded the credential
> from IPFS, recomputed its SHA-256, compared it with the value anchored at issuance, and
> checked the issuer's signature. The verifier gets a yes or no — never the document."*

### Step 6 — Tamper with the document → **NOT VERIFIED**

In a terminal:

```bash
cd backend && venv/Scripts/python.exe manage.py simulate_tampering --holder 0x70997970C51812dc3A010C7d01b50e0d17dc79C8
```

It prints the anchored hash, forges the document (student number `44012345` → `99999999`),
uploads the forgery, and points the **database** at it.

Verify again in the browser: **✕ IDENTITY NOT VERIFIED**.

> *"I just did what an attacker who had broken into the database could do — swapped the stored
> document for a forgery. What I could not do is change the blockchain. The recomputed hash no
> longer matches the anchored one, so it's caught."*

Restore before continuing:

```bash
venv/Scripts/python.exe manage.py simulate_tampering --holder 0x70997970C51812dc3A010C7d01b50e0d17dc79C8 --restore
```

> Worth adding: *"Notice how it recovered — it read the original storage address back off the
> blockchain. The chain is not just how we detect the tampering, it's how we undo it."*

### Step 7 — The Holder revokes *(Flow E)* → **ACCESS DENIED**

Switch to **Holder**. **Access → Revoke →** read the confirmation aloud → **Revoke Access** →
approve.

Switch to **Verifier** and try to verify: the holder no longer appears, and a direct attempt
returns **ACCESS DENIED**.

> *"Nothing about the credential changed — same document, same hash, same signature, still on
> the same blockchain. Only my decision changed, and that alone stopped the verification. In a
> centralized system I'd have to ask the company to delete my data and hope they did."*

### Optional — The profile step

`prepare_demo.py` leaves all three demonstration accounts with a completed profile, so nothing
interrupts the eight-minute story. To show the step itself, open
`http://127.0.0.1:8000/admin/`, find the account, untick **profile completed**, and sign in as
it: a dialog asks for a first and last name (Holder) or an institution name and type,
Government or Company (Issuer / Verifier), and the account cannot proceed until it is answered.

> Worth saying: *"Assigning a role says what this wallet may do. It does not say who it is.
> Until somebody answers, every screen can only show 0x71a3…9a92 — which tells a verifier
> nothing about the institution it is being asked to trust."*

Be precise about what the name is and is not: it is a **label**, self-declared and not
verified by anyone. What the system proves cryptographically is the credential and the
issuer's signature; `addIssuer()` on the contract is still the real authorization.

### Step 8 — The audit trail

Switch to **Holder** → **Activity**.

> *"Chapter One of my thesis says centralized systems fail because users have no way to audit
> who accessed their data. Here is every verification anyone performed on my identity, who did
> it, and what the answer was — including the one that was refused."*

---

## 5. Questions you should expect

**"Why doesn't the smart contract do the hash comparison? Your Figure 3.6 shows it doing that."**

The honest answer, and a good one: a smart contract has no network access. It cannot fetch
from IPFS and cannot hash a file it was not given, because every operation must be
reproducible by every node on the network. Django does the fetching and comparing; the chain
stores the value being compared against. The security property is unchanged — what must be
tamper-proof is the *trusted value*, and that is on-chain.

**"Is the document encrypted on IPFS?"**

No, and that is a known limitation in the report. A CID is not a secret: anyone who learns one
can fetch the document. On-chain privacy holds — no personal data is on the blockchain — but
off-chain confidentiality depends on the CID not being shared. Encrypting before upload would
be the first thing to add.

**"What stops me issuing myself a credential?"**

Two independent checks. The Django role decides what the interface offers; the contract keeps
its own registry of authorized issuers and rejects anyone else. Even with full control of the
server you could not anchor a credential, because that rule is enforced on-chain.

**"What if someone steals the database?"**

They get metadata and could swap a CID — which is exactly what step 6 demonstrated, and it is
detected. They cannot forge a credential, because that needs the issuer's private key, and
they cannot grant themselves access, because that needs the holder's.

**"Why is this better than a normal database with good access control?"**

Because in a normal system you are trusting the operator. Here the permission lives somewhere
the operator cannot edit, the audit trail cannot be quietly rewritten, and tampering is
detectable by anyone rather than only by the people who run the server.

---

## 6. What not to claim

Being precise about the limits is more impressive than overselling, and a supervisor will
probe them anyway.

- It runs on **Ganache**, a local chain. It has not been deployed to a public network.
- Documents on IPFS are **unencrypted**.
- Selective disclosure is **per verifier and time-bounded**, not per attribute. Proving
  "over 18" without revealing a birth date needs zero-knowledge proofs — future work.
- There is **no key recovery**. Lose the wallet, lose the identity. A real system would need
  social recovery or a similar mechanism.
- There is **no rate limiting**, and the demo depends on Pinata being reachable.

---

## 7. Troubleshooting

### "The identity contract is not available on this network"

**Ganache was restarted.** By far the most common problem — it happened repeatedly during
development.

```bash
backend/venv/Scripts/python.exe blockchain/deploy.py
cd backend && venv/Scripts/python.exe manage.py authorize_issuer 0x3C44CdDdB6a900fa2b585dd299e03d12FA4293BC
```

Then **restart Django**. Takes under a minute; rehearse it once so it is not the first time.

### "This wallet already has an identity registered"

The chain still has the holder's registration from a rehearsal, and a blockchain cannot be
rewound. Restart Ganache, redeploy, re-authorize the issuer, restart Django, then run
`prepare_demo.py` again.

### "Cannot reach Ganache" immediately after starting it

You were too quick. Ganache takes roughly 25 seconds to start serving RPC. Wait and re-run.

### "Cannot reach the server"

Django is not running, or it crashed. Check the terminal it is running in.

### Two Django processes

If a route returns 404 that you know exists, an old `runserver` may still hold port 8000 and
be answering with stale code. Check with `netstat -ano | grep ":8000"` — if two processes are
LISTENING, kill both and start one.

### Verification is slow, or times out

The Pinata gateway is occasionally slow — during testing a retrieval took two 30-second
timeouts before succeeding. Retrieval retries three times automatically, so **wait**. To
reduce the risk, verify once during setup so the gateway has the document cached.

### MetaMask says "nonce too high" or a transaction hangs

Ganache was restarted while MetaMask still held the old chain's history. In MetaMask:
**Settings → Advanced → Clear activity tab data**, for each imported account.

### A verification returns ACCESS_DENIED when it should not

Check the **chain**, not the page. The Access page reads the database mirror; verification
reads the contract. If they disagree, the contract is right.

```bash
cd backend && venv/Scripts/python.exe -c "import sys; sys.path.insert(0,'.'); import os, django; os.environ.setdefault('DJANGO_SETTINGS_MODULE','config.settings'); django.setup(); from blockchain import services as b; print(b.has_access('0x7099...','0x90f7...'))"
```

The likeliest cause is that the grant expired — including because a test moved Ganache's clock
forward. Grant again.

### Nothing works and time is running out

Restart everything in this order, which resolves almost anything:

```
1. Ganache            stop, start, QUICKSTART
2. blockchain/deploy.py
3. manage.py authorize_issuer <issuer address>
4. restart Django
5. scripts/prepare_demo.py
6. scripts/acceptance_test.py --reset      (confirms it works)
7. scripts/prepare_demo.py                 (clean slate again)
```

---

## 8. Final checklist

- [ ] Ganache running, Quickstart clicked
- [ ] Contract deployed, Django restarted afterwards
- [ ] `prepare_demo.py` says **READY**
- [ ] `acceptance_test.py` says **ALL FIVE WORKFLOWS PASSED**
- [ ] `prepare_demo.py` run once more, for a clean slate
- [ ] MetaMask has the Ganache network and all three accounts, renamed
- [ ] The login page shows **Continue with MetaMask** (not "Not installed")
- [ ] `docs/demo/national-id.txt` findable in the file picker
- [ ] Browser zoom raised so the audience can read it
- [ ] A second terminal open, ready for the tampering command
- [ ] Internet connection working (Pinata)
