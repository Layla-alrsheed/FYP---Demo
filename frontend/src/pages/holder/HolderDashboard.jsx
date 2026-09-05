import { Card, PageHeader, StatTile } from '../../components/ui/Card'
import StatusBadge from '../../components/ui/StatusBadge'
import { EmptyState } from '../../components/ui/States'

/**
 * HolderDashboard — the first screen a Holder sees.
 *
 * WHAT IS IT?
 *   A summary of the three things a Holder cares about: is my identity registered, how many
 *   credentials do I have, and who currently has access to me.
 *
 * WHY DO WE NEED IT?
 *   Without it the Holder would have to visit three pages to answer "what is the state of my
 *   identity?". This gives that answer in one glance and links onward for the detail.
 *
 * WHAT DATA WILL IT USE? (wired up from Phase 7 onward)
 *       GET /api/identities/me/            → identity status
 *       GET /api/credentials/              → credential count
 *       GET /api/credentials/access/       → active grants
 *       GET /api/verification/activity/    → recent activity
 *
 * A RULE FROM THE UI BRIEF, APPLIED HERE
 *   Every number on this page must be real system data. There are no invented statistics
 *   and no charts. Right now the counts are 0 and the activity list shows an empty state,
 *   because there genuinely is no data yet — that is honest, and it is what the user would
 *   see on their first day too.
 */
export default function HolderDashboard() {
  // Phase 7 replaces these with useState + useEffect + api.get(). Until the endpoints exist,
  // showing zero is truthful; inventing numbers would not be.
  const identityStatus = 'unregistered'
  const credentialCount = 0
  const activeGrants = 0

  return (
    <>
      <PageHeader
        title="Dashboard"
        description="An overview of your identity, credentials and access permissions."
      />

      <div className="stat-grid">
        <div className="stat-tile">
          <span className="stat-tile__label">Identity status</span>
          <span style={{ marginTop: 'var(--space-1)' }}>
            <StatusBadge status={identityStatus} />
          </span>
          <span className="stat-tile__hint">
            Register your identity to anchor it to the blockchain.
          </span>
        </div>

        <StatTile label="Credentials" value={credentialCount} />
        <StatTile label="Active access grants" value={activeGrants} />
      </div>

      <Card title="Recent activity">
        <EmptyState
          title="No activity yet"
          description="Your identity registrations, credentials and access changes will appear here."
        />
      </Card>
    </>
  )
}
