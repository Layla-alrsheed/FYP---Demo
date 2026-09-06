import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { api } from '../../api/client'
import { Card } from './Card'
import { EmptyState, ErrorMessage, LoadingState } from './States'
import { useAuth } from '../../context/AuthContext'
import { formatDateTime } from '../../lib/format'

/**
 * RecentActivity — the "Recent activity" card shown on every dashboard.
 *
 * WHY A SHARED COMPONENT?
 *   All three dashboards want the same thing: the last few entries from the user's activity
 *   log, with a link to the full page. Writing it three times would guarantee the three
 *   drifted apart, and the UI brief asks for reusable components where they genuinely help.
 *
 * WHY DOES IT FETCH ITS OWN DATA?
 *   Because it is the only thing on the dashboard that needs this endpoint. Making each
 *   dashboard fetch the activity and pass it down would put the same three lines in three
 *   files for no gain. The component owns one concern completely.
 */
export default function RecentActivity({ activityPath, limit = 5 }) {
  const { token } = useAuth()

  const [activity, setActivity] = useState([])
  const [total, setTotal] = useState(0)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState(null)

  async function load() {
    setLoading(true)
    setError(null)

    try {
      const data = await api.get(`/verification/activity/?limit=${limit}`, token)
      setActivity(data.activity)
      setTotal(data.total)
    } catch (caught) {
      setError(caught.message || 'Unable to load recent activity.')
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    load()
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [token, limit])

  return (
    <Card
      title="Recent activity"
      action={
        // "View all" only appears when there is more to see. Offering it for 3 of 3 entries
        // would promise something the page cannot deliver.
        total > activity.length && (
          <Link to={activityPath} className="text-sm">View all ({total})</Link>
        )
      }
    >
      {loading ? (
        <LoadingState message="Loading activity..." />
      ) : error ? (
        <ErrorMessage message={error} onRetry={load} />
      ) : activity.length === 0 ? (
        <EmptyState
          title="No activity yet"
          description="Your registrations, credentials, access changes and verifications will appear here."
        />
      ) : (
        <ul className="activity-list">
          {activity.map((entry) => (
            <li key={entry.id} className="activity-list__item">
              <span className="activity-list__description">{entry.description}</span>
              <span className="activity-list__time">{formatDateTime(entry.created_at)}</span>
            </li>
          ))}
        </ul>
      )}
    </Card>
  )
}
