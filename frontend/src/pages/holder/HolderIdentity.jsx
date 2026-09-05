import Button from '../../components/ui/Button'
import { Card, PageHeader } from '../../components/ui/Card'
import { EmptyState } from '../../components/ui/States'

/**
 * HolderIdentity — the Holder's own identity record.
 *
 * WHAT WILL IT SHOW once Phase 7 is done?
 *       Status                ✓ Verified
 *       Wallet address        0x71a3...9a92     [copy]
 *       Document              National ID
 *       Document hash         8f3a...92bc       [copy]
 *       IPFS CID              QmX7...82K        [copy]
 *       Blockchain tx         0xabc...123       [copy]
 *       Registered            06 Sep 2026
 *
 * WHY ARE THE HASHES SHORTENED?
 *   A SHA-256 hash is 64 characters and a transaction hash is 66. Printed in full they would
 *   dominate the screen and break the layout on a phone. Nobody reads them by eye anyway —
 *   they copy them. So we show the recognisable start and end, and provide a copy button.
 *
 * WHY IS THE BLOCKCHAIN INFORMATION IN A SEPARATE, QUIETER SECTION?
 *   The UI brief is explicit: this should feel like an identity system that happens to use
 *   blockchain, not like a blockchain explorer. The identity comes first; the transaction
 *   detail is available underneath for anyone who wants it.
 */
export default function HolderIdentity() {
  // Phase 7 replaces this with a real GET /api/identities/me/ request.
  const identity = null

  return (
    <>
      <PageHeader
        title="My Identity"
        description="Your identity document and its record on the blockchain."
      />

      <Card>
        {identity ? null : (
          <EmptyState
            title="No identity registered"
            description="Upload an identity document to register your identity. The document is stored on IPFS, and only its fingerprint is written to the blockchain."
            action={<Button variant="primary" disabled>Register Identity</Button>}
          />
        )}
      </Card>
    </>
  )
}
