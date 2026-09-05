import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import Button from '../components/ui/Button'
import { Select } from '../components/ui/Field'
import { useAuth } from '../context/AuthContext'
import './Login.css'

/**
 * Login — the only page you can reach without being signed in.
 *
 * HOW LOGIN WILL WORK (implemented in Phase 3)
 *
 *     Connect Wallet
 *          ↓
 *     MetaMask returns the wallet address
 *          ↓
 *     GET /api/auth/nonce/   Django creates a one-time random number
 *          ↓
 *     MetaMask asks the user to SIGN a message containing that nonce
 *          ↓
 *     POST /api/auth/login/  { wallet_address, signature }
 *          ↓
 *     Django recovers the signer's address from the signature and compares it
 *          ↓
 *     match → Django returns a JWT → the user is signed in
 *
 * WHY A SIGNATURE INSTEAD OF A PASSWORD?
 *   Signing proves you hold the private key for that address, without ever revealing it.
 *   There is no password for an attacker to steal from our database, because there is no
 *   password stored anywhere.
 *
 * WE NEVER ASK FOR: a private key, a seed phrase, or a recovery phrase. Any site that does
 * is attempting theft. MetaMask keeps the key and only hands back signatures.
 */

// TEMPORARY — PHASE 2 ONLY.
// MetaMask is wired up in Phase 3. Until then this preview lets us open and review the
// Holder, Issuer and Verifier screens. Delete this block, and the preview panel below,
// as soon as Phase 3 is merged.
const PREVIEW_ROLES = [
  { value: 'HOLDER', label: 'Holder' },
  { value: 'ISSUER', label: 'Issuer' },
  { value: 'VERIFIER', label: 'Verifier' },
]

export default function Login() {
  const { signIn } = useAuth()
  // useNavigate lets us move to another page from inside an event handler, rather than by
  // rendering a <Link> the user has to click.
  const navigate = useNavigate()

  const [previewRole, setPreviewRole] = useState('HOLDER')

  function handlePreview() {
    const address = '0x71a3000000000000000000000000000000009a92'
    signIn(
      {
        wallet_address: address,
        short_address: '0x71a3...9a92',
        role: previewRole,
        display_name: '',
      },
      null,   // no JWT yet — Phase 3 supplies the real one
    )
    navigate(`/${previewRole.toLowerCase()}`)
  }

  return (
    <div className="login">
      <main className="login__panel">
        <h1 className="login__title">Digital Identity System</h1>
        <p className="login__subtitle">
          Sign in with your Ethereum wallet to manage your identity, credentials and access
          permissions.
        </p>

        <Button variant="primary" disabled className="login__connect">
          Connect Wallet
        </Button>
        <p className="login__note">
          Wallet connection is implemented in Phase 3.
        </p>

        {/* ---- TEMPORARY PREVIEW PANEL — remove in Phase 3 ---- */}
        <div className="login__preview">
          <p className="login__preview-label">
            Preview mode — for reviewing the interface before wallet login exists.
          </p>
          <Select
            label="View the application as"
            value={previewRole}
            onChange={(event) => setPreviewRole(event.target.value)}
            options={PREVIEW_ROLES}
          />
          <Button variant="secondary" onClick={handlePreview}>
            Open preview
          </Button>
        </div>
      </main>

      <p className="login__security">
        This application will never ask for your private key or recovery phrase.
      </p>
    </div>
  )
}
