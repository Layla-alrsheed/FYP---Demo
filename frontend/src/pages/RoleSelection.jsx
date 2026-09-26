import { useState } from 'react'
import Button from '../components/ui/Button'
import { useAuth } from '../context/AuthContext'
import { api } from '../api/client'

export default function RoleSelection() {
  const { user, token, refreshUser, disconnect } = useAuth()
  const [selected, setSelected] = useState(null)
  const [submitting, setSubmitting] = useState(false)
  const [error, setError] = useState(null)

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

  async function submitRequest() {
    if (!selected) return
    setSubmitting(true)
    setError(null)
    try {
      await api.post('/auth/request-role/', { requested_role: selected }, token)
      await refreshUser()
    } catch (err) {
      setError(err.message || 'Could not send your request.')
      setSubmitting(false)
    }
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
              onClick={() => setSelected(role.value)}
              disabled={submitting}
            >
              <span className="role-selection__option-title">{role.title}</span>
              <span className="role-selection__option-description">{role.description}</span>
            </button>
          ))}
        </div>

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