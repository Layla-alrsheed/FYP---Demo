import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { api } from '../../api/client'
import { Card, PageHeader } from '../../components/ui/Card'
import HashDisplay from '../../components/ui/HashDisplay'
import { EmptyState, ErrorMessage, LoadingState } from '../../components/ui/States'
import { useAuth } from '../../context/AuthContext'

/**
 * IssuerHolders — the registered holders this issuer can issue to.
 *
 * WHAT "REGISTERED" MEANS HERE
 *   Only holders who have completed Flow A appear. Someone with no identity has no document
 *   anchored on-chain for a credential to attach to, and the contract would reject the
 *   issuance anyway.
 *
 * WHAT THIS PAGE DELIBERATELY DOES NOT SHOW
 *   Only wallet addresses and optional display names. Not their document hash, not their
 *   CID, not their other credentials. An issuer needs to know WHO they can issue to and
 *   nothing more — the server enforces this by returning only those fields.
 */
export default function IssuerHolders() {
  const { token } = useAuth()

  const [holders, setHolders] = useState([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState(null)

  async function load() {
    setLoading(true)
    setError(null)

    try {
      const data = await api.get('/credentials/holders/', token)
      setHolders(data.holders)
    } catch (caught) {
      setError(caught.message || 'Unable to load holders.')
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
        title="Holders"
        description="Registered holders you can issue credentials to."
        action={<Link to="/issuer/issue" className="btn btn--primary">Issue Credential</Link>}
      />

      <Card>
        {loading ? (
          <LoadingState message="Loading holders..." />
        ) : error ? (
          <ErrorMessage message={error} onRetry={load} />
        ) : holders.length === 0 ? (
          <EmptyState
            title="No registered holders"
            description="Holders appear here once they have registered their identity on the blockchain."
          />
        ) : (
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Holder</th>
                  <th>Wallet address</th>
                  <th><span className="visually-hidden">Actions</span></th>
                </tr>
              </thead>
              <tbody>
                {holders.map((holder) => (
                  <tr key={holder.wallet_address}>
                    <td>{holder.display_name || '—'}</td>
                    <td>
                      <HashDisplay value={holder.wallet_address} label="wallet address" />
                    </td>
                    <td>
                      <Link to="/issuer/issue">Issue credential</Link>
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
