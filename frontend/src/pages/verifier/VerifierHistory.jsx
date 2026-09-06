import { useEffect, useState } from 'react'
import { api } from '../../api/client'
import { Card, PageHeader } from '../../components/ui/Card'
import HashDisplay from '../../components/ui/HashDisplay'
import StatusBadge from '../../components/ui/StatusBadge'
import { EmptyState, ErrorMessage, LoadingState } from '../../components/ui/States'
import { useAuth } from '../../context/AuthContext'
import { formatDateTime } from '../../lib/format'

/**
 * VerifierHistory — every verification this verifier has performed.
 *
 * WHY ARE FAILURES LISTED ALONGSIDE SUCCESSES?
 *   Because a rejected verification is evidence too. "This document did not match its
 *   blockchain hash, on this date" is exactly what a verifier might need to produce later.
 *   A history that showed only successes would be advertising, not a record.
 *
 * DATA
 *   GET /api/verification/history/ — filtered by request.user on the server, so a verifier
 *   can only ever see their own.
 */

// Maps each outcome to the StatusBadge vocabulary. Every badge shows a symbol and a word as
// well as a colour, so the result is never conveyed by colour alone.
const RESULT_BADGE = {
  VERIFIED: { status: 'verified', label: 'Verified' },
  NOT_VERIFIED: { status: 'not_verified', label: 'Not verified' },
  ACCESS_DENIED: { status: 'denied', label: 'Access denied' },
  CREDENTIAL_INVALID: { status: 'failed', label: 'Invalid' },
  CREDENTIAL_REVOKED: { status: 'revoked', label: 'Revoked' },
}

export default function VerifierHistory() {
  const { token } = useAuth()

  const [verifications, setVerifications] = useState([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState(null)

  async function load() {
    setLoading(true)
    setError(null)

    try {
      const data = await api.get('/verification/history/', token)
      setVerifications(data.verifications)
    } catch (caught) {
      setError(caught.message || 'Unable to load your verification history.')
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
        title="Verification History"
        description="Verifications you have performed and their results."
      />

      <Card>
        {loading ? (
          <LoadingState message="Loading history..." />
        ) : error ? (
          <ErrorMessage message={error} onRetry={load} />
        ) : verifications.length === 0 ? (
          <EmptyState
            title="No verifications yet"
            description="Once you verify a holder, the result will be recorded here."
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
                {verifications.map((record) => {
                  const badge = RESULT_BADGE[record.result] || RESULT_BADGE.NOT_VERIFIED
                  return (
                    <tr key={record.id}>
                      <td>
                        {record.holder_name && (
                          <div className="cell-name">{record.holder_name}</div>
                        )}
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
