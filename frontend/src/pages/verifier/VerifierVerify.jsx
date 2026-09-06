import { useEffect, useState } from 'react'
import { api } from '../../api/client'
import Button from '../../components/ui/Button'
import { Card, PageHeader } from '../../components/ui/Card'
import { Select } from '../../components/ui/Field'
import { EmptyState, ErrorMessage, LoadingState } from '../../components/ui/States'
import VerificationResult from '../../components/ui/VerificationResult'
import { useAuth } from '../../context/AuthContext'

/**
 * VerifierVerify — running a verification (Flow D).
 *
 * WHAT HAPPENS WHEN THE BUTTON IS PRESSED
 *
 *     POST /api/verification/verify/  { holder_address }
 *              |
 *     Django:  1. does this verifier have access?      (contract)
 *              2. find the credential
 *              3. has the issuer revoked it?           (contract)
 *              4. fetch it from IPFS
 *              5. recompute its SHA-256
 *              6. compare with the anchored hash       (contract)
 *              7. check the issuer's signature
 *              |
 *     VERIFIED · NOT_VERIFIED · ACCESS_DENIED · CREDENTIAL_INVALID · CREDENTIAL_REVOKED
 *
 * WHY IS THERE NO TRANSACTION HERE?
 *   Verification is READ-ONLY. Nothing is written to the blockchain, so there is no MetaMask
 *   prompt, no gas, and no waiting for a block. Students should be able to explain why: we
 *   are only reading values that were anchored earlier, and reading a chain costs nothing.
 *
 * WHY IS A FAILED RESULT NOT AN ERROR?
 *   Because the request succeeded — the verifier asked a question and got an answer. A ✕
 *   NOT VERIFIED result is a working system doing its job, so it renders as a result, not as
 *   an error message. Only a genuinely unavailable chain or gateway shows an error.
 */
export default function VerifierVerify() {
  const { token } = useAuth()

  const [holders, setHolders] = useState([])
  const [loading, setLoading] = useState(true)
  const [loadError, setLoadError] = useState(null)

  const [holderAddress, setHolderAddress] = useState('')
  const [verifying, setVerifying] = useState(false)
  const [result, setResult] = useState(null)
  const [error, setError] = useState(null)

  async function loadHolders() {
    setLoading(true)
    setLoadError(null)

    try {
      const data = await api.get('/verification/holders/', token)
      setHolders(data.holders)

      // With exactly one holder available, preselect them. The UI brief asks that the
      // verifier's main task be immediate rather than buried behind extra choices.
      if (data.holders.length === 1) {
        setHolderAddress(data.holders[0].wallet_address)
      }
    } catch (caught) {
      setLoadError(caught.message || 'Unable to load the holders you can verify.')
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    loadHolders()
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [token])

  async function handleVerify(event) {
    event.preventDefault()
    setVerifying(true)
    setError(null)
    setResult(null)

    try {
      setResult(await api.post('/verification/verify/', { holder_address: holderAddress }, token))
    } catch (caught) {
      // Reached only when the check could not be RUN — a 503 from an unreachable chain or
      // gateway. A failed verification arrives as a normal 200 result above.
      setError(caught.message || 'The verification could not be completed. Please try again.')
    } finally {
      setVerifying(false)
    }
  }

  function reset() {
    setResult(null)
    setError(null)
  }

  if (loading) {
    return (
      <>
        <PageHeader title="Verify Identity" />
        <Card><LoadingState message="Loading..." /></Card>
      </>
    )
  }

  return (
    <>
      <PageHeader
        title="Verify Identity"
        description="Verify the identity and credential of a holder who has granted you access."
      />

      {result ? (
        <VerificationResult result={result} onVerifyAnother={reset} />
      ) : (
        <Card>
          {loadError ? (
            <ErrorMessage message={loadError} onRetry={loadHolders} />
          ) : holders.length === 0 ? (
            <EmptyState
              title="No holders have granted you access"
              description="You can only verify a holder who has granted you access. Ask the holder to grant access to your wallet address, then return here."
            />
          ) : (
            <form style={{ maxWidth: '440px' }} onSubmit={handleVerify}>
              <Select
                label="Holder"
                value={holderAddress}
                onChange={(event) => setHolderAddress(event.target.value)}
                options={[
                  { value: '', label: 'Select a holder' },
                  ...holders.map((h) => ({
                    value: h.wallet_address,
                    label: h.display_name ? `${h.display_name} (${h.short_address})` : h.short_address,
                  })),
                ]}
                hint="Only holders who have granted you access appear here."
              />

              <Button
                type="submit"
                variant="primary"
                disabled={!holderAddress}
                loading={verifying}
              >
                {verifying ? 'Verifying...' : 'Verify Identity'}
              </Button>

              {/* The brief asks that every slow operation says what it is doing. Verification
                  fetches a document from IPFS, which can take several seconds. */}
              {verifying && (
                <p className="text-sm text-secondary" role="status" style={{ marginTop: 'var(--space-3)' }}>
                  Checking blockchain access and retrieving the credential...
                </p>
              )}

              {error && (
                <div style={{ marginTop: 'var(--space-4)' }}>
                  <ErrorMessage message={error} />
                </div>
              )}
            </form>
          )}
        </Card>
      )}
    </>
  )
}
