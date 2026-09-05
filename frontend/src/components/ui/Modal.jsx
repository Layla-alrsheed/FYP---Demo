import { useEffect, useRef } from 'react'
import './Modal.css'

/**
 * Modal — the confirmation dialog used before irreversible actions.
 *
 * WHY DOES THIS PROJECT NEED IT?
 *   Granting and revoking access are BLOCKCHAIN TRANSACTIONS. They cost gas, they are
 *   permanent, and they change who can see someone's identity. The UI brief requires a
 *   confirmation step before each one:
 *
 *       "Company B will no longer be able to verify your identity.  [Cancel] [Revoke]"
 *
 *   A modal is the right shape for this because it interrupts, states the consequence in
 *   plain words, and offers a way out.
 *
 * WHAT DOES useEffect DO HERE?
 *   useEffect runs code AFTER React has updated the DOM. We use it for two things that
 *   reach outside React: listening for the Escape key, and moving keyboard focus into the
 *   dialog. The function it returns is the cleanup — React runs it when the modal closes,
 *   which is what stops the key listener from piling up every time the modal opens.
 */
export default function Modal({ open, title, children, onClose, footer }) {
  // useRef holds a reference to a real DOM element so we can call .focus() on it.
  const dialogRef = useRef(null)

  useEffect(() => {
    if (!open) return

    function handleKeyDown(event) {
      // ACCESSIBILITY: Escape must close any dialog. A keyboard user who cannot reach the
      // Cancel button would otherwise be trapped.
      if (event.key === 'Escape') onClose?.()
    }

    document.addEventListener('keydown', handleKeyDown)
    // Move focus into the dialog so the next Tab press lands on its buttons rather than on
    // the page behind it.
    dialogRef.current?.focus()

    // The cleanup function: remove the listener when the modal closes or unmounts.
    return () => document.removeEventListener('keydown', handleKeyDown)
  }, [open, onClose])   // re-run only when `open` or `onClose` changes

  // Returning null renders nothing at all — the modal is absent from the DOM when closed,
  // not merely hidden.
  if (!open) return null

  return (
    // The overlay dims the page behind. Clicking it closes the dialog, which is the
    // behaviour people expect.
    <div className="modal__overlay" onClick={onClose}>
      <div
        className="modal"
        ref={dialogRef}
        // role + aria-modal tell assistive technology this is a dialog and that the content
        // behind it is inert.
        role="dialog"
        aria-modal="true"
        aria-labelledby="modal-title"
        tabIndex={-1}
        // Stops a click INSIDE the dialog from bubbling up to the overlay and closing it.
        onClick={(event) => event.stopPropagation()}
      >
        <header className="modal__header">
          <h2 id="modal-title" className="modal__title">{title}</h2>
        </header>

        <div className="modal__body">{children}</div>

        {footer && <footer className="modal__footer">{footer}</footer>}
      </div>
    </div>
  )
}
