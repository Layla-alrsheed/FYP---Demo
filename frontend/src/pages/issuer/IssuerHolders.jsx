import { Card, PageHeader } from '../../components/ui/Card'
import { EmptyState } from '../../components/ui/States'

/**
 * IssuerHolders — the registered holders this Issuer can issue credentials to.
 *
 * WHY DOES THE ISSUER NEED THIS LIST?
 *   A credential is issued TO a wallet address. Making the issuer type a 42-character
 *   address by hand would be slow and error-prone, and a single wrong character would send
 *   the credential to an address nobody controls — permanently, because the anchor is
 *   on-chain. Choosing from a list removes that risk.
 *
 * WHAT COUNTS AS "REGISTERED"?
 *   Only holders who have completed Flow A. Someone with no identity has no document hash
 *   on-chain to tie a credential to.
 *
 * DATA (from Phase 8)
 *       GET /api/credentials/holders/  → [{ wallet_address, display_name, registered_at }]
 */
export default function IssuerHolders() {
  const holders = []

  return (
    <>
      <PageHeader
        title="Holders"
        description="Registered holders you can issue credentials to."
      />

      <Card>
        {holders.length === 0 ? (
          <EmptyState
            title="No registered holders"
            description="Holders appear here once they have registered their identity."
          />
        ) : (
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Holder</th>
                  <th>Wallet address</th>
                  <th>Registered</th>
                  <th><span className="visually-hidden">Actions</span></th>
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
