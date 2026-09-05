import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { api } from '../../api/client'
import { Card, PageHeader, StatTile } from '../../components/ui/Card'
import StatusBadge from '../../components/ui/StatusBadge'
import { EmptyState, ErrorMessage, LoadingState } from '../../components/ui/States'
import { useAuth } from '../../context/AuthContext'

/**
 * HolderDashboard — a summary of the Holder's identity, credentials and access grants.
 *
 * WHAT DATA DOES IT USE?
 *       GET /api/identities/me/     identity status            (Phase 7 — live now)
 *       GET /api/credentials/       credential count           (Phase 8)
 *       GET /api/credentials/access/  active grants            (Phase 9)
 *
 * THE RULE THIS PAGE FOLLOWS
 *   Every number shown comes from real system data. The UI brief forbids inventing
 *   statistics or adding charts to make a dashboard look busy. The credential and access
 *   tiles are therefore ABSENT until Phases 8 and 9 provide them — showing "0" for something
 *   we cannot yet count would be presenting a guess as a fact.
 */
export default function HolderDashboard() {
  const { token } = useAuth()

  const [identity, setIdentity] = useState(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState(null)

  async function load() {
    setLoading(true)
    setError(null)

    try {
      const data = await api.get('/identities/me/', token)
      setIdentity(data.identity)
    } catch (caught) {
      setError(caught.message || 'Unable to load your dashboard.')
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    load()
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [token])

  if (loading) {
    return (
      <>
        <PageHeader title="Dashboard" />
        <Card><LoadingState message="Loading your dashboard..." /></Card>
      </>
    )
  }

  if (error) {
    return (
      <>
        <PageHeader title="Dashboard" />
        <Card><ErrorMessage message={error} onRetry={load} /></Card>
      </>
    )
  }

  const registered = Boolean(identity)

  return (
    <>
      <PageHeader
        title="Dashboard"
        description="An overview of your identity, credentials and access permissions."
      />

      <div className="stat-grid">
        <div className="stat-tile">
          <span className="stat-tile__label">Identity status</span>
          <span style={{ marginTop: 'var(--space-1)' }}>
            <StatusBadge
              status={registered ? 'verified' : 'unregistered'}
              label={registered ? 'Registered' : 'Not registered'}
            />
          </span>
          <span className="stat-tile__hint">
            {registered
              ? 'Your identity is anchored to the blockchain.'
              : 'Register your identity to anchor it to the blockchain.'}
          </span>
        </div>

        {registered && (
          <StatTile
            label="Document"
            value={identity.document_type || 'Document'}
            hint={`Registered ${new Date(identity.created_at).toLocaleDateString('en-GB', {
              day: '2-digit', month: 'short', year: 'numeric',
            })}`}
          />
        )}
      </div>

      {!registered && (
        <Card title="Get started">
          <EmptyState
            title="Register your identity"
            description="Upload an identity document to anchor it to the blockchain. Only its fingerprint is stored on-chain — your personal data stays off it."
            action={<Link to="/holder/identity" className="btn btn--primary">Register Identity</Link>}
          />
        </Card>
      )}

      {registered && (
        <Card title="Recent activity">
          {/* Wired to GET /api/verification/activity/ in Phase 12. Until then this is an
              honest empty state rather than invented rows. */}
          <EmptyState
            title="No activity yet"
            description="Credentials you receive and access you grant will appear here."
          />
        </Card>
      )}
    </>
  )
}
