import { useEffect, useState } from 'react'
import { api } from '../../api/client'
import { Card, DataRow, PageHeader } from '../../components/ui/Card'
import HashDisplay from '../../components/ui/HashDisplay'
import Modal from '../../components/ui/Modal'
import StatusBadge from '../../components/ui/StatusBadge'
import { EmptyState, ErrorMessage, LoadingState } from '../../components/ui/States'
import { useAuth } from '../../context/AuthContext'
import { formatDate } from '../../lib/format'

/**
 * HolderCredentials — the credentials this Holder has been issued.
 *
 * DESIGN DECISION
 *   Decision:    show credentials in a TABLE, with details in a dialog.
 *   Why:         users need to compare several credentials — same field, same column,
 *                scannable top to bottom. Issuer and status are what people scan for.
 *   Alternative: one large card per credential, with all details visible.
 *   Why not:     cards use far more vertical space and make comparison harder; and the
 *                hashes and CIDs are secondary information that would dominate the page if
 *                shown for every row at once.
 *
 * DATA
 *   GET /api/credentials/ — filtered by request.user on the server. The endpoint takes no
 *   holder parameter at all, so asking for someone else's credentials is not merely
 *   forbidden, it cannot be expressed.
 */
export default function HolderCredentials() {
  const { token } = useAuth()

  const [credentials, setCredentials] = useState([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState(null)

  // Which credential's details are open, if any.
  const [selected, setSelected] = useState(null)

  async function load() {
    setLoading(true)
    setError(null)

    try {
      const data = await api.get('/credentials/', token)
      setCredentials(data.credentials)
    } catch (caught) {
      setError(caught.message || 'Unable to load your credentials.')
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
        title="My Credentials"
        description="Credentials issued to you by authorized issuers."
      />

      <Card>
        {loading ? (
          <LoadingState message="Loading your credentials..." />
        ) : error ? (
          <ErrorMessage message={error} onRetry={load} />
        ) : credentials.length === 0 ? (
          <EmptyState
            title="No credentials yet"
            description="You have not received any credentials. An authorized issuer can issue one to your wallet address."
          />
        ) : (
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Credential</th>
                  <th>Issuer</th>
                  <th>Status</th>
                  <th>Issued</th>
                  <th><span className="visually-hidden">Actions</span></th>
                </tr>
              </thead>
              <tbody>
                {credentials.map((credential) => (
                  <tr key={credential.id}>
                    <td>{credential.credential_type}</td>
                    <td>
                      {credential.issuer_name || (
                        <HashDisplay value={credential.issuer_address} label="issuer address" chars={6} />
                      )}
                    </td>
                    <td><StatusBadge status={credential.status.toLowerCase()} /></td>
                    <td>{formatDate(credential.issued_at)}</td>
                    <td>
                      <button
                        type="button"
                        className="hash__copy"
                        onClick={() => setSelected(credential)}
                      >
                        View details
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>

      {/* Details in a dialog: the cryptographic values are real and worth showing, but they
          are secondary. Putting them in every table row would turn the list into a wall of
          hashes and make comparison impossible. */}
      <Modal
        open={Boolean(selected)}
        title={selected?.credential_type || 'Credential'}
        onClose={() => setSelected(null)}
      >
        {selected && (
          <>
            <DataRow label="Status">
              <StatusBadge status={selected.status.toLowerCase()} />
            </DataRow>
            <DataRow label="Issuer">
              <HashDisplay value={selected.issuer_address} label="issuer address" />
            </DataRow>
            <DataRow label="Issued">{formatDate(selected.issued_at)}</DataRow>

            {Object.entries(selected.credential_data || {}).map(([key, value]) => (
              // Turn "student_number" into "Student number" for display.
              <DataRow key={key} label={key.replace(/_/g, ' ').replace(/^./, (c) => c.toUpperCase())}>
                {String(value)}
              </DataRow>
            ))}

            <DataRow label="Credential hash">
              <HashDisplay value={selected.credential_hash} label="credential hash" chars={8} />
            </DataRow>
            <DataRow label="IPFS CID">
              <HashDisplay value={selected.ipfs_cid} label="IPFS CID" chars={8} />
            </DataRow>
            <DataRow label="Transaction">
              <HashDisplay value={selected.blockchain_tx_hash} label="transaction hash" chars={8} />
            </DataRow>
          </>
        )}
      </Modal>
    </>
  )
}
