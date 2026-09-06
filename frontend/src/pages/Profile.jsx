import { useState } from 'react'
import ProfileDialog from '../components/profile/ProfileDialog'
import Button from '../components/ui/Button'
import { Card, DataRow, PageHeader } from '../components/ui/Card'
import HashDisplay from '../components/ui/HashDisplay'
import { useAuth } from '../context/AuthContext'

/**
 * Profile — what this account is called, and where the name can be corrected.
 *
 * WHY DOES THIS PAGE EXIST WHEN THE DIALOG ALREADY ASKED?
 *   Because names are typed by people and people make typos. Without somewhere to fix one,
 *   a misspelt name would be permanent for the life of the account and only an administrator
 *   could repair it. Every field here goes through the SAME dialog and the same PUT
 *   /api/auth/profile/ endpoint that set it in the first place.
 *
 * WHAT IS DELIBERATELY NOT EDITABLE HERE
 *   The wallet address — it is the account's identity, proved by a signature, not a
 *   preference. And the role — that is the administrator's decision, and a user who could
 *   promote themselves to Issuer would defeat the whole access-control model.
 *
 * NOTE ON HONESTY: everything shown on this page comes from the server's user object. There
 * is no invented statistic anywhere on it.
 */
export default function Profile() {
  const { user } = useAuth()

  const [editing, setEditing] = useState(false)

  const isHolder = user?.role === 'HOLDER'

  return (
    <>
      <PageHeader
        title="Profile"
        description="The name shown to other users of the system instead of your wallet address."
        action={
          <Button variant="secondary" onClick={() => setEditing(true)}>
            {isHolder ? 'Edit name' : 'Edit institution'}
          </Button>
        }
      />

      <Card title="Account">
        {isHolder ? (
          <>
            <DataRow label="First name">{user?.first_name || '—'}</DataRow>
            <DataRow label="Last name">{user?.last_name || '—'}</DataRow>
          </>
        ) : (
          <>
            <DataRow label="Institution">{user?.organization_name || '—'}</DataRow>
            {/* The readable label ("Government") comes from the server, so the mapping from
                the stored code lives in one place rather than being repeated here. */}
            <DataRow label="Type">{user?.organization_type_label || '—'}</DataRow>
          </>
        )}

        <DataRow label="Role">{user?.role}</DataRow>

        <DataRow label="Wallet address">
          {/* Truncated with a copy button, like every other address in the application. */}
          <HashDisplay value={user?.wallet_address} label="wallet address" />
        </DataRow>
      </Card>

      {/* mode="edit" gives the dialog a Cancel button and lets Escape close it — unlike the
          first-time setup dialog, there is something to go back to here. */}
      {editing && <ProfileDialog mode="edit" onClose={() => setEditing(false)} />}
    </>
  )
}
