import { Card, PageHeader } from '../../components/ui/Card'
import { EmptyState } from '../../components/ui/States'

/**
 * IssuerCredentials — the history of everything this Issuer has issued.
 *
 * WHY DOES AN ISSUER NEED A HISTORY?
 *   Accountability. A university that issues student credentials must be able to answer
 *   "did we issue this, and when?". Because every issuance carries a transaction hash, this
 *   list doubles as a set of pointers to the on-chain proof.
 *
 * DATA (from Phase 8)
 *       GET /api/credentials/issued/
 *           → [{ credential_type, holder, status, issued_at, blockchain_tx_hash }]
 */
export default function IssuerCredentials() {
  const credentials = []

  return (
    <>
      <PageHeader
        title="Issued Credentials"
        description="Credentials you have issued and anchored to the blockchain."
      />

      <Card>
        {credentials.length === 0 ? (
          <EmptyState
            title="No credentials issued"
            description="Credentials you issue will be listed here with their blockchain transaction."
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
                  <th>Transaction</th>
                </tr>
              </thead>
              <tbody>{/* Phase 8 renders the rows here */}</tbody>
            </table>
          </div>
        )}
      </Card>
    </>
  )
}
