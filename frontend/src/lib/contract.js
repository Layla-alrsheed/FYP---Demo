import { BrowserProvider, Contract } from 'ethers'
import IdentityManagementABI from '../contracts/IdentityManagement.json'
import { api } from '../api/client'
import { getProvider, WalletError } from './wallet'

/**
 * Talking to the smart contract from the browser.
 *
 * WHY DOES THE BROWSER TALK TO THE CONTRACT AT ALL, WHEN DJANGO ALREADY CAN?
 *   Because Django can only READ. Writing to the blockchain means signing a transaction with
 *   a private key, and the only place that key exists is inside the user's wallet extension
 *   (MetaMask or Trust Wallet), on their own machine. Django never has it — and must not, or the identity would no longer belong to
 *   the user.
 *
 *   So the division of work is:
 *       React + wallet    ->  every write (register, issue, grant, revoke)
 *       Django            ->  every read, plus checking that the writes really happened
 *
 * WHERE DOES THE CONTRACT ADDRESS COME FROM?
 *   From Django, via /api/blockchain/status/. It is deliberately NOT hard-coded here or put
 *   in the frontend's .env, because Ganache's Quickstart wipes deployments and the address
 *   changes on every redeploy. Asking the server means there is one source of truth —
 *   backend/.env, written automatically by deploy.py — and the frontend can never be left
 *   pointing at an address that no longer exists.
 *
 * WHERE DOES THE ABI COME FROM?
 *   src/contracts/IdentityManagement.json, written automatically by blockchain/compile.py
 *   every time the contract is compiled. Nobody copies it by hand, so it cannot drift out of
 *   date with the Solidity source.
 */

// Cached for the session. The address only changes on redeploy, and asking the server before
// every transaction would add a round trip to each one.
let cachedAddress = null

/** Ask Django where the contract is deployed. */
export async function getContractAddress(token) {
  if (cachedAddress) return cachedAddress

  const status = await api.get('/blockchain/status/', token)

  if (!status.connected) {
    throw new WalletError(
      'The blockchain network is not available. Please make sure Ganache is running.',
    )
  }

  if (!status.contract_deployed || !status.contract_address) {
    throw new WalletError(
      'The identity contract is not available on this network. It may need to be deployed again.',
    )
  }

  cachedAddress = status.contract_address
  return cachedAddress
}

/** Forget the cached address — used after a redeploy. */
export function resetContractCache() {
  cachedAddress = null
}

/**
 * Build a contract object that can SEND transactions.
 *
 * WHAT IS A "SIGNER"?
 *   A provider can only read the chain. A signer can also authorise things, because it is
 *   connected to an account that can produce signatures. Asking MetaMask for the signer here
 *   — rather than caching one — means we always use whichever account is currently selected.
 */
export async function getContract(token) {
  const address = await getContractAddress(token)

  // getProvider() returns the wallet the user actually chose on the login page - MetaMask
  // or Trust Wallet - not merely whichever extension happened to claim window.ethereum.
  // That matters: the transaction must be signed by the SAME address that signed the login,
  // because the contract checks msg.sender against the holder or issuer it has on record.
  const injected = getProvider()

  if (!injected) {
    throw new WalletError('No wallet was found. Please connect MetaMask or Trust Wallet.')
  }

  const provider = new BrowserProvider(injected)
  const signer = await provider.getSigner()

  return new Contract(address, IdentityManagementABI, signer)
}

/**
 * Convert a SHA-256 hex string into the form the contract's bytes32 parameter expects.
 *
 * Django sends "8f3a…92bc" (64 characters, no prefix). Solidity's bytes32 wants "0x8f3a…".
 * ethers will reject anything of the wrong length, which is a useful safety net: a truncated
 * hash fails here loudly instead of being anchored wrongly and only surfacing at
 * verification time, where it would look like tampering.
 */
export function toBytes32(hexString) {
  const cleaned = hexString.startsWith('0x') ? hexString.slice(2) : hexString

  if (cleaned.length !== 64) {
    throw new Error(`Expected a 64-character SHA-256 hash, got ${cleaned.length} characters.`)
  }

  return `0x${cleaned}`
}

/**
 * Turn an error from ethers or MetaMask into a sentence a person can act on.
 *
 * THE RULE FROM THE UI BRIEF: never show the user a raw chain error. "execution reverted:
 * Identity already registered" is precise but reads as a crash. The reasons below are the
 * `require` messages in IdentityManagement.sol, translated into plain language.
 */
export function describeContractError(error) {
  // The user pressed Reject in their wallet. That is a decision, not a failure.
  if (error?.code === 'ACTION_REJECTED' || error?.code === 4001) {
    return 'You cancelled the transaction in your wallet.'
  }

  // ethers puts the contract's revert message here when it can decode it.
  const reason = error?.reason || error?.shortMessage || error?.message || ''

  if (reason.includes('Identity already registered')) {
    return 'This wallet already has an identity registered on the blockchain.'
  }
  if (reason.includes('not an authorized issuer')) {
    return 'This wallet is not authorized to issue credentials.'
  }
  if (reason.includes('Identity is not registered')) {
    return 'You need to register your identity before you can do this.'
  }
  if (reason.includes('insufficient funds')) {
    return 'This account does not have enough ETH to pay the transaction fee.'
  }

  console.error('[contract] unhandled error:', error)
  return 'The blockchain transaction was not completed. Please try again.'
}
