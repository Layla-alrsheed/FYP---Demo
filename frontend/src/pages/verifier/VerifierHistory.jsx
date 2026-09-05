import { Card, PageHeader } from '../../components/ui/Card'
import { EmptyState } from '../../components/ui/States'

/**
 * VerifierHistory — every verification this Verifier has performed.
 *
 * WHY KEEP A RECORD OF FAILURES TOO?
 *   A rejected verification is as meaningful as a successful one. "This document did not
 *   match its blockchain hash" is exactly the evidence a verifier would need later. The
 *   history therefore lists all five possible outcomes, not only the successes.
 *
 * DATA (from Phase 10)
 *       GET /api/verification/history/
 *           → [{ holder, credential_type, result, verified_at }]
 */
export default function VerifierHistory() {
  const verifications = []

  return (
    <>
      <PageHeader
        title="Verification History"
        description="Verifications you have performed and their results."
      />

      <Card>
        {verifications.length === 0 ? (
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
              <tbody>{/* Phase 10 renders the rows here */}</tbody>
            </table>
          </div>
        )}
      </Card>
    </>
  )
}
