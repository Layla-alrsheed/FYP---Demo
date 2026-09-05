import Button from '../../components/ui/Button'
import { Card, PageHeader } from '../../components/ui/Card'
import { EmptyState } from '../../components/ui/States'

/**
 * HolderAccess — who can currently verify this Holder's identity.
 *
 * WHY IS THIS THE MOST IMPORTANT PAGE FOR THE HOLDER?
 *   The whole argument of the project is that the USER controls their identity, not an
 *   institution. This page is where that control actually lives. Opening it must answer one
 *   question immediately:
 *
 *       "Who has access to my identity right now?"
 *
 *   And it must let the user take that access away in one click.
 *
 * FLOWS THAT START HERE
 *   Flow C (grant):  choose a verifier and a duration → confirm → MetaMask → on-chain
 *   Flow E (revoke): choose a verifier → confirm → MetaMask → on-chain
 *
 *   Both are blockchain transactions, so both get a confirmation dialog first and a visible
 *   transaction state afterwards. The UI brief is clear that we must never pretend a
 *   transaction is instant.
 *
 * DATA (from Phase 9)
 *       GET  /api/credentials/access/   → the list below
 *       POST /api/credentials/access/   → records a grant after MetaMask confirms
 */
export default function HolderAccess() {
  const grants = []   // replaced by real data in Phase 9

  return (
    <>
      <PageHeader
        title="Access"
        description="Verifiers you have authorized to verify your identity."
        action={<Button variant="primary" disabled>Grant Access</Button>}
      />

      <Card title="Authorized verifiers">
        {grants.length === 0 ? (
          <EmptyState
            title="No verifiers authorized"
            description="You have not granted access to anyone. Nobody can verify your identity until you do."
          />
        ) : (
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Verifier</th>
                  <th>Access</th>
                  <th>Expires</th>
                  <th><span className="visually-hidden">Actions</span></th>
                </tr>
              </thead>
              <tbody>{/* Phase 9 renders the rows here */}</tbody>
            </table>
          </div>
        )}
      </Card>
    </>
  )
}
