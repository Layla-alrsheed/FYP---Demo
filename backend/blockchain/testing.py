"""
Helpers shared by the live blockchain tests.

WHY THIS FILE EXISTS — A REAL PROBLEM THAT BIT US
    Several test classes create a throwaway wallet and fund it from a Ganache account, so it
    can pay gas. Each class was sending 5 ETH from `accounts[0]`.

    On a database that is fine, because Django rolls every test back. **A blockchain cannot
    be rolled back.** Every transfer is permanent, so the funder's balance only ever goes
    down — across every test class, every run, for the whole life of the chain. Account 0
    started with 100 ETH and had drained to under 2 ETH, at which point the entire suite
    began failing with "insufficient funds for gas * price + value".

    That is not a flaky test; it is the test suite slowly destroying its own environment.

THE FIX, AND WHY IT IS SHAPED THIS WAY
    1. Fund only when the wallet is actually short, instead of every time.
    2. Send a small amount. Gas on Ganache is cheap — a fraction of an ETH covers hundreds of
       transactions, so 5 ETH was about a thousand times more than needed.
    3. Draw from whichever Ganache account currently has the most, so no single account is
       drained while nine others sit untouched.

    Together these make the cost per run negligible instead of cumulative.
"""

# Enough for hundreds of transactions at Ganache's gas price, and small enough that the
# chain's ten funded accounts will outlast any realistic number of test runs.
DEFAULT_TOP_UP_ETH = 1

# Below this, a wallet is topped up. Above it, funding is skipped entirely.
MINIMUM_BALANCE_ETH = 0.5


def fund_account(w3, address, minimum_eth=MINIMUM_BALANCE_ETH, top_up_eth=DEFAULT_TOP_UP_ETH):
    """Give `address` enough ETH to pay gas, if it does not already have it.

    Returns True if a transfer happened, False if the wallet was already funded.
    """
    balance = w3.eth.get_balance(address)

    if balance >= w3.to_wei(minimum_eth, "ether"):
        return False

    funder = richest_account(w3)

    w3.eth.wait_for_transaction_receipt(
        w3.eth.send_transaction({
            "from": funder,
            "to": address,
            "value": w3.to_wei(top_up_eth, "ether"),
        })
    )
    return True


def richest_account(w3):
    """The Ganache account with the highest balance.

    Spreading the cost this way means one account is never drained while the others are
    untouched — which is exactly how the suite ran itself out of funds before.
    """
    accounts = w3.eth.accounts
    return max(accounts, key=lambda address: w3.eth.get_balance(address))


def send_signed(w3, function_call, account, gas=500_000):
    """Send a contract call from an account whose private key we hold.

    This is what MetaMask does in the browser: build the transaction, sign it locally, and
    submit the signed bytes. Ganache's own accounts are unlocked and can use
    `transact({"from": ...})` instead, but a wallet we created ourselves must sign.

    Returns the transaction hash as a 0x-prefixed string.
    """
    transaction = function_call.build_transaction({
        "from": account.address,
        "nonce": w3.eth.get_transaction_count(account.address),
        "gas": gas,
        "gasPrice": w3.eth.gas_price,
    })

    signed = account.sign_transaction(transaction)
    tx_hash = w3.eth.send_raw_transaction(signed.raw_transaction)
    w3.eth.wait_for_transaction_receipt(tx_hash)

    # hexbytes v1 returns "0x..." from .hex(); v2 returns bare hex. Handle both.
    return tx_hash.to_0x_hex() if hasattr(tx_hash, "to_0x_hex") else "0x" + tx_hash.hex().removeprefix("0x")


# ---------------------------------------------------------------------------------------
# Snapshots — undoing what a test did to the chain
# ---------------------------------------------------------------------------------------

def take_snapshot(w3):
    """Record the chain's current state and return an id that can restore it.

    WHY THIS IS NECESSARY — A SECOND WAY TESTS DAMAGED THE ENVIRONMENT
        Django rolls the database back after every test. **Nothing rolls the blockchain
        back**, so anything a test does to the chain is permanent and leaks into every later
        test and into the running application.

        Two symptoms of this actually appeared in the project:

        1. Balances only ever fell, until the funder ran out (see fund_account above).
        2. `evm_increaseTime`, used to test expiry, moves Ganache's clock forward
           PERMANENTLY and CUMULATIVELY. Enough test runs pushed the chain's clock days into
           the future — and a real 7-day access grant made for the demo silently expired,
           because from the chain's point of view a week had passed.

        The second one is nastier, because nothing looks broken: the application correctly
        reports that access has expired. The data was never wrong; the clock was.

    THE FIX
        Snapshot before each live test, revert afterwards. `evm_revert` restores balances,
        contract state and the clock together, so a test leaves the chain exactly as it
        found it.
    """
    return w3.provider.make_request("evm_snapshot", [])["result"]


def revert_snapshot(w3, snapshot_id):
    """Restore the chain to a snapshot, undoing everything since — including the clock."""
    if snapshot_id is not None:
        w3.provider.make_request("evm_revert", [snapshot_id])


class ChainSnapshotMixin:
    """Mixin for live test classes: snapshot before each test, revert after.

    Use alongside django.test.TestCase. `self.w3` must exist before setUp runs.
    """

    def setUp(self):
        self._snapshot_id = take_snapshot(self.w3)
        super().setUp()

    def tearDown(self):
        super().tearDown()
        revert_snapshot(self.w3, self._snapshot_id)
