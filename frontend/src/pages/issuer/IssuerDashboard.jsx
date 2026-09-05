import { Card, PageHeader, StatTile } from '../../components/ui/Card'
import { EmptyState } from '../../components/ui/States'

/**
 * IssuerDashboard — the first screen an Issuer sees.
 *
 * WHY IS IT DIFFERENT FROM THE HOLDER DASHBOARD?
 *   An Issuer has a different job. A Holder asks "what is the state of my identity?"; an
 *   Issuer asks "who can I issue to, and what have I issued?". Reusing the Holder layout
 *   would show numbers that mean nothing to them.
 *
 * KEEP THE STATISTICS MINIMAL
 *   Two counts, both real: how many holders are registered, and how many credentials this
 *   issuer has issued. The UI brief forbids padding a dashboard with charts.
 *
 * DATA (from Phase 8)
 *       GET /api/credentials/holders/  → registered holder count
 *       GET /api/credentials/issued/   → issued credential count and recent activity
 */
export default function IssuerDashboard() {
  const registeredHolders = 0
  const credentialsIssued = 0

  return (
    <>
      <PageHeader
        title="Issuer Dashboard"
        description="Issue and manage credentials for registered holders."
      />

      <div className="stat-grid">
        <StatTile label="Registered holders" value={registeredHolders} />
        <StatTile label="Credentials issued" value={credentialsIssued} />
      </div>

      <Card title="Recent activity">
        <EmptyState
          title="No activity yet"
          description="Credentials you issue will appear here."
        />
      </Card>
    </>
  )
}
