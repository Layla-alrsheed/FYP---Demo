/**
 * Name validation - letters only.
 *
 * WHAT IS ALLOWED
 *   Letters from any language (Arabic, English, ...) and single spaces between words.
 *   No digits, no punctuation, no symbols.
 *
 * TWO LAYERS
 *   lettersOnly()   runs while the user types (and on paste), so a forbidden character
 *                   simply never appears in the box.
 *   validateName()  runs on submit as a second check, in case a browser autofill or an
 *                   unusual input method slipped something past the first layer.
 *
 * The backend enforces the same rule (accounts/serializers.py) - this file is only the
 * convenience layer, because the browser can be modified by whoever is using it.
 */

// \p{L} = any Unicode letter. The `u` flag is what makes \p{...} work.
const NAME_PATTERN = /^\p{L}+(?: \p{L}+)*$/u

/** Strips everything that is not a letter or a space, and tidies the spacing. */
export function lettersOnly(value) {
  return value
    .replace(/[^\p{L}\s]/gu, '')   // drop digits, punctuation, symbols, emoji
    .replace(/\s+/g, ' ')          // any run of whitespace becomes one space
    .replace(/^ /, '')             // no leading space; a trailing one is allowed while typing
}

/**
 * Returns an error sentence, or null if the value is fine.
 * @param {string} value
 * @param {string} emptyMessage  shown when the field is blank
 * @param {string} label         used in "<label> can contain letters only."
 */
export function validateName(value, emptyMessage, label) {
  const trimmed = value.trim()
  if (!trimmed) return emptyMessage
  if (!NAME_PATTERN.test(trimmed)) return `${label} can contain letters only.`
  return null
}
