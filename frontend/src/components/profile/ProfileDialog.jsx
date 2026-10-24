import { useEffect, useState } from 'react'
import { api } from '../../api/client'
import Button from '../ui/Button'
import { Input, Select } from '../ui/Field'
import { lettersOnly, validateName } from '../../lib/validation'
import { useAuth } from '../../context/AuthContext'
import './ProfileDialog.css'

/**
 * ProfileDialog — "tell us who you are", asked once after a role is assigned.
 *
 * WHY DOES THIS SCREEN EXIST?
 *   Assigning a role answers "what may this wallet do". It does not answer "who is it".
 *   Until somebody says, every screen in the system can only show 0x71a3...9a92 — which is
 *   unreadable, and useless to a Verifier being asked to trust the issuer of a credential.
 *   So the first time a user arrives with a role, this dialog asks for a name and does not
 *   let them past until it has one.
 *
 * WHY DO THE QUESTIONS CHANGE PER ROLE?
 *   Because the three roles are different KINDS of thing:
 *
 *       Holder     a person       first name + last name
 *       Issuer     an institution institution name + University
 *       Verifier   an institution institution name + Government or Company
 *
 *   Asking a ministry for its "last name" would be nonsense, so the form is built from the
 *   role rather than showing every field and hoping the user picks the right ones.
 *
 * WHY IS THE INSTITUTION TYPE A DROPDOWN AND NOT A TEXT BOX?
 *   Because it is a fixed choice, and free text would give us "Gov", "gov.",
 *   "Government of..." — three spellings of one thing, which no screen could then label
 *   consistently. The same values exist as a TextChoices on the Django model, and the
 *   per-role lists are enforced again in accounts/serializers.py.
 *
 * TWO MODES
 *   mode="setup"  the first-time dialog. It has NO cancel and NO Escape: closing it would
 *                 drop the user onto pages that cannot name them, which is the state this
 *                 dialog exists to remove.
 *   mode="edit"   the same form reopened later from the Profile page, with a Cancel button.
 *                 It is the same component because the fields and the validation are
 *                 identical — a second copy would be a second place for them to drift.
 *
 * WHERE IS THIS ENFORCED?
 *   The dialog is the enforcement the USER sees. The rules are checked again in Django, in
 *   accounts/serializers.py, because anything running in the browser can be edited by
 *   whoever is using it. Same principle as RequireAuth in App.jsx versus the JWT check on
 *   the server: the frontend is convenience, the backend is security.
 */

// The empty option is first and selected by default so the user must make a real choice.
// Pre-selecting a type would silently record an answer nobody gave.
// An Issuer is always a university; a Verifier is a government body or a company.
const ORGANIZATION_TYPES = {
  ISSUER: [
    { value: '', label: 'Select...' },
    { value: 'UNIVERSITY', label: 'University' },
  ],
  VERIFIER: [
    { value: '', label: 'Select...' },
    { value: 'GOVERNMENT', label: 'Government' },
    { value: 'COMPANY', label: 'Company' },
  ],
}

const ORGANIZATION_HINTS = {
  ISSUER: 'Letters only. For example: King Abdulaziz University.',
  VERIFIER: 'Letters only. For example: Ministry of Health, or Acme Bank.',
}

export default function ProfileDialog({ mode = 'setup', onClose }) {
  const { user, token, updateUser } = useAuth()

  const isSetup = mode === 'setup'
  const isHolder = user?.role === 'HOLDER'

  // The form starts from whatever the server already has, so re-opening it to fix a typo
  // shows the current values rather than empty boxes.
  const [firstName, setFirstName] = useState(user?.first_name || '')
  const [lastName, setLastName] = useState(user?.last_name || '')
  const [organizationName, setOrganizationName] = useState(user?.organization_name || '')
  // A stored type that is no longer valid for this role (e.g. an issuer saved as
  // "Government" before issuers became universities only) starts empty, so it must be re-picked.
  const typeOptions = ORGANIZATION_TYPES[user?.role] || ORGANIZATION_TYPES.VERIFIER
  const [organizationType, setOrganizationType] = useState(
    typeOptions.some((option) => option.value === user?.organization_type) ? user.organization_type : ''
  )

  const [saving, setSaving] = useState(false)
  // Field-level messages, keyed by field name, exactly as Django returns them.
  const [errors, setErrors] = useState({})
  // A single message for a failure that belongs to no particular field (the server is down).
  const [formError, setFormError] = useState(null)

  /**
   * Escape closes the dialog — but only in edit mode.
   *
   * ACCESSIBILITY normally requires Escape to close any dialog, so that a keyboard user is
   * never trapped. The setup dialog is the deliberate exception: it is not an interruption
   * to something else, it IS the task, and there is nothing behind it to return to.
   */
  useEffect(() => {
    if (isSetup) return

    function handleKeyDown(event) {
      if (event.key === 'Escape') onClose?.()
    }

    document.addEventListener('keydown', handleKeyDown)
    return () => document.removeEventListener('keydown', handleKeyDown)
  }, [isSetup, onClose])

  /**
   * Check the form before sending it.
   *
   * WHY CHECK HERE WHEN THE SERVER CHECKS TOO?
   *   Speed and clarity. Telling the user "enter your first name" instantly is much better
   *   than a round trip. The server check is what actually protects the data.
   */
  function validate() {
    const found = {}

    if (isHolder) {
      const first = validateName(firstName, 'Enter your first name.', 'First name')
      const last = validateName(lastName, 'Enter your last name.', 'Last name')
      if (first) found.first_name = first
      if (last) found.last_name = last
    } else {
      const org = validateName(organizationName, 'Enter the name of your institution.', 'Institution name')
      if (org) found.organization_name = org
      if (!organizationType) {
        found.organization_type = user?.role === 'ISSUER' ? 'Choose University.' : 'Choose Government or Company.'
      }
    }

    return found
  }

  async function handleSubmit(event) {
    // A <form> would otherwise reload the whole page, throwing away the React app.
    event.preventDefault()

    setFormError(null)

    const found = validate()
    setErrors(found)
    if (Object.keys(found).length > 0) return

    setSaving(true)

    try {
      // Only the fields that belong to this role are sent. The server blanks the others
      // anyway, but sending them would suggest they mean something here.
      const body = isHolder
        ? { first_name: firstName.trim(), last_name: lastName.trim() }
        : {
            organization_name: organizationName.trim(),
            organization_type: organizationType,
          }

      const updated = await api.put('/auth/profile/', body, token)

      // The server replies with the full user object, including profile_completed: true.
      // Writing it into the auth context is what makes this dialog disappear — no reload,
      // and no second request to find out what changed.
      updateUser(updated)

      onClose?.()
    } catch (error) {
      // Django returns { message, errors: { field: "..." } } for a rejected form, and the
      // API client keeps that whole body on `detail`. Showing each message under the box it
      // belongs to keeps the two validation layers looking like one.
      if (error?.detail?.errors) {
        const serverErrors = {}
        for (const [field, message] of Object.entries(error.detail.errors)) {
          // DRF sends a list of messages per field; the first is enough on a form this small.
          serverErrors[field] = Array.isArray(message) ? message[0] : String(message)
        }
        setErrors(serverErrors)
      } else {
        setFormError(error?.message || 'Your details could not be saved. Please try again.')
      }
    } finally {
      // `finally` guarantees the button stops spinning even if the request failed.
      setSaving(false)
    }
  }

  const title = isSetup
    ? 'Complete your profile'
    : isHolder
      ? 'Edit your name'
      : 'Edit your institution'

  return (
    <div className="profile-dialog__overlay">
      <div
        className="profile-dialog"
        role="dialog"
        aria-modal="true"
        aria-labelledby="profile-dialog-title"
      >
        <header className="profile-dialog__header">
          <h2 id="profile-dialog-title" className="profile-dialog__title">{title}</h2>
          {isSetup && (
            <p className="profile-dialog__intro">
              {isHolder
                ? 'Your role has been approved. Please tell us your name so it can be shown '
                  + 'instead of your wallet address.'
                : 'Your role has been approved. Please tell us which institution this wallet '
                  + 'belongs to, so holders and verifiers can recognise it.'}
            </p>
          )}
        </header>

        <form className="profile-dialog__form" onSubmit={handleSubmit} noValidate>
          {isHolder ? (
            <>
              <Input
                label="First name"
                value={firstName}
                onChange={(event) => setFirstName(lettersOnly(event.target.value))}
                hint="Letters only."
                error={errors.first_name}
                maxLength={50}
                autoFocus
              />
              <Input
                label="Last name"
                value={lastName}
                onChange={(event) => setLastName(lettersOnly(event.target.value))}
                hint="Letters only."
                error={errors.last_name}
                maxLength={50}
              />
            </>
          ) : (
            <>
              <Input
                label="Institution name"
                hint={ORGANIZATION_HINTS[user?.role] || ORGANIZATION_HINTS.VERIFIER}
                value={organizationName}
                onChange={(event) => setOrganizationName(lettersOnly(event.target.value))}
                error={errors.organization_name}
                maxLength={100}
                autoFocus
              />
              <Select
                label="Institution type"
                options={typeOptions}
                value={organizationType}
                onChange={(event) => setOrganizationType(event.target.value)}
                error={errors.organization_type}
              />
            </>
          )}

          {/* The wallet this profile is attached to. Shown because the user may hold several
              accounts, and they must be able to see which one they are naming. */}
          <p className="profile-dialog__wallet">
            Wallet <code className="mono">{user?.short_address}</code>
            {' · '}
            {user?.role}
          </p>

          {formError && (
            <p className="profile-dialog__error" role="alert">{formError}</p>
          )}

          <div className="profile-dialog__actions">
            {/* No Cancel in setup mode: there is nowhere useful to cancel to. */}
            {!isSetup && (
              <Button variant="secondary" onClick={onClose} disabled={saving}>
                Cancel
              </Button>
            )}
            <Button type="submit" variant="primary" loading={saving}>
              {saving ? 'Saving...' : 'Save'}
            </Button>
          </div>
        </form>
      </div>
    </div>
  )
}
