import { Link } from 'react-router-dom'

/**
 * NotFound — shown for any URL that matches no route.
 *
 * WHY BOTHER WITH THIS PAGE?
 *   Without it, a mistyped URL renders nothing at all and the application looks broken. A
 *   short, plain message and a way back is all that is needed — this is the error-state rule
 *   applied to navigation.
 */
export default function NotFound() {
  return (
    <div style={{
      display: 'flex',
      flexDirection: 'column',
      alignItems: 'center',
      justifyContent: 'center',
      minHeight: '100%',
      gap: 'var(--space-3)',
      padding: 'var(--space-6)',
      textAlign: 'center',
    }}>
      <h1>Page not found</h1>
      <p className="text-secondary">The page you are looking for does not exist.</p>
      <Link to="/">Return to the dashboard</Link>
    </div>
  )
}
