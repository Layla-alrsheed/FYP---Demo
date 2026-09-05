import { useState } from 'react'
import { Navigate, useNavigate } from 'react-router-dom'
import { api } from '../api/client'
import Button from '../components/ui/Button'
import { useAuth } from '../context/AuthContext'
import { homeFor } from '../lib/routes'
import { connectWallet, isWalletAvailable, signMessage, WalletError } from '../lib/wallet'
import './Login.css'

/**
 * Login — the only page reachable without being signed in.
 *
 * THE FULL FLOW THIS COMPONENT DRIVES
 *
 *     Component
 *         ↓  user clicks "Connect Wallet"
 *     connectWallet()            MetaMask popup → returns the address
 *         ↓
 *     GET /api/auth/nonce/       Django stores a one-time nonce, returns the message
 *         ↓
 *     signMessage(message)       MetaMask popup → user approves → returns a signature
 *         ↓
 *     POST /api/auth/login/      Django recovers the signer and compares
 *         ↓
 *     signIn(user, token)        stored in context and localStorage
 *         ↓
 *     navigate to the dashboard for this user's role
 *
 * WHY IS THERE A `step` STATE INSTEAD OF A SINGLE `loading` FLAG?
 *   Because three different things happen, and two of them wait on the USER, not on the
 *   network. "Waiting for MetaMask" and "Verifying with the server" mean completely
 *   different things: the first is a hint to go and look at the MetaMask window. A single
 *   spinner would leave the user staring at a frozen screen wondering what to do.
 *
 * WE NEVER ASK FOR: a private key, a seed phrase, or a recovery phrase. Any site that does
 * is trying to steal the wallet.
 */

// The stages of login, used to pick the message shown under the button.
const STEP_MESSAGES = {
  connecting: 'Waiting for MetaMask to connect...',
  requesting: 'Preparing your login request...',
  signing: 'Please confirm the signature request in MetaMask.',
  verifying: 'Verifying your signature...',
}

export default function Login() {
  const { user, signIn } = useAuth()
  const navigate = useNavigate()

  // `null` when idle, otherwise one of the keys above.
  const [step, setStep] = useState(null)
  const [error, setError] = useState(null)

  const walletAvailable = isWalletAvailable()
  const busy = step !== null

  // Someone who is already signed in has no business on the login page — showing them
  // "Connect Wallet" again would be confusing. Send them where they belong instead.
  if (user) {
    return <Navigate to={homeFor(user.role)} replace />
  }

  async function handleConnect() {
    setError(null)

    try {
      // --- 1. Which wallet is the user? ---
      setStep('connecting')
      const walletAddress = await connectWallet()

      // --- 2. Ask Django for a one-time challenge ---
      setStep('requesting')
      const { message } = await api.get(
        `/auth/nonce/?wallet_address=${encodeURIComponent(walletAddress)}`,
      )

      // --- 3. Have MetaMask sign it ---
      // `message` is passed through EXACTLY as received. Changing even one character would
      // produce a signature over different text, and Django's check would fail.
      setStep('signing')
      const signature = await signMessage(message)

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
      // Clearing the step returns the button to its normal state so the user can retry.
      setStep(null)
    }
  }

  return (
    <div className="login">
      <main className="login__panel">
        <h1 className="login__title">Digital Identity System</h1>
        <p className="login__subtitle">
          Sign in with your Ethereum wallet to manage your identity, credentials and access
          permissions.
        </p>

        {walletAvailable ? (
          <>
            <Button
              variant="primary"
              className="login__connect"
              onClick={handleConnect}
              loading={busy}
            >
              {busy ? 'Connecting...' : 'Connect Wallet'}
            </Button>

            {/* role="status" so a screen reader announces each stage as it changes. */}
            {busy && (
              <p className="login__note" role="status">
                {STEP_MESSAGES[step]}
              </p>
            )}
          </>
        ) : (
          // MetaMask is not installed. Telling the user to "try again" would be useless —
          // they need to install something first, so we say exactly that and link to it.
          <div className="login__missing">
            <p>
              MetaMask was not found in this browser. This application uses a wallet instead
              of a password, so MetaMask is required to sign in.
            </p>
            <a href="https://metamask.io/download/" target="_blank" rel="noreferrer">
              Install MetaMask
            </a>
          </div>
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
