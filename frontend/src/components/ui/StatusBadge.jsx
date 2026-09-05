import './StatusBadge.css'

/**
 * StatusBadge — shows the state of an identity, credential or access grant.
 *
 * THE ACCESSIBILITY RULE THIS COMPONENT EXISTS TO ENFORCE
 *   The UI brief says: "Status is not communicated only through color." Around 1 in 12 men
 *   has some form of colour blindness, and red and green are the most commonly confused
 *   pair — which is exactly the pair that means "revoked" and "verified" here.
 *
 *   So every badge shows a SYMBOL and a WORD as well as a colour. Read in black and white,
 *   "✓ Valid" and "✕ Revoked" are still completely unambiguous.
 */

// One place that maps a status to how it looks and reads. Adding a new status means adding
// one line here, and every screen picks it up.
const STATUS_MAP = {
  verified: { tone: 'success', symbol: '✓', label: 'Verified' },
  valid:    { tone: 'success', symbol: '✓', label: 'Valid' },
  active:   { tone: 'success', symbol: '✓', label: 'Active' },
  confirmed:{ tone: 'success', symbol: '✓', label: 'Confirmed' },

  revoked:  { tone: 'error',   symbol: '✕', label: 'Revoked' },
  failed:   { tone: 'error',   symbol: '✕', label: 'Failed' },
  denied:   { tone: 'error',   symbol: '✕', label: 'Denied' },
  not_verified: { tone: 'error', symbol: '✕', label: 'Not verified' },

  pending:  { tone: 'warning', symbol: '⚠', label: 'Pending' },
  expired:  { tone: 'warning', symbol: '⚠', label: 'Expired' },

  unregistered: { tone: 'neutral', symbol: '—', label: 'Not registered' },
  unassigned:   { tone: 'neutral', symbol: '—', label: 'Unassigned' },
}

export default function StatusBadge({ status, label }) {
  // Look the status up, falling back to a neutral badge if it is unknown. A missing entry
  // should never crash a page — it just renders plainly.
  const key = String(status || '').toLowerCase()
  const config = STATUS_MAP[key] || { tone: 'neutral', symbol: '—', label: status || 'Unknown' }

  return (
    <span className={`badge badge--${config.tone}`}>
      {/* aria-hidden on the symbol: the word right after it already says the same thing,
          so a screen reader would otherwise read the state twice. */}
      <span aria-hidden="true">{config.symbol}</span>
      {label || config.label}
    </span>
  )
}
