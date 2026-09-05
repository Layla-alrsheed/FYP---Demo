import { BrowserProvider } from 'ethers'

/**
 * Everything that talks to MetaMask.
 *
 * WHY IS THIS IN ITS OWN FILE?
 *   MetaMask is an external system with its own quirks — it may not be installed, the user
 *   may refuse a prompt, they may switch accounts mid-session. Keeping all of that in one
 *   module means the React components stay readable and there is a single place to look
 *   when wallet behaviour needs to change.
 *
 * WHAT IS window.ethereum?
 *   When MetaMask is installed it injects an object called `ethereum` into every page. That
 *   object is the ONLY channel a website has to the wallet. Notice what it does not offer:
 *   there is no way to read a private key or a seed phrase. A site can ask for the address,
 *   and ask the user to approve a signature or a transaction — nothing more. The user
 *   approves every one of those in MetaMask's own window, which the page cannot touch.
 *
 * THREE THINGS STUDENTS MUST BE ABLE TO DISTINGUISH
 *   wallet address  public, like an account number — safe to share
 *   private key     secret, never leaves MetaMask, never seen by this application
 *   signature       proof produced with the private key, safe to share, proves ownership
 */

/** Is the MetaMask extension present in this browser? */
export function isWalletAvailable() {
  return typeof window !== 'undefined' && typeof window.ethereum !== 'undefined'
}

/**
 * An error carrying a message that is safe to show a user.
 *
 * MetaMask's own errors are written for developers ("User denied message signature"). The
 * UI brief requires plain language on screen, so we translate here and keep the raw error
 * for the console.
 */
export class WalletError extends Error {
  constructor(message, cause) {
    super(message)
    this.name = 'WalletError'
    this.cause = cause
  }
}

/**
 * Turns a MetaMask error into something a user can act on.
 *
 * Code 4001 is the standard "the user clicked Reject". That is not a failure of the
 * application, so it must not be reported as one — the user made a choice.
 * Code -32002 means a MetaMask window is already open and waiting.
 */
function describeWalletError(error) {
  if (error?.code === 4001 || error?.code === 'ACTION_REJECTED') {
    return 'You cancelled the request in MetaMask.'
  }
  if (error?.code === -32002) {
    return 'MetaMask is already asking for approval. Please check the MetaMask window.'
  }
  return 'Could not complete the wallet request. Please try again.'
}

/**
 * Asks MetaMask for the user's account.
 *
 * This triggers the MetaMask popup the first time a site is used. The user chooses which
 * account to reveal — the site cannot pick for them, and cannot see accounts they did not
 * share.
 *
 * @returns {Promise<string>} the wallet address, lowercased
 */
export async function connectWallet() {
  if (!isWalletAvailable()) {
    throw new WalletError(
      'MetaMask was not found. Please install the MetaMask browser extension to continue.',
    )
  }

  try {
    const provider = new BrowserProvider(window.ethereum)

    // eth_requestAccounts prompts the user. (The similar eth_accounts does NOT prompt — it
    // returns only accounts already shared, which is why it is not used here.)
    const accounts = await provider.send('eth_requestAccounts', [])

    if (!accounts || accounts.length === 0) {
      throw new WalletError('No account was selected in MetaMask.')
    }

    // Lowercased to match how Django stores addresses, so the two always agree.
    return accounts[0].toLowerCase()
  } catch (error) {
    if (error instanceof WalletError) throw error
    console.error('[wallet] connect failed:', error)
    throw new WalletError(describeWalletError(error), error)
  }
}

/**
 * Asks the user to sign a message.
 *
 * WHAT THE USER SEES: MetaMask shows the full text and asks them to approve. They can read
 * exactly what they are agreeing to before signing — which is why the login message Django
 * builds is written in plain language.
 *
 * SIGNING A MESSAGE IS NOT A TRANSACTION. It costs no gas, moves no funds and changes
 * nothing on the blockchain. It is purely a proof of ownership. Granting access, later in
 * the project, IS a transaction — and students should be able to explain the difference.
 *
 * @param {string} message  the exact text from Django, unmodified
 * @returns {Promise<string>} the signature, as a 0x-prefixed hex string
 */
export async function signMessage(message) {
  if (!isWalletAvailable()) {
    throw new WalletError('MetaMask was not found.')
  }

  try {
    const provider = new BrowserProvider(window.ethereum)

    // The "signer" represents the account that can authorise things. Asking for it here
    // rather than caching it means we always sign with whichever account is currently
    // selected in MetaMask.
    const signer = await provider.getSigner()

    // signMessage applies the standard "\x19Ethereum Signed Message:\n" prefix before
    // signing. Django's encode_defunct applies the identical prefix before recovering the
    // address — that agreement is what makes verification work across the two languages.
    return await signer.signMessage(message)
  } catch (error) {
    console.error('[wallet] signing failed:', error)
    throw new WalletError(describeWalletError(error), error)
  }
}

/**
 * Runs a callback when the user switches account or disconnects in MetaMask.
 *
 * WHY DOES THIS MATTER?
 *   Our JWT was issued for one specific wallet. If the user switches to a different account
 *   in MetaMask, the page would still be showing the previous account's identity and
 *   credentials — which is both confusing and wrong. So we sign them out and let them
 *   authenticate again as the new account.
 *
 * Returns a cleanup function that removes the listener.
 */
export function onAccountChanged(callback) {
  if (!isWalletAvailable()) return () => {}

  function handleAccountsChanged(accounts) {
    // An empty array means the user disconnected this site in MetaMask.
    callback(accounts.length > 0 ? accounts[0].toLowerCase() : null)
  }

  window.ethereum.on('accountsChanged', handleAccountsChanged)

  return () => window.ethereum.removeListener('accountsChanged', handleAccountsChanged)
}
