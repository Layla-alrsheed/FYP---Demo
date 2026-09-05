import { Card, PageHeader } from '../components/ui/Card'
import { EmptyState } from '../components/ui/States'

/**
 * Activity — the audit log, shared by all three roles.
 *
 * WHY IS ONE COMPONENT USED FOR ALL THREE ROLES?
 *   The table looks the same for everyone; only the rows differ, and Django already filters
 *   those by whoever is making the request. Building three near-identical components would
 *   be duplication with no benefit — and the UI brief warns against creating components for
 *   their own sake.
 *
 * WHY DOES THE FYP REQUIRE THIS PAGE?
 *   Chapter 1 of the thesis criticises centralized systems because users "have no reliable
 *   mechanism to audit who has accessed their data". This page is the project's answer:
 *   every registration, issuance, grant, revocation and verification attempt is listed,
 *   each with the blockchain transaction that proves it.
 *
 * DATA (from Phase 12)
 *       GET /api/verification/activity/
 *           → [{ action, detail, transaction_hash, created_at }]
 */
export default function Activity() {
  const events = []

  return (
    <>
      <PageHeader
        title="Activity"
        description="A record of the actions associated with your account."
      />

      <Card>
        {events.length === 0 ? (
          <EmptyState
            title="No activity yet"
            description="Actions such as identity registration, credential issuance and access changes will be recorded here."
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
              <tbody>{/* Phase 12 renders the rows here */}</tbody>
            </table>
          </div>
        )}
      </Card>
    </>
  )
}
