import { useState } from 'react'
import './HashDisplay.css'

/**
 * HashDisplay — shows a wallet address, hash, CID or transaction hash.
 *
 * WHY IS THIS A COMPONENT?
 *   Blockchain values are long. A SHA-256 hash is 64 characters, a transaction hash is 66.
 *   Printed in full they stretch across the screen, break the table layout on a phone, and
 *   are impossible to read anyway. The UI brief requires them shortened, with a copy button:
 *
 *       0x71A3...9A92    [copy]
 *
 *   Shortening is safe because nobody reads these by eye — they copy them into a block
 *   explorer. What people DO check by eye is the first and last few characters, which is
 *   exactly what we keep.
 */
export default function HashDisplay({ value, label, chars = 6 }) {
  // useState gives this component a small piece of memory. `copied` is true for two seconds
  // after the button is pressed, which is what turns the label into "Copied".
  const [copied, setCopied] = useState(false)

  if (!value) {
    return <span className="hash hash--empty">—</span>
  }

  // Only shorten if the value is genuinely long; a short string is left alone.
  const shortened =
    value.length > chars * 2 + 4
      ? `${value.slice(0, chars)}...${value.slice(-4)}`
      : value

  async function handleCopy() {
    try {
      // The Clipboard API is asynchronous and needs a secure context (https or localhost),
      // which is why this is awaited and wrapped in try/catch.
      await navigator.clipboard.writeText(value)
      setCopied(true)
      setTimeout(() => setCopied(false), 2000)
    } catch {
      // If the browser blocks clipboard access we simply do nothing visible rather than
      // showing a scary error for a convenience feature.
    }
  }

  return (
    <span className="hash">
      {/* title= shows the FULL value on hover, so nothing is truly hidden. */}
      <code className="hash__value" title={value}>{shortened}</code>
      <button
        type="button"
        className="hash__copy"
        onClick={handleCopy}
        // ACCESSIBILITY: the button's visible text is just an icon, so it needs a written
        // label that names WHAT is being copied.
        aria-label={`Copy ${label || 'value'}`}
      >
        {copied ? 'Copied' : 'Copy'}
      </button>
    </span>
  )
}
