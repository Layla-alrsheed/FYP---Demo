import { useEffect, useState } from 'react'
import { Navigate, useNavigate } from 'react-router-dom'
import { api } from '../api/client'
import { useAuth } from '../context/AuthContext'
import { homeFor } from '../lib/routes'
import {
  connectWallet,
  discoverWallets,
  rememberWallet,
  signMessage,
  WalletError,
} from '../lib/wallet'
import metamaskLogo from '../assets/metamask.svg'
import trustWalletLogo from '../assets/trustwallet.svg'
import './Login.css'

/**
 * Login — the only page reachable without being signed in.
 *
 * THE FULL FLOW THIS COMPONENT DRIVES
 *
 *     Component
 *         ↓  user clicks one of the two wallet buttons
 *     connectWallet(provider)    wallet popup → returns the address
 *         ↓
 *     GET /api/auth/nonce/       Django stores a one-time nonce, returns the message
 *         ↓
 *     signMessage(message)       wallet popup → user approves → returns a signature
 *         ↓
 *     POST /api/auth/login/      Django recovers the signer and compares
 *         ↓
 *     signIn(user, token)        stored in context and localStorage
 *         ↓
 *     navigate to the dashboard for this user's role
 *
 * WHY ARE THERE TWO BUTTONS INSTEAD OF ONE "CONNECT WALLET"?
 *   Because a browser can have more than one wallet installed, and they all compete for the
 *   single `window.ethereum` object — so a generic button opens whichever extension happens
 *   to have won that race, which may not be the one the user meant. lib/wallet.js uses
 *   EIP-6963 wallet discovery to get each wallet's OWN provider object, and these buttons
 *   let the user say which one they mean. The chosen provider is then used for the login
 *   signature AND for every later blockchain transaction.
 *
 * WHY IS `step` A STATE INSTEAD OF A SINGLE `loading` FLAG?
 *   Because three different things happen, and two of them wait on the USER, not on the
 *   network. "Waiting for your wallet" and "Verifying with the server" mean completely
 *   different things: the first is a hint to go and look at the wallet window. A single
 *   spinner would leave the user staring at a frozen screen wondering what to do.
 *
 * WE NEVER ASK FOR: a private key, a seed phrase, or a recovery phrase. Any site that does
 * is trying to steal the wallet.
 */

// The stages of login, used to pick the message shown under the buttons.
const STEP_MESSAGES = {
  connecting: 'Waiting for your wallet to connect...',
  requesting: 'Preparing your login request...',
  signing: 'Please confirm the signature request in your wallet.',
  verifying: 'Verifying your signature...',
}

// The logo for each wallet id, so the markup below stays a simple loop.
const WALLET_LOGOS = {
  metamask: metamaskLogo,
  trust: trustWalletLogo,
}

export default function Login() {
  const { user, signIn } = useAuth()
  const navigate = useNavigate()

  // What lib/wallet.js found: one entry per supported wallet, each with `detected` and its
  // own `provider`. Starts empty because discovery is asynchronous.
  const [wallets, setWallets] = useState([])
  const [discovering, setDiscovering] = useState(true)

  // `null` when idle, otherwise one of the STEP_MESSAGES keys.
  const [step, setStep] = useState(null)
  // Which wallet's button was pressed — used to show the spinner on that button only.
  const [activeWallet, setActiveWallet] = useState(null)
  const [error, setError] = useState(null)

  const busy = step !== null

  /**
   * Ask the installed wallets to announce themselves, once, when the page opens.
   *
   * An effect is the right tool: this synchronises React with an external system (the
   * browser's wallet extensions), and the state is set after an await rather than during
   * the render.
   */
  useEffect(() => {
    let cancelled = false

    discoverWallets().then((found) => {
      // Do not write into state if the page was left while discovery was still running.
      if (cancelled) return
      setWallets(found)
      setDiscovering(false)
    })

    return () => { cancelled = true }
  }, [])

  // Someone who is already signed in has no business on the login page — showing them
  // "Connect Wallet" again would be confusing. Send them where they belong instead.
  if (user) {
    return <Navigate to={homeFor(user.role)} replace />
  }

  async function handleConnect(wallet) {
    setError(null)
    setActiveWallet(wallet.id)

    try {
      // --- 1. Which wallet is the user? ---
      // The wallet's OWN provider is passed in, so this opens the extension whose button
      // was clicked, even when two wallets are installed side by side.
      setStep('connecting')
      const walletAddress = await connectWallet(wallet.provider)

      // Remember the choice before signing, because every later transaction — register,
      // issue, grant, revoke — must be signed by this same wallet.
      rememberWallet(wallet.rdns)

      // --- 2. Ask Django for a one-time challenge ---
      setStep('requesting')
      const { message } = await api.get(
        `/auth/nonce/?wallet_address=${encodeURIComponent(walletAddress)}`,
      )

      // --- 3. Have the wallet sign it ---
      // `message` is passed through EXACTLY as received. Changing even one character would
      // produce a signature over different text, and Django's check would fail.
      setStep('signing')
      const signature = await signMessage(message, wallet.provider)

      // --- 4. Send the proof to Django ---
      setStep('verifying')
      const result = await api.post('/auth/login/', {
        wallet_address: walletAddress,
        signature,
      })

      // --- 5. Remember the session and move on ---
      signIn(result.user, result.access, result.refresh)
      navigate(homeFor(result.user.role), { replace: true })
    } catch (caught) {
      // WalletError and ApiError both already carry a message written for a user; the
      // technical detail was logged to the console where it was raised.
      if (caught instanceof WalletError) {
        setError(caught.message)
      } else {
        setError(caught?.message || 'Could not sign you in. Please try again.')
      }
      // Clearing the step returns the buttons to their normal state so the user can retry.
      setStep(null)
      setActiveWallet(null)
    }
  }

  // True when neither extension is installed. The advice then has to be "install one",
  // not "try again" — the user cannot fix this by clicking harder.
  const noneDetected = !discovering && wallets.every((wallet) => !wallet.detected)

  return (
    <div className="login">
      <main className="login__panel">
        <h1 className="login__title">Digital Identity System</h1>
        <p className="login__subtitle">
          Sign in with your Ethereum wallet to manage your identity, credentials and access
          permissions.
        </p>

        {discovering ? (
          <p className="login__note" role="status">Looking for your wallet...</p>
        ) : (
          <>
            <ul className="login__wallets">
              {wallets.map((wallet) => {
                const isActive = activeWallet === wallet.id

                return (
                  <li key={wallet.id}>
                    {wallet.detected ? (
                      <button
                        type="button"
                        className="wallet-button"
                        onClick={() => handleConnect(wallet)}
                        // Every button is disabled while any login is in progress, so a
                        // second wallet cannot be opened halfway through the first.
                        disabled={busy}
                      >
                        <img
                          className="wallet-button__logo"
                          src={WALLET_LOGOS[wallet.id]}
                          alt=""            /* decorative: the name is already in the text */
                          aria-hidden="true"
                        />
                        <span className="wallet-button__label">
                          Continue with {wallet.name}
                        </span>
                        {/* Status is never colour alone — the word says what is happening. */}
                        {isActive && (
                          <span className="wallet-button__status">Connecting...</span>
                        )}
                      </button>
                    ) : (
                      // Not installed. The button is replaced by an install link rather than
                      // a dead disabled control, so the user has something to act on.
                      <a
                        className="wallet-button wallet-button--missing"
                        href={wallet.installUrl}
                        target="_blank"
                        rel="noreferrer"
                      >
                        <img
                          className="wallet-button__logo"
                          src={WALLET_LOGOS[wallet.id]}
                          alt=""
                          aria-hidden="true"
                        />
                        <span className="wallet-button__label">{wallet.name}</span>
                        <span className="wallet-button__status">Not installed — get it</span>
                      </a>
                    )}
                  </li>
                )
              })}
            </ul>

            {/* role="status" so a screen reader announces each stage as it changes. */}
            {busy && (
              <p className="login__note" role="status">
                {STEP_MESSAGES[step]}
              </p>
            )}

            {noneDetected && (
              <p className="login__missing">
                No wallet was found in this browser. This application uses a wallet instead
                of a password, so one of the two above is required to sign in.
              </p>
            )}
          </>
        )}

        {error && (
          <p className="login__error" role="alert">
            {error}
          </p>
        )}
      </main>

      <p className="login__security">
        This application will never ask for your private key or recovery phrase.
      </p>
    </div>
  )
}
