/**
 * Small shared formatting helpers.
 *
 * These live in one file so every screen renders a date the same way. When each page
 * formatted its own, the tables slowly drifted apart — one showing "06/09/2026", another
 * "September 6, 2026".
 */

/**
 * "06 Sep 2026" — the format used throughout the application.
 *
 * Day-month-year with a written month is unambiguous. "06/09/2026" means September in the
 * UK and June in the US, which matters when a credential's issue date is being read by
 * someone from elsewhere.
 */
export function formatDate(isoString) {
  if (!isoString) return '—'

  return new Date(isoString).toLocaleDateString('en-GB', {
    day: '2-digit',
    month: 'short',
    year: 'numeric',
  })
}

/** "06 Sep 2026, 14:32" — for the activity log, where the time matters. */
export function formatDateTime(isoString) {
  if (!isoString) return '—'

  const date = new Date(isoString)
  return `${formatDate(isoString)}, ${date.toLocaleTimeString('en-GB', {
    hour: '2-digit',
    minute: '2-digit',
  })}`
}
