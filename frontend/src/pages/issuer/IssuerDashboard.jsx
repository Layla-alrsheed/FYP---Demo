import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { api } from '../../api/client'
import { Card, PageHeader, StatTile } from '../../components/ui/Card'
import HashDisplay from '../../components/ui/HashDisplay'
import StatusBadge from '../../components/ui/StatusBadge'
import RecentActivity from '../../components/ui/RecentActivity'
import { EmptyState, ErrorMessage, LoadingState } from '../../components/ui/States'
import { useAuth } from '../../context/AuthContext'
import { formatDate } from '../../lib/format'

/**
 * IssuerDashboard — the issuer's overview.
 *
 * WHY IS IT DIFFERENT FROM THE HOLDER DASHBOARD?
 *   An issuer has a different job. A Holder asks "what is the state of my identity?"; an
 *   Issuer asks "who can I issue to, and what have I issued?". Reusing the Holder layout
 *   would show numbers that mean nothing to them.
 *
 * THE TWO NUMBERS ARE REAL
 *   Both come from the same server query that fills the tables below — the count of
 *   registered holders and the count of credentials this issuer has issued. The UI brief
 *   forbids padding a dashboard with invented statistics or charts, so there are only two.
 */
export default function IssuerDashboard() {
  const { token } = useAuth()

  const [data, setData] = useState(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState(null)

  async function load() {
    setLoading(true)
    setError(null)

    try {
      setData(await api.get('/credentials/issued/', token))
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
        <PageHeader title="Issuer Dashboard" />
        <Card><LoadingState message="Loading your dashboard..." /></Card>
      </>
    )
  }

  if (error) {
    return (
      <>
        <PageHeader title="Issuer Dashboard" />
        <Card><ErrorMessage message={error} onRetry={load} /></Card>
      </>
    )
  }

  // Only the five most recent, because a dashboard is a summary — the full list has its own
  // page, linked from the card header.
  const recent = data.credentials.slice(0, 5)

  return (
    <>
      <PageHeader
        title="Issuer Dashboard"
        description="Issue and manage credentials for registered holders."
        action={<Link to="/issuer/issue" className="btn btn--primary">Issue Credential</Link>}
      />

      <div className="stat-grid">
        <StatTile label="Registered holders" value={data.holder_count} />
        <StatTile label="Credentials issued" value={data.issued_count} />
      </div>

      <div style={{ marginBottom: 'var(--space-4)' }}>
        <RecentActivity activityPath="/issuer/activity" />
      </div>

      <Card
        title="Recent credentials"
        action={<Link to="/issuer/credentials" className="text-sm">View all</Link>}
      >
        {recent.length === 0 ? (
          <EmptyState
            title="No credentials issued"
            description="Credentials you issue will appear here."
          />
        ) : (
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Credential</th>
                  <th>Holder</th>
                  <th>Status</th>
                  <th>Issued</th>
                </tr>
              </thead>
              <tbody>
                {recent.map((credential) => (
                  <tr key={credential.id}>
                    <td>{credential.credential_type}</td>
                    <td>
                      <HashDisplay value={credential.holder_address} label="holder address" chars={6} />
                    </td>
                    <td><StatusBadge status={credential.status.toLowerCase()} /></td>
                    <td>{formatDate(credential.issued_at)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>
    </>
  )
}
