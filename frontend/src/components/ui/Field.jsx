import { useId } from 'react'
import './Field.css'

/**
 * Input and Select — the two form controls this project needs.
 *
 * WHY DO THEY LIVE IN ONE FILE?
 *   They share the same label, hint and error layout. Splitting them would duplicate that
 *   markup for no benefit. The UI brief warns against creating components just to have more
 *   components.
 *
 * WHY useId()?
 *   ACCESSIBILITY: a <label> must point at its input through a matching id, otherwise a
 *   screen-reader user hears an unlabeled box, and clicking the label does not focus the
 *   field. useId() is React's built-in way to generate an id that is unique on the page,
 *   even if the same field is rendered twice.
 */

export function Input({ label, hint, error, id, ...rest }) {
  const generatedId = useId()
  const inputId = id || generatedId
  const errorId = `${inputId}-error`

  return (
    <div className="field">
      {label && <label htmlFor={inputId}>{label}</label>}
      <input
        id={inputId}
        className={`field__control ${error ? 'field__control--error' : ''}`}
        // Tells assistive technology this field is invalid, and points at the message
        // that explains why. Colour alone is never enough.
        aria-invalid={error ? 'true' : undefined}
        aria-describedby={error ? errorId : undefined}
        {...rest}
      />
      {hint && !error && <p className="field__hint">{hint}</p>}
      {/* role="alert" makes a screen reader announce the error the moment it appears. */}
      {error && <p className="field__error" id={errorId} role="alert">{error}</p>}
    </div>
  )
}

export function Select({ label, hint, error, options = [], id, ...rest }) {
  const generatedId = useId()
  const selectId = id || generatedId
  const errorId = `${selectId}-error`

  return (
    <div className="field">
      {label && <label htmlFor={selectId}>{label}</label>}
      <select
        id={selectId}
        className={`field__control ${error ? 'field__control--error' : ''}`}
        aria-invalid={error ? 'true' : undefined}
        aria-describedby={error ? errorId : undefined}
        {...rest}
      >
        {options.map((option) => (
          // `key` lets React tell list items apart when the list changes. Without it React
          // warns, and can reuse the wrong DOM node when options are reordered.
          <option key={option.value} value={option.value}>
            {option.label}
          </option>
        ))}
      </select>
      {hint && !error && <p className="field__hint">{hint}</p>}
      {error && <p className="field__error" id={errorId} role="alert">{error}</p>}
    </div>
  )
}

export function FileInput({ label, hint, error, id, ...rest }) {
  const generatedId = useId()
  const inputId = id || generatedId

  return (
    <div className="field">
      {label && <label htmlFor={inputId}>{label}</label>}
      <input id={inputId} type="file" className="field__file" {...rest} />
      {hint && !error && <p className="field__hint">{hint}</p>}
      {error && <p className="field__error" role="alert">{error}</p>}
    </div>
  )
}
