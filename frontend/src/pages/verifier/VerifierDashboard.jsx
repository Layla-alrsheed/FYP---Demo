import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { api } from '../../api/client'
import { Card, PageHeader, StatTile } from '../../components/ui/Card'
import HashDisplay from '../../components/ui/HashDisplay'
import StatusBadge from '../../components/ui/StatusBadge'
import RecentActivity from '../../components/ui/RecentActivity'
import { EmptyState, ErrorMessage, LoadingState } from '../../components/ui/States'
import { useAuth } from '../../context/AuthContext'
import { formatDateTime } from '../../lib/format'

/**
 * VerifierDashboard — the verifier's overview.
 *
 * THE DESIGN PRIORITY
 *   A verifier has exactly one job: check whether a credential is genuine. The UI brief says
 *   not to make them navigate through unnecessary pages, so "Verify Credentials" is the
 *   primary action at the top and one click away.
 *
 * DATA
 *   GET /api/verification/history/  counts and recent results
 *   GET /api/verification/holders/  how many holders have granted access
 *
 * Both numbers are real: they come from the same queries the pages below use. The UI brief
 * forbids inventing statistics to fill a dashboard.
 */

const RESULT_BADGE = {
  VERIFIED: { status: 'verified', label: 'Verified' },
  NOT_VERIFIED: { status: 'not_verified', label: 'Not verified' },
  ACCESS_DENIED: { status: 'denied', label: 'Access denied' },
  CREDENTIAL_INVALID: { status: 'failed', label: 'Invalid' },
  CREDENTIAL_REVOKED: { status: 'revoked', label: 'Revoked' },
}

export default function VerifierDashboard() {
  const { token } = useAuth()

  const [history, setHistory] = useState(null)
  const [holderCount, setHolderCount] = useState(0)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState(null)

  async function load() {
    setLoading(true)
    setError(null)

    try {
      const [historyData, holderData] = await Promise.all([
        api.get('/verification/history/', token),
        api.get('/verification/holders/', token),
      ])
      setHistory(historyData)
      setHolderCount(holderData.holders.length)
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
        <PageHeader title="Verifier Dashboard" />
        <Card><LoadingState message="Loading your dashboard..." /></Card>
      </>
    )
  }

  if (error) {
    return (
      <>
        <PageHeader title="Verifier Dashboard" />
        <Card><ErrorMessage message={error} onRetry={load} /></Card>
      </>
    )
  }

  const recent = history.verifications.slice(0, 5)

  return (
    <>
      <PageHeader
        title="Verifier Dashboard"
        description="Verify the credentials of holders who have granted you access."
        action={<Link to="/verifier/verify" className="btn btn--primary">Verify Credentials</Link>}
      />

      <div className="stat-grid">
        <StatTile
          label="Holders you can verify"
          value={holderCount}
          hint={holderCount === 0 ? 'No holder has granted you access yet.' : undefined}
        />
        <StatTile label="Verifications performed" value={history.total} />
        <StatTile label="Successful" value={history.verified_count} />
      </div>

      <div style={{ marginBottom: 'var(--space-4)' }}>
        <RecentActivity activityPath="/verifier/activity" />
      </div>

      <Card
        title="Recent verifications"
        action={<Link to="/verifier/history" className="text-sm">View all</Link>}
      >
        {recent.length === 0 ? (
          <EmptyState
            title="No verifications yet"
            description="Verification results will appear here once you verify a holder."
          />
        ) : (
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Holder</th>
                  <th>Credential</th>
                  <th>Result</th>
                  <th>Verified at</th>
                </tr>
              </thead>
              <tbody>
                {recent.map((record) => {
                  const badge = RESULT_BADGE[record.result] || RESULT_BADGE.NOT_VERIFIED
                  return (
                    <tr key={record.id}>
                      <td>
                        <HashDisplay value={record.holder_address} label="holder address" chars={6} />
                      </td>
                      <td>{record.credential_type || '—'}</td>
                      <td><StatusBadge status={badge.status} label={badge.label} /></td>
                      <td>{formatDateTime(record.created_at)}</td>
                    </tr>
                  )
                })}
              </tbody>
            </table>
          </div>
        )}
      </Card>
    </>
  )
}