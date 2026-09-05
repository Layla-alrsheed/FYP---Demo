import './Button.css'

/**
 * Button
 *
 * WHAT IS IT?
 *   Every clickable action in the application uses this one component.
 *
 * WHY DO WE NEED IT?
 *   If each page styled its own buttons they would slowly drift apart — different padding,
 *   different blue. One component means one appearance and one place to fix a problem.
 *
 * PROPS
 *   variant  'primary'   the main action on a screen (Grant Access, Issue Credential)
 *            'secondary' a supporting action (Cancel)
 *            'danger'    a destructive action (Revoke Access)
 *   loading  shows a spinner and blocks further clicks while a request is in flight
 *   ...rest  anything else (onClick, type, aria-label) passes straight to the <button>
 */
export default function Button({
  children,
  variant = 'primary',
  loading = false,
  disabled = false,
  type = 'button',
  ...rest
}) {
  return (
    <button
      type={type}
      className={`btn btn--${variant}`}
      // A loading button must not be clickable, or an impatient user could submit the
      // same blockchain transaction twice. Disabling it during the request prevents that.
      disabled={disabled || loading}
      // ACCESSIBILITY: tells a screen reader the button is busy, since the spinner is
      // purely visual and would otherwise go unannounced.
      aria-busy={loading}
      {...rest}
    >
      {loading && <span className="btn__spinner" aria-hidden="true" />}
      {children}
    </button>
  )
}
