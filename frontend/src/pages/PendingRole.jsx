import Button from '../components/ui/Button'
import { useAuth } from '../context/AuthContext'

/**
 * PendingRole — shown when a wallet has authenticated but has no role yet.
 *
 * WHY DOES THIS SCREEN EXIST?
 *   We decided roles are assigned by an administrator. So there is a real gap between "this
 *   person proved they own this wallet" and "this person is allowed to do something". Without
 *   this screen they would authenticate successfully and then land on a blank page with no
 *   explanation, which reads as a broken application.
 *
 *   This is the empty-state rule applied to a whole account: say what is happening, and say
 *   what happens next.
 */
export default function PendingRole() {
  const { user, disconnect } = useAuth()

  return (
    <div style={{
      display: 'flex',
      flexDirection: 'column',
      alignItems: 'center',
      justifyContent: 'center',
      minHeight: '100%',
      padding: 'var(--space-6) var(--space-4)',
      textAlign: 'center',
    }}>
      <div style={{
        maxWidth: '420px',
        padding: 'var(--space-6)',
        background: 'var(--color-surface)',
        border: '1px solid var(--color-border)',
        borderRadius: 'var(--radius-md)',
      }}>
        <h1 style={{ marginBottom: 'var(--space-3)' }}>Account pending approval</h1>

        <p className="text-secondary">
          Your wallet has been connected successfully, but a role has not been assigned to it
          yet. An administrator must assign your account as a Holder, Issuer or Verifier
          before you can use the system.
        </p>

        {/* Says what happens next, so the wait has a visible end. An empty state that only
            says "nothing here" leaves the user with no idea what they are waiting for. */}
        {user?.display_name && (
          <p className="text-secondary text-sm">
            Request sent as <strong>{user.display_name}</strong>. You can change this name
            later from your Profile page once your role is approved.
          </p>
        )}

        <p className="text-secondary mono text-sm">{user?.wallet_address}</p>

        <div style={{ marginTop: 'var(--space-4)' }}>
          <Button variant="secondary" onClick={disconnect}>Disconnect</Button>
        </div>
      </div>
    </div>
  )
}