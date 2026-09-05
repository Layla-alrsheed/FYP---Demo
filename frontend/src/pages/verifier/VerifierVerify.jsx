import Button from '../../components/ui/Button'
import { Card, PageHeader } from '../../components/ui/Card'
import { Input, Select } from '../../components/ui/Field'

/**
 * VerifierVerify — the verification form (Flow D).
 *
 * WHAT HAPPENS WHEN THIS IS SUBMITTED? (Phase 10)
 *
 *     POST /api/verification/verify/  { holder_address, credential_id }
 *            ↓
 *     1. Does this verifier have access?      → contract.hasAccess(holder, verifier)
 *     2. Is the grant expired or revoked?     → the same contract call answers both
 *     3. Fetch the credential from IPFS       → using the stored CID
 *     4. Compute SHA-256 over what came back
 *     5. Read the anchored hash from the contract
 *     6. Compare the two hashes
 *     7. Verify the issuer's signature over that hash
 *            ↓
 *     VERIFIED · NOT_VERIFIED · ACCESS_DENIED · CREDENTIAL_INVALID · CREDENTIAL_REVOKED
 *
 * WHY IS THE ACCESS CHECK FIRST?
 *   Because it is the privacy control. If the verifier has no permission we stop
 *   immediately — before fetching anything from IPFS. A verifier without access must learn
 *   nothing at all about the holder, not even whether their document is valid.
 *
 * WHY DOES DJANGO DO THE HASHING RATHER THAN THE SMART CONTRACT?
 *   A smart contract has no network access. It cannot download a file from IPFS, and it
 *   cannot hash one. The blockchain's role is to be the tamper-proof place the trusted hash
 *   is STORED; Django is what fetches, re-hashes and compares. This is the single most
 *   likely question in a viva, and the distinction matters.
 */
export default function VerifierVerify() {
  return (
    <>
      <PageHeader
        title="Verify Identity"
        description="Enter a holder's wallet address to verify their identity and credential."
      />

      <Card>
        <form style={{ maxWidth: '440px' }}>
          <Input
            label="Holder wallet address"
            placeholder="0x..."
            className="mono"
            disabled
            hint="The holder must have granted you access before you can verify them."
          />

          <Select
            label="Credential"
            options={[{ value: '', label: 'Select a credential' }]}
            disabled
          />

          <Button variant="primary" disabled>Verify Identity</Button>
        </form>
      </Card>
    </>
  )
}
