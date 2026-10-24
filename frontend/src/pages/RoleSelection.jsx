import { useState } from 'react'
import Button from '../components/ui/Button'
import { Input, Select } from '../components/ui/Field'
import { useAuth } from '../context/AuthContext'
import { api } from '../api/client'
import { lettersOnly, validateName } from '../lib/validation'

// An Issuer is always a university; a Verifier is a government body or a company.
// The same rule is enforced in Django (ORGANIZATION_TYPES_FOR_ROLE in accounts/serializers.py).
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

export default function RoleSelection() {
  const { user, token, refreshUser, disconnect } = useAuth()
  const [selected, setSelected] = useState(null)
  const [submitting, setSubmitting] = useState(false)
  const [error, setError] = useState(null)

  // Name is sent with the role request so the admin can see it.
  const [firstName, setFirstName] = useState('')
  const [lastName, setLastName] = useState('')
  const [organizationName, setOrganizationName] = useState('')
  const [organizationType, setOrganizationType] = useState('')
  const [fieldErrors, setFieldErrors] = useState({})

  const isHolder = selected === 'HOLDER'

  const roles = [
    {
      value: 'HOLDER',
      title: 'Holder',
      description: 'Own an identity. Register your documents, hold credentials, and decide who may verify them.',
    },
    {
      value: 'ISSUER',
      title: 'Issuer',
      description: 'Issue credentials. An organization that signs credentials for holders.',
    },
    {
      value: 'VERIFIER',
      title: 'Verifier',
      description: 'Verify identities. An organization that checks a holder\'s credential.',
    },
  ]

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
        found.organization_type = selected === 'ISSUER' ? 'Choose University.' : 'Choose Government or Company.'
      }
    }
    return found
  }

  async function submitRequest(event) {
    event?.preventDefault()
    if (!selected) return

    setError(null)
    const found = validate()
    setFieldErrors(found)
    if (Object.keys(found).length > 0) return

    setSubmitting(true)

    const body = isHolder
      ? { requested_role: selected, first_name: firstName.trim(), last_name: lastName.trim() }
      : {
          requested_role: selected,
          organization_name: organizationName.trim(),
          organization_type: organizationType,
        }

    try {
      await api.post('/auth/request-role/', body, token)
      await refreshUser()
    } catch (err) {
      if (err?.detail?.errors) {
        const serverErrors = {}
        for (const [field, message] of Object.entries(err.detail.errors)) {
          serverErrors[field] = Array.isArray(message) ? message[0] : String(message)
        }
        setFieldErrors(serverErrors)
      }
      setError(err.message || 'Could not send your request.')
      setSubmitting(false)
    }
  }

  function chooseRole(value) {
    setSelected(value)
    // Issuer and Verifier have different type lists, so a choice made for one is not valid
    // for the other.
    setOrganizationType('')
    setFieldErrors({})
    setError(null)
  }

  return (
    <div className="role-selection">
      <div className="role-selection__card">
        <h1>Choose your role</h1>

        <p className="text-secondary">
          Tell us what you are using this system as. An administrator will review your request.
        </p>

        <p className="text-secondary mono text-sm">{user?.wallet_address}</p>

        <div className="role-selection__options">
          {roles.map((role) => (
            <button
              key={role.value}
              type="button"
              className={
                'role-selection__option' +
                (selected === role.value ? ' role-selection__option--selected' : '')
              }
              onClick={() => chooseRole(role.value)}
              disabled={submitting}
            >
              <span className="role-selection__option-title">{role.title}</span>
              <span className="role-selection__option-description">{role.description}</span>
            </button>
          ))}
        </div>

        {selected && (
          <form className="role-selection__details" onSubmit={submitRequest} noValidate>
            {isHolder ? (
              <>
                <Input
                  label="First name"
                  value={firstName}
                  onChange={(event) => setFirstName(lettersOnly(event.target.value))}
                  hint="Letters only."
                  autoComplete="given-name"
                  error={fieldErrors.first_name}
                  maxLength={50}
                  disabled={submitting}
                />
                <Input
                  label="Last name"
                  value={lastName}
                  onChange={(event) => setLastName(lettersOnly(event.target.value))}
                  hint="Letters only."
                  autoComplete="family-name"
                  error={fieldErrors.last_name}
                  maxLength={50}
                  disabled={submitting}
                />
              </>
            ) : (
              <>
                <Input
                  label="Institution name"
                  hint={ORGANIZATION_HINTS[selected]}
                  value={organizationName}
                  onChange={(event) => setOrganizationName(lettersOnly(event.target.value))}
                  error={fieldErrors.organization_name}
                  maxLength={100}
                  disabled={submitting}
                />
                <Select
                  label="Institution type"
                  options={ORGANIZATION_TYPES[selected]}
                  value={organizationType}
                  onChange={(event) => setOrganizationType(event.target.value)}
                  error={fieldErrors.organization_type}
                  disabled={submitting}
                />
              </>
            )}
            <button type="submit" hidden aria-hidden="true" tabIndex={-1} />
          </form>
        )}

        {error && <p className="role-selection__error">{error}</p>}

        <div className="role-selection__actions">
          <Button onClick={submitRequest} disabled={!selected || submitting}>
            {submitting ? 'Sending…' : 'Send request'}
          </Button>
          <Button variant="secondary" onClick={disconnect} disabled={submitting}>
            Disconnect
          </Button>
        </div>
      </div>
    </div>
  )
}