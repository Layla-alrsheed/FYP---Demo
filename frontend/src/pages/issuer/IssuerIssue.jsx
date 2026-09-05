import Button from '../../components/ui/Button'
import { Card, PageHeader } from '../../components/ui/Card'
import { Input, Select } from '../../components/ui/Field'

/**
 * IssuerIssue — the form that creates a credential (Flow B).
 *
 * WHAT WILL HAPPEN WHEN THIS FORM IS SUBMITTED? (Phase 8)
 *
 *     Issuer fills the form
 *            ↓
 *     A review step: "Holder: Ahmed / Type: Student ID / Issuer: University"
 *            ↓
 *     POST /api/credentials/  → Django builds the credential JSON,
 *                               computes its SHA-256, uploads it to IPFS
 *            ↓
 *     MetaMask asks the ISSUER to sign the credential hash
 *            ↓
 *     MetaMask sends issueCredential(holder, hash, cid) to the smart contract
 *            ↓
 *     Django recovers the signer's address from the signature and confirms it is an
 *     authorized issuer, then saves the record
 *
 * WHY A REVIEW STEP BEFORE SUBMITTING?
 *   Issuing is irreversible. The hash is anchored on the blockchain and cannot be edited
 *   afterwards — a typo in a student number would mean revoking the credential and issuing
 *   a new one. A five-second review is cheap insurance.
 *
 * WHY DOES THE ISSUER SIGN, RATHER THAN THE SERVER?
 *   The signature is what proves WHO issued the credential. If Django held the key and
 *   signed on the issuer's behalf, then anyone who compromised the server could forge
 *   credentials from any issuer. Keeping the key in MetaMask means the issuer's authority
 *   never leaves their own device.
 */

// Fixed credential types keep the demo predictable and stop typos creating near-duplicate
// categories ("Student ID" vs "student id").
const CREDENTIAL_TYPES = [
  { value: '', label: 'Select a credential type' },
  { value: 'STUDENT_ID', label: 'Student ID' },
  { value: 'ENROLLMENT', label: 'Enrollment Certificate' },
  { value: 'DEGREE', label: 'Degree Certificate' },
]

export default function IssuerIssue() {
  return (
    <>
      <PageHeader
        title="Issue Credential"
        description="Create a signed credential and anchor it to the blockchain."
      />

      <Card>
        {/* A single-column form. The UI brief requires forms to be one column on mobile,
            and at this width a second column would add nothing on desktop either. */}
        <form style={{ maxWidth: '440px' }}>
          <Select
            label="Holder"
            options={[{ value: '', label: 'Select a holder' }]}
            disabled
            hint="Only holders who have registered an identity can be selected."
          />

          <Select label="Credential type" options={CREDENTIAL_TYPES} disabled />

          <Input
            label="Credential information"
            placeholder="e.g. student number"
            disabled
          />

          <div className="row-end">
            <Button variant="primary" disabled>Issue Credential</Button>
          </div>
        </form>
      </Card>
    </>
  )
}
