import { useEffect, useState } from 'react'
import { api, ApiError } from '../../api/client'
import Button from '../../components/ui/Button'
import { Card, DataRow, PageHeader } from '../../components/ui/Card'
import { Select } from '../../components/ui/Field'
import HashDisplay from '../../components/ui/HashDisplay'
import Modal from '../../components/ui/Modal'
import StatusBadge from '../../components/ui/StatusBadge'
import { EmptyState, ErrorMessage, LoadingState } from '../../components/ui/States'
import TransactionStatus from '../../components/ui/TransactionStatus'
import { useAuth } from '../../context/AuthContext'
import { describeContractError, getContract } from '../../lib/contract'
import { formatDate } from '../../lib/format'
import { WalletError } from '../../lib/wallet'

/**
 * HolderAccess — who can currently verify this Holder's identity.
 *
 * Two workflows live on this page: granting access (Flow C) and revoking it (Flow E).
 *
 * WHY THIS IS THE MOST IMPORTANT PAGE IN THE APPLICATION
 *   The whole argument of the project is that the USER controls their identity, not an
 *   institution. This page is where that control actually lives. Opening it must answer one
 *   question immediately — "who has access to my identity right now?" — and let the holder
 *   take that access away.
 *
 * THE FLOW
 *
 *     Holder picks a verifier and a duration
 *              |
 *     confirmation dialog — this is a permanent, irreversible transaction
 *              |
 *     contract.grantAccess(verifier, durationSeconds)   MetaMask; the holder approves
 *              |
 *     POST /api/credentials/access/   Django verifies on-chain, then records it
 *
 * REVOKING (Flow E) is the same shape, and is the step the FYP demonstration ends on:
 *
 *     contract.revokeAccess(verifier)         MetaMask; the holder approves
 *              |
 *     POST /api/credentials/access/revoke/    Django confirms hasAccess() is now false
 *
 *   Nothing about the credential changes — same document, same hash, same signature, still
 *   anchored on the same chain. Only the holder's decision changes, and that alone stops the
 *   verification. That is the whole argument of the project.
 *
 * WHY DOES DJANGO NOT RECEIVE THE DURATION?
 *   Because it reads the resulting expiry from the contract's own AccessGranted event. If
 *   Django accepted a duration from the browser, a modified frontend could claim "1 day"
 *   while the chain recorded ten years — and this page would show a comforting lie. The
 *   contract's word is the only one worth recording.
 */

// Fixed durations rather than a free-text field: this is the "time-bounded disclosure"
// principle made concrete, and it stops someone accidentally granting a permission that
// outlives their interest in the verifier.
const DURATIONS = [
  { value: '1', label: '1 day' },
  { value: '7', label: '7 days' },
  { value: '30', label: '30 days' },
]

const SECONDS_PER_DAY = 24 * 60 * 60

export default function HolderAccess() {
  const { token } = useAuth()

  const [grants, setGrants] = useState([])
  const [verifiers, setVerifiers] = useState([])
  // The holder's credential count, so we can warn them if they have none. Granting access
  // when there is nothing to verify would confuse the verifier — the warning heads that off.
  const [credentialCount, setCredentialCount] = useState(0)
  const [loading, setLoading] = useState(true)
  const [loadError, setLoadError] = useState(null)

  const [showForm, setShowForm] = useState(false)
  const [verifierAddress, setVerifierAddress] = useState('')
  const [durationDays, setDurationDays] = useState('7')
  const [showConfirm, setShowConfirm] = useState(false)

  // The grant this holder is about to revoke, if any.
  const [revoking, setRevoking] = useState(null)

  const [txStatus, setTxStatus] = useState(null)
  const [txHash, setTxHash] = useState(null)
  const [txError, setTxError] = useState(null)

  async function load() {
    setLoading(true)
    setLoadError(null)

    try {
      // Three independent requests, so they run at the same time rather than one after
      // the other — the page appears in roughly a third of the time.
      const [accessData, verifierData, credentialData] = await Promise.all([
        api.get('/credentials/access/', token),
        api.get('/credentials/verifiers/', token),
        api.get('/credentials/', token),
      ])
      setGrants(accessData.grants)
      setVerifiers(verifierData.verifiers)
      setCredentialCount(credentialData.credentials.length)
    } catch (error) {
      setLoadError(error.message || 'Unable to load your access permissions.')
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    load()
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [token])

  async function handleGrant() {
    setShowConfirm(false)
    setShowForm(false)
    setTxError(null)
    setTxHash(null)

    try {
      // There is no "preparing" step here — nothing is hashed or uploaded, because granting
      // access moves no document. It is purely a permission written to the chain.
      setTxStatus('wallet')
      const contract = await getContract(token)

      // The contract takes a duration in SECONDS and computes the expiry itself, as
      // block.timestamp + duration. That way the deadline is the network's arithmetic, not
      // a timestamp the browser chose.
      const transaction = await contract.grantAccess(
        verifierAddress,
        Number(durationDays) * SECONDS_PER_DAY,
      )

      setTxStatus('submitted')
      setTxHash(transaction.hash)
      await transaction.wait()

      setTxStatus('confirming')
      await api.post('/credentials/access/', {
        verifier_address: verifierAddress,
        transaction_hash: transaction.hash,
      }, token)

      setTxStatus('confirmed')
      await load()
    } catch (error) {
      setTxError(
        error instanceof ApiError || error instanceof WalletError
          ? error.message
          : describeContractError(error),
      )
      setTxStatus('failed')
    }
  }

  /**
   * Withdraw a verifier's access — Flow E.
   *
   * WHY THIS IS THE MOST IMPORTANT BUTTON IN THE APPLICATION
   *   Granting access is a promise any system can make cheaply. Being able to TAKE IT BACK,
   *   unilaterally and immediately, is what makes the promise mean anything. The holder needs
   *   nobody's cooperation here — not the verifier's, not an administrator's, not ours.
   *
   *   The contract keys permissions on msg.sender, so the holder is the only address that
   *   can withdraw their own. This is the step the FYP demonstration ends on.
   */
  async function handleRevoke() {
    const grant = revoking
    setRevoking(null)
    setTxError(null)
    setTxHash(null)

    try {
      // Read-only work is done; this is a state change, so it needs a transaction.
      setTxStatus('wallet')
      const contract = await getContract(token)
      const transaction = await contract.revokeAccess(grant.verifier_address)

      setTxStatus('submitted')
      setTxHash(transaction.hash)
      await transaction.wait()

      setTxStatus('confirming')
      await api.post('/credentials/access/revoke/', {
        verifier_address: grant.verifier_address,
        transaction_hash: transaction.hash,
      }, token)

      setTxStatus('confirmed')
      await load()
    } catch (error) {
      setTxError(
        error instanceof ApiError || error instanceof WalletError
          ? error.message
          : describeContractError(error),
      )
      setTxStatus('failed')
    }
  }

  function reset() {
    setTxStatus(null)
    setTxError(null)
    setTxHash(null)
    setVerifierAddress('')
  }

  const selectedVerifier = verifiers.find((v) => v.wallet_address === verifierAddress)
  const activeCount = grants.filter((g) => g.is_active).length

  return (
    <>
      <PageHeader
        title="Access"
        description="Verifiers you have authorized to verify your identity."
        action={
          !txStatus && (
            <Button variant="primary" onClick={() => setShowForm(true)}>
              Grant Access
            </Button>
          )
        }
      />

      {/* Warn the holder if they have no credentials yet. Granting access when there is
          nothing to verify would confuse the verifier — this heads that off before the
          holder spends a MetaMask transaction on a permission that cannot be used. */}
      {!loading && !loadError && credentialCount === 0 && (
        <div style={{ marginBottom: 'var(--space-4)' }}>
          <Card>
            <div
              style={{
                padding: 'var(--space-3)',
                backgroundColor: 'var(--color-warning-bg, #fff8e1)',
                borderLeft: '4px solid var(--color-warning, #f59e0b)',
                borderRadius: '4px',
              }}
              role="status"
            >
              <strong style={{ display: 'block', marginBottom: 'var(--space-2)' }}>
                ⚠ You have no credentials yet
              </strong>
              <p className="text-sm" style={{ margin: 0 }}>
                You can still grant access to verify your identity, but the verifier will not
                be able to verify a credential. Ask an authorized issuer to issue you a
                credential first.
              </p>
            </div>
          </Card>
        </div>
      )}

      {txStatus && (
        <div style={{ marginBottom: 'var(--space-4)' }}>
          <Card>
            <TransactionStatus
              status={txStatus}
              transactionHash={txHash}
              error={txError}
              onRetry={reset}
              // Granting and revoking move no document, so the "Preparing document" step
              // does not apply and must not be shown as completed.
              steps={['wallet', 'submitted', 'confirming', 'confirmed']}
            />
            {txStatus === 'confirmed' && (
              <div style={{ marginTop: 'var(--space-4)' }}>
                <Button variant="secondary" onClick={reset}>Done</Button>
              </div>
            )}
          </Card>
        </div>
      )}

      <Card
        title="Authorized verifiers"
        action={
          grants.length > 0 && (
            <span className="text-sm text-secondary">
              {activeCount} active of {grants.length}
            </span>
          )
        }
      >
        {loading ? (
          <LoadingState message="Loading access permissions..." />
        ) : loadError ? (
          <ErrorMessage message={loadError} onRetry={load} />
        ) : grants.length === 0 ? (
          <EmptyState
            title="No verifiers authorized"
            description="You have not granted access to anyone. Nobody can verify your identity until you do."
          />
        ) : (
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Verifier</th>
                  <th>Access</th>
                  <th>Expires</th>
                  <th><span className="visually-hidden">Actions</span></th>
                </tr>
              </thead>
              <tbody>
                {grants.map((grant) => (
                  <tr key={grant.id}>
                    <td>
                      {grant.verifier_name || (
                        <HashDisplay value={grant.verifier_address} label="verifier address" chars={6} />
                      )}
                    </td>
                    <td>
                      {/* The badge pairs a symbol and a word with the colour, so the state
                          is never conveyed by colour alone. */}
                      <StatusBadge status={grant.status.toLowerCase()} label={grant.status} />
                    </td>
                    {/* An expiry is meaningless once access has been revoked — showing a
                        future date next to "Revoked" would be contradictory. */}
                    <td>{grant.revoked ? '—' : formatDate(grant.expires_at)}</td>
                    <td>
                      {/* Only a live permission can be withdrawn. An expired or already
                          revoked grant has nothing left to revoke, and offering the button
                          would invite a transaction the contract rejects. */}
                      {grant.is_active && !txStatus && (
                        <Button variant="danger" onClick={() => setRevoking(grant)}>
                          Revoke
                        </Button>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>

      {/* Step 1: choose who and for how long. */}
      <Modal
        open={showForm}
        title="Grant Access"
        onClose={() => setShowForm(false)}
        footer={
          <>
            <Button variant="secondary" onClick={() => setShowForm(false)}>Cancel</Button>
            <Button
              variant="primary"
              disabled={!verifierAddress}
              onClick={() => setShowConfirm(true)}
            >
              Grant Access
            </Button>
          </>
        }
      >
        {verifiers.length === 0 ? (
          <p>There are no verifiers registered in the system yet.</p>
        ) : (
          <>
            <Select
              label="Verifier"
              value={verifierAddress}
              onChange={(event) => setVerifierAddress(event.target.value)}
              options={[
                { value: '', label: 'Select a verifier' },
                // Chosen from a list, never typed: one wrong character in a 42-character
                // address could grant access to a stranger, permanently recorded on-chain.
                // The institution type ("Government" / "Company") is part of the label,
                // because it is the fact the holder is really weighing up when deciding who
                // may see their identity.
                ...verifiers.map((v) => ({
                  value: v.wallet_address,
                  label: v.display_name
                    ? `${v.display_name}${v.organization_type_label ? ` — ${v.organization_type_label}` : ''} (${v.short_address})`
                    : v.short_address,
                })),
              ]}
            />

            <Select
              label="Access duration"
              value={durationDays}
              onChange={(event) => setDurationDays(event.target.value)}
              options={DURATIONS}
            />
          </>
        )}
      </Modal>

      {/* Revoking is irreversible and changes who can see the holder's identity, so it
          gets its own confirmation naming exactly who is losing access. The UI brief asks
          for this wording: state the consequence, not just "are you sure?". */}
      <Modal
        open={Boolean(revoking)}
        title="Revoke access?"
        onClose={() => setRevoking(null)}
        footer={
          <>
            <Button variant="secondary" onClick={() => setRevoking(null)}>Cancel</Button>
            <Button variant="danger" onClick={handleRevoke}>Revoke Access</Button>
          </>
        }
      >
        <p>
          <strong>{revoking?.verifier_name || revoking?.verifier_short}</strong> will no longer
          be able to verify your identity.
        </p>
        <p>
          This takes effect immediately. You can grant access again later if you want to.
          MetaMask will ask you to confirm the transaction.
        </p>
      </Modal>

      {/* Step 2: confirm. Required by the UI brief before any irreversible action, and this
          one changes who can see the holder's identity. */}
      <Modal
        open={showConfirm}
        title="Confirm access"
        onClose={() => setShowConfirm(false)}
        footer={
          <>
            <Button variant="secondary" onClick={() => setShowConfirm(false)}>Cancel</Button>
            <Button variant="primary" onClick={handleGrant}>Continue</Button>
          </>
        }
      >
        <DataRow label="Verifier">
          {selectedVerifier?.display_name ? (
            <>
              <div className="cell-name">{selectedVerifier.display_name}</div>
              {selectedVerifier.organization_type_label && (
                <div className="text-secondary text-sm">
                  {selectedVerifier.organization_type_label}
                </div>
              )}
              <div className="text-secondary text-sm mono">
                {selectedVerifier.short_address}
              </div>
            </>
          ) : (
            selectedVerifier?.short_address
          )}
        </DataRow>
        <DataRow label="Duration">
          {DURATIONS.find((d) => d.value === durationDays)?.label}
        </DataRow>

        <p style={{ marginTop: 'var(--space-4)' }}>
          You are giving this verifier permission to verify your identity for{' '}
          {DURATIONS.find((d) => d.value === durationDays)?.label}. Access ends automatically
          when it expires, and you can revoke it sooner at any time.
        </p>
        <p>MetaMask will ask you to confirm the transaction.</p>
      </Modal>
    </>
  )
}