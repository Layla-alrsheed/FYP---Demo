import { Card, PageHeader } from '../../components/ui/Card'
import { EmptyState } from '../../components/ui/States'

/**
 * HolderCredentials — the credentials this Holder has been issued.
 *
 * DESIGN DECISION
 *   Decision:  show credentials in a TABLE.
 *   Why:       the user needs to compare several credentials — same field, same column,
 *              scannable top to bottom. Issuer and status are the columns people scan for.
 *   Alternative: one large card per credential.
 *   Why not:   cards take far more vertical space, and comparing "which of these is
 *              revoked?" across cards means scrolling instead of glancing.
 *
 * DATA (from Phase 8)
 *       GET /api/credentials/  → [{ id, credential_type, issuer, status, issued_at }]
 */
export default function HolderCredentials() {
  const credentials = []   // replaced by real data in Phase 8

  return (
    <>
      <PageHeader
        title="My Credentials"
        description="Credentials issued to you by authorized issuers."
      />

      <Card>
        {credentials.length === 0 ? (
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
