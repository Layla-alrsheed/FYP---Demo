"""
Errors the blockchain service can raise.

WHY DEFINE OUR OWN EXCEPTIONS INSTEAD OF LETTING web3.py's ESCAPE?
    Two reasons.

    1. The rest of the project should not have to know about web3.py. A view catches
       BlockchainError; it does not import anything from web3. If we ever swapped the
       library, only services.py would change.

    2. web3.py's errors are written for developers ("ConnectionError: HTTPConnectionPool...").
       The UI brief forbids showing that to a user. These classes carry a message that is
       already safe to display, while the technical detail goes to the server log.
"""


class BlockchainError(Exception):
    """Base class — catch this to catch any blockchain problem.

    `message` is safe to show a user. `detail` is for the log.
    """

    default_message = "The blockchain service is currently unavailable."

    def __init__(self, message=None, detail=None):
        self.message = message or self.default_message
        self.detail = detail
        super().__init__(self.message)


class BlockchainUnavailable(BlockchainError):
    """Ganache is not running, or the RPC URL is wrong."""

    default_message = (
        "Cannot reach the blockchain network. Please make sure Ganache is running."
    )


class ContractNotConfigured(BlockchainError):
    """CONTRACT_ADDRESS is missing from .env, or no contract exists at that address.

    The second case is the common one in this project: Ganache's Quickstart creates a fresh
    chain every time it starts, which wipes deployed contracts. The address in .env then
    points at an empty address, so the message says exactly what to do about it.
    """

    default_message = (
        "The identity contract is not available on this network. "
        "It may need to be deployed again."
    )


class TransactionNotFound(BlockchainError):
    """A transaction hash the application asked about does not exist on this chain."""

    default_message = "That blockchain transaction could not be found."


class TransactionFailed(BlockchainError):
    """The transaction was mined but the contract rejected it (a `require` failed)."""

    default_message = "The blockchain transaction was not completed."
