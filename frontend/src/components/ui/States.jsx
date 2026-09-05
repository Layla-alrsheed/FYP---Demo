import './States.css'

/**
 * LoadingState, EmptyState and ErrorMessage.
 *
 * WHY ARE THESE THREE TOGETHER?
 *   They are the three things a screen can show instead of its data, and almost every page
 *   in this application needs all three:
 *
 *       is it still loading?   → LoadingState
 *       did it fail?           → ErrorMessage
 *       is there nothing yet?  → EmptyState
 *       otherwise              → the real content
 *
 *   The UI brief requires all three on every list. A blank screen leaves the user unsure
 *   whether the app is broken, slow, or simply has nothing to show.
 */

/**
 * Shown while an API call or a blockchain read is in progress.
 * Always pass a message that says WHAT is loading — "Checking blockchain access..." tells
 * the user far more than a bare spinner.
 */
export function LoadingState({ message = 'Loading...' }) {
  return (
    // role="status" makes a screen reader announce the message when it appears, without
    // stealing focus from whatever the user was doing.
    <div className="state" role="status">
      <span className="state__spinner" aria-hidden="true" />
      <p className="state__message">{message}</p>
    </div>
  )
}

/**
 * Shown when a list is legitimately empty — no credentials yet, no verifiers yet.
 *
 * An empty state should say what is missing and, where useful, what to do about it.
 * `action` is an optional button (for example "Register Identity").
 */
export function EmptyState({ title, description, action }) {
  return (
    <div className="state">
      <h3 className="state__title">{title}</h3>
      {description && <p className="state__message">{description}</p>}
      {action && <div className="state__action">{action}</div>}
    </div>
  )
}

/**
 * Shown when something failed.
 *
 * THE RULE FROM THE UI BRIEF: never show the user a raw technical error.
 *   Bad:  "TypeError: Cannot read properties of undefined"
 *   Bad:  "execution reverted: caller is not an authorized issuer"
 *   Good: "Unable to load credentials. Please try again."
 *
 * The technical detail still goes to the browser console for the developer — it just does
 * not go on the screen. `onRetry` adds a Try Again button when retrying makes sense.
 */
export function ErrorMessage({ message = 'Something went wrong. Please try again.', onRetry }) {
  return (
    // role="alert" is more assertive than role="status": it interrupts, because an error is
    // something the user needs to know about now.
    <div className="state state--error" role="alert">
      <p className="state__message">{message}</p>
      {onRetry && (
        <button type="button" className="state__retry" onClick={onRetry}>
          Try again
        </button>
      )}
    </div>
  )
}
