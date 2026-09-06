import { BrowserProvider } from 'ethers'

/**
 * Everything that talks to the user's wallet - MetaMask or Trust Wallet.
 *
 * WHY IS THIS IN ITS OWN FILE?
 *   MetaMask is an external system with its own quirks — it may not be installed, the user
 *   may refuse a prompt, they may switch accounts mid-session. Keeping all of that in one
 *   module means the React components stay readable and there is a single place to look
 *   when wallet behaviour needs to change.
 *
 * WHAT IS AN INJECTED PROVIDER (window.ethereum)?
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

/**
 * ---------------------------------------------------------------------------------------
 * CHOOSING BETWEEN TWO WALLETS  (the EIP-6963 part)
 * ---------------------------------------------------------------------------------------
 *
 * THE PROBLEM
 *   There is only one `window.ethereum`. If a user has BOTH MetaMask and Trust Wallet
 *   installed, both extensions try to claim it, and whichever loaded last wins. The page
 *   then has no way to reach the other one, and no way even to know it exists - so a
 *   "Connect with Trust Wallet" button would silently open MetaMask.
 *
 * THE FIX: EIP-6963, "Multi Injected Provider Discovery"
 *   Instead of fighting over one variable, every wallet ANNOUNCES itself with a browser
 *   event, carrying its own name, icon and - the important part - its own provider object.
 *   The page listens, collects them all, and lets the user pick. Nothing is overwritten.
 *
 *   The conversation is two events:
 *
 *       page   --- eip6963:requestProvider  -->   every installed wallet
 *       wallet --- eip6963:announceProvider -->   page   { info: {uuid, name, rdns}, provider }
 *
 *   `rdns` is a stable reverse-DNS id ("io.metamask", "com.trustwallet.app"). We match on
 *   it rather than on the display name, because a name is marketing text that can change.
 *
 * WHY THE OLD `window.ethereum` PATH IS STILL HERE
 *   EIP-6963 is recent. An older extension may announce nothing at all, and then the only
 *   way in is the single injected object. Keeping both means a wallet is never unreachable:
 *   discovery first, injection as the fallback.
 */

// The wallets this project offers a button for, in the order the login page shows them.
export const SUPPORTED_WALLETS = [
  {
    id: 'metamask',
    rdns: 'io.metamask',
    name: 'MetaMask',
    installUrl: 'https://metamask.io/download/',
  },
  {
    id: 'trust',
    rdns: 'com.trustwallet.app',
    name: 'Trust Wallet',
    installUrl: 'https://trustwallet.com/download',
  },
]

// Everything that has announced itself so far, keyed by rdns.
const announced = new Map()

// Which wallet the user picked. Remembered in localStorage so that a page refresh - and the
// contract calls in lib/contract.js - keep using the SAME wallet the session was opened
// with, rather than silently falling back to whichever extension owns window.ethereum.
const SELECTED_KEY = 'identity_wallet_rdns'

let listening = false

/** Start collecting announcements. Safe to call repeatedly; it only subscribes once. */
function startListening() {
  if (listening || typeof window === 'undefined') return
  listening = true

  window.addEventListener('eip6963:announceProvider', (event) => {
    const detail = event.detail
    if (detail?.info?.rdns && detail.provider) {
      announced.set(detail.info.rdns, detail)
    }
  })
}

/**
 * Ask every installed wallet to announce itself, and return what we know.
 *
 * WHY THE SMALL DELAY?
 *   The announcements arrive as events, which are delivered after the current function
 *   finishes. Requesting and reading in the same breath would always find an empty list.
 *   50ms is far more than an extension needs to answer a synchronous event, and the login
 *   page calls this once when it opens, so the wait is never in the user's way.
 *
 * @returns {Promise<Array>} one entry per supported wallet:
 *          { id, name, rdns, installUrl, detected, provider }
 */
export async function discoverWallets() {
  startListening()

  if (typeof window !== 'undefined') {
    window.dispatchEvent(new Event('eip6963:requestProvider'))
    await new Promise((resolve) => setTimeout(resolve, 50))
  }

  return SUPPORTED_WALLETS.map((wallet) => {
    const found = announced.get(wallet.rdns)

    // FALLBACK for a wallet that does not announce itself: the injected object often still
    // carries a flag saying which extension it is. This is guesswork, which is exactly why
    // it is only reached when proper discovery found nothing.
    const injected = typeof window !== 'undefined' ? window.ethereum : undefined
    const injectedMatches =
      !found &&
      injected &&
      ((wallet.id === 'metamask' && injected.isMetaMask && !injected.isTrust) ||
        (wallet.id === 'trust' && (injected.isTrust || injected.isTrustWallet)))

    return {
      ...wallet,
      detected: Boolean(found || injectedMatches),
      provider: found?.provider || (injectedMatches ? injected : null),
    }
  })
}

/**
 * The provider every other part of the app must use.
 *
 * ORDER OF PREFERENCE
 *   1. the wallet the user chose on the login page, if it is still announcing itself;
 *   2. window.ethereum, for an older extension or a session started before discovery ran.
 *
 * lib/contract.js calls this too, which is what guarantees that the wallet that SIGNED THE
 * LOGIN is the same wallet that later signs the register / issue / grant / revoke
 * transactions. Two different wallets would mean two different addresses, and the contract
 * would reject the transaction as coming from the wrong account.
 */
export function getProvider() {
  if (typeof window === 'undefined') return undefined

  let chosen = null
  try {
    chosen = localStorage.getItem(SELECTED_KEY)
  } catch {
    // Storage can be unavailable in a private window; fall through to window.ethereum.
  }

  if (chosen && announced.has(chosen)) {
    return announced.get(chosen).provider
  }

  return window.ethereum
}

/** Remember which wallet the user connected with. */
export function rememberWallet(rdns) {
  try {
    localStorage.setItem(SELECTED_KEY, rdns)
  } catch {
    // A browser with storage disabled still works - we simply fall back to window.ethereum.
  }
}

/** Forget the chosen wallet. Called on sign-out, so the next user can pick again. */
export function forgetWallet() {
  try {
    localStorage.removeItem(SELECTED_KEY)
  } catch {
    // Nothing to clean up if storage was unavailable in the first place.
  }
}

/** Is ANY wallet reachable in this browser? */
export function isWalletAvailable() {
  return typeof window !== 'undefined' && Boolean(getProvider())
}

// Begin listening as soon as this module loads. Wallets announce themselves early, and a
// listener attached too late would miss the announcement entirely.
startListening()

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
export async function connectWallet(eip1193Provider) {
  // The login page passes the provider belonging to the button that was clicked. Everything
  // else calls this with no argument and gets whichever wallet the session is using.
  const injected = eip1193Provider || getProvider()

  if (!injected) {
    throw new WalletError(
      'No wallet was found. Please install MetaMask or Trust Wallet to continue.',
    )
  }

  try {
    const provider = new BrowserProvider(injected)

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
export async function signMessage(message, eip1193Provider) {
  const injected = eip1193Provider || getProvider()

  if (!injected) {
    throw new WalletError('No wallet was found.')
  }

  try {
    const provider = new BrowserProvider(injected)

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
  const injected = getProvider()
  if (!injected?.on) return () => {}

  function handleAccountsChanged(accounts) {
    // An empty array means the user disconnected this site in the wallet.
    callback(accounts.length > 0 ? accounts[0].toLowerCase() : null)
  }

  injected.on('accountsChanged', handleAccountsChanged)

  return () => injected.removeListener?.('accountsChanged', handleAccountsChanged)
}
