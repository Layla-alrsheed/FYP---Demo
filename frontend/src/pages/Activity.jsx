import { useEffect, useState } from 'react'
import { api } from '../api/client'
import { Card, PageHeader } from '../components/ui/Card'
import HashDisplay from '../components/ui/HashDisplay'
import { EmptyState, ErrorMessage, LoadingState } from '../components/ui/States'
import { useAuth } from '../context/AuthContext'
import { formatDateTime } from '../lib/format'

/**
 * Activity — the audit log, shared by all three roles.
 *
 * WHY DOES THE FYP REQUIRE THIS PAGE?
 *   Chapter 1 of the thesis criticises centralized identity systems because individuals
 *   "have no reliable mechanism to audit who has accessed their data". This page is the
 *   project's answer, and the important half is not the actions the user took — it is the
 *   ones taken ABOUT them.
 *
 *   A holder sees every verification attempt made against their identity: who looked, when,
 *   and what the answer was. That is the mechanism the thesis says is missing elsewhere.
 *
 * WHY ONE COMPONENT FOR ALL THREE ROLES?
 *   The table is identical; only the rows differ, and Django already filters those by
 *   whoever is asking. Building three near-identical components would be duplication with no
 *   benefit — and the UI brief warns against creating components for their own sake.
 *
 * DATA
 *   GET /api/verification/activity/ — entries where the user is the actor OR the target.
 *   The endpoint takes no parameter naming whose log to read, so asking for someone else's
 *   cannot be expressed.
 */

// A short label per action. Paired with the description, so the row is readable at a glance
// without relying on the sentence alone.
const ACTION_LABEL = {
  IDENTITY_REGISTERED: 'Registration',
  CREDENTIAL_ISSUED: 'Credential',
  ACCESS_GRANTED: 'Access granted',
  ACCESS_REVOKED: 'Access revoked',
  VERIFICATION_ATTEMPTED: 'Verification',
}

export default function Activity() {
  const { token } = useAuth()

  const [activity, setActivity] = useState([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState(null)

  async function load() {
    setLoading(true)
    setError(null)

    try {
      const data = await api.get('/verification/activity/', token)
      setActivity(data.activity)
    } catch (caught) {
      setError(caught.message || 'Unable to load your activity.')
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    load()
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [token])

  return (
    <>
      <PageHeader
        title="Activity"
        description="A record of the actions associated with your account, including anyone who has verified your credentials."
      />

      <Card>
        {loading ? (
          <LoadingState message="Loading your activity..." />
        ) : error ? (
          <ErrorMessage message={error} onRetry={load} />
        ) : activity.length === 0 ? (
          <EmptyState
            title="No activity yet"
            description="Actions such as identity registration, credential issuance, access changes and verifications will be recorded here."
          />
        ) : (
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Date</th>
                  <th>Action</th>
                  <th>Details</th>
                  <th>Transaction</th>
                </tr>
              </thead>
              <tbody>
                {activity.map((entry) => (
                  <tr key={entry.id}>
                    <td style={{ whiteSpace: 'nowrap' }}>{formatDateTime(entry.created_at)}</td>
                    <td>{ACTION_LABEL[entry.action] || entry.action}</td>
                    <td>{entry.description}</td>
                    <td>
                      {/* A verification is read-only, so it has no transaction. Showing an
                          em dash is more honest than an empty cell or a blank hash. */}
                      {entry.transaction_hash ? (
                        <HashDisplay
                          value={entry.transaction_hash}
                          label="transaction hash"
                          chars={6}
                        />
                      ) : (
                        <span className="text-secondary">—</span>
                      )}
                    </td>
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
