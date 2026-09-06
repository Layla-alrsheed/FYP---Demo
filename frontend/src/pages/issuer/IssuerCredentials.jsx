import { useEffect, useState } from 'react'
import { api } from '../../api/client'
import { Card, PageHeader } from '../../components/ui/Card'
import HashDisplay from '../../components/ui/HashDisplay'
import StatusBadge from '../../components/ui/StatusBadge'
import { EmptyState, ErrorMessage, LoadingState } from '../../components/ui/States'
import { useAuth } from '../../context/AuthContext'
import { formatDate } from '../../lib/format'

/**
 * IssuerCredentials — everything this issuer has issued.
 *
 * WHY DOES AN ISSUER NEED THIS?
 *   Accountability. A university that issues student credentials must be able to answer
 *   "did we issue this, and when?". Because every row carries a transaction hash, the list
 *   doubles as a set of pointers to the on-chain proof.
 *
 * DATA
 *   GET /api/credentials/issued/  — filtered by the signed-in issuer on the server, so this
 *   can only ever show their own work.
 */
export default function IssuerCredentials() {
  const { token } = useAuth()

  const [credentials, setCredentials] = useState([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState(null)

  async function load() {
    setLoading(true)
    setError(null)

    try {
      const data = await api.get('/credentials/issued/', token)
      setCredentials(data.credentials)
    } catch (caught) {
      setError(caught.message || 'Unable to load issued credentials.')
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
        title="Issued Credentials"
        description="Credentials you have issued and anchored to the blockchain."
      />

      <Card>
        {loading ? (
          <LoadingState message="Loading credentials..." />
        ) : error ? (
          <ErrorMessage message={error} onRetry={load} />
        ) : credentials.length === 0 ? (
          <EmptyState
            title="No credentials issued"
            description="Credentials you issue will be listed here with their blockchain transaction."
          />
        ) : (
          // The wrapper lets a wide table scroll inside its own box, so the page itself
          // never scrolls sideways on a phone.
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Credential</th>
                  <th>Holder</th>
                  <th>Status</th>
                  <th>Issued</th>
                  <th>Transaction</th>
                </tr>
              </thead>
              <tbody>
                {credentials.map((credential) => (
                  <tr key={credential.id}>
                    <td>{credential.credential_type}</td>
                    <td>
                      {/* Name above address, not instead of it. The name is easier to read;
                          the address is what the blockchain actually recorded, so both are
                          shown. `holder_name` is blank until that holder completes their
                          profile, and then only the address appears. */}
                      {credential.holder_name && (
                        <div className="cell-name">{credential.holder_name}</div>
                      )}
                      <HashDisplay value={credential.holder_address} label="holder address" chars={6} />
                    </td>
                    <td><StatusBadge status={credential.status.toLowerCase()} /></td>
                    <td>{formatDate(credential.issued_at)}</td>
                    <td>
                      <HashDisplay
                        value={credential.blockchain_tx_hash}
                        label="transaction hash"
                        chars={6}
                      />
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
