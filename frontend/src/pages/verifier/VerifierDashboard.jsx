import { Link } from 'react-router-dom'
import { Card, PageHeader, StatTile } from '../../components/ui/Card'
import { EmptyState } from '../../components/ui/States'

/**
 * VerifierDashboard — the first screen a Verifier sees.
 *
 * THE DESIGN PRIORITY HERE
 *   A Verifier has exactly one job: check whether an identity is genuine. The UI brief says
 *   not to make them navigate through unnecessary pages, so the main action is right at the
 *   top and one click away.
 *
 * DATA (from Phase 10)
 *       GET /api/verification/history/  → count and recent results
 */
export default function VerifierDashboard() {
  const verificationsPerformed = 0

  return (
    <>
      <PageHeader
        title="Verifier Dashboard"
        description="Verify the identity of holders who have granted you access."
        action={<Link to="/verifier/verify" className="btn btn--primary">Verify Identity</Link>}
      />

      <div className="stat-grid">
        <StatTile label="Verifications performed" value={verificationsPerformed} />
      </div>

      <Card title="Recent verifications">
        <EmptyState
          title="No verifications yet"
          description="Verification results will appear here once you verify a holder."
        />
      </Card>
    </>
  )
}
