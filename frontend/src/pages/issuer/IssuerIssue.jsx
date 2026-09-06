import { useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { api, ApiError } from '../../api/client'
import Button from '../../components/ui/Button'
import { Card, DataRow, PageHeader } from '../../components/ui/Card'
import { Input, Select } from '../../components/ui/Field'
import Modal from '../../components/ui/Modal'
import { EmptyState, ErrorMessage, LoadingState } from '../../components/ui/States'
import TransactionStatus from '../../components/ui/TransactionStatus'
import { useAuth } from '../../context/AuthContext'
import { describeContractError, getContract, toBytes32 } from '../../lib/contract'
import { signMessage, WalletError } from '../../lib/wallet'

/**
 * IssuerIssue — creating and anchoring a credential (Flow B).
 *
 * THE FLOW
 *
 *     Issuer fills in the form
 *              |
 *     review step — the issuer checks what they are about to sign
 *              |
 *     POST /api/credentials/prepare/   Django builds the JSON, hashes it, stores it on IPFS
 *              |                       -> { credential_hash, ipfs_cid, signing_message }
 *     signMessage(signing_message)     MetaMask: the issuer SIGNS the credential
 *              |
 *     contract.issueCredential(...)    MetaMask: the issuer ANCHORS it on-chain
 *              |
 *     POST /api/credentials/issue/     Django verifies everything and saves
 *
 * WHY ARE THERE TWO METAMASK PROMPTS?
 *   Because they do genuinely different things, and students should be able to say which is
 *   which:
 *
 *     SIGNING a message  proves WHO issued the credential. Costs no gas, changes nothing on
 *                        the chain. This is the authenticity evidence.
 *     SENDING a transaction  writes the hash onto the blockchain. Costs gas, is permanent.
 *                        This is the integrity anchor.
 *
 *   A hash alone would prove the document had not changed since someone wrote it — but not
 *   who wrote it. The signature is what makes forgery detectable.
 *
 * WHY A REVIEW STEP BEFORE ANY OF IT?
 *   Issuing is irreversible: the hash is anchored on-chain and cannot be edited. A typo in a
 *   student number means revoking and reissuing. A few seconds of review is cheap.
 */

const CREDENTIAL_TYPES = [
  { value: '', label: 'Select a credential type' },
  { value: 'Student ID', label: 'Student ID' },
  { value: 'Enrollment Certificate', label: 'Enrollment Certificate' },
  { value: 'Degree Certificate', label: 'Degree Certificate' },
]

export default function IssuerIssue() {
  const { token, user } = useAuth()
  const navigate = useNavigate()

  const [holders, setHolders] = useState([])
  const [loading, setLoading] = useState(true)
  const [loadError, setLoadError] = useState(null)

  const [holderAddress, setHolderAddress] = useState('')
  const [credentialType, setCredentialType] = useState('')
  const [detailValue, setDetailValue] = useState('')
  const [showReview, setShowReview] = useState(false)

  const [txStatus, setTxStatus] = useState(null)
  const [txHash, setTxHash] = useState(null)
  const [txError, setTxError] = useState(null)

  async function loadHolders() {
    setLoading(true)
    setLoadError(null)

    try {
      const data = await api.get('/credentials/holders/', token)
      setHolders(data.holders)
    } catch (error) {
      setLoadError(error.message || 'Unable to load the list of holders.')
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    loadHolders()
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [token])

  async function handleIssue() {
    setShowReview(false)
    setTxError(null)
    setTxHash(null)

    // The field name depends on the credential type, so the stored data stays meaningful
    // rather than every credential having a field called "value".
    const credentialData = detailValue
      ? { [credentialType === 'Student ID' ? 'student_number' : 'reference']: detailValue }
      : {}

    try {
      // ---- 1. Django: build, hash and store the credential ----
      setTxStatus('preparing')
      const prepared = await api.post('/credentials/prepare/', {
        holder_address: holderAddress,
        credential_type: credentialType,
        credential_data: credentialData,
      }, token)

      // ---- 2. MetaMask: sign the credential (authenticity) ----
      // The message comes from the server and is passed through UNCHANGED. A signature is
      // only valid for the exact bytes signed, so altering it by even one character would
      // make verification fail later.
      setTxStatus('wallet')
      const signature = await signMessage(prepared.signing_message)

      // ---- 3. MetaMask: anchor the hash on-chain (integrity) ----
      const contract = await getContract(token)
      const transaction = await contract.issueCredential(
        holderAddress,
        toBytes32(prepared.credential_hash),
        prepared.ipfs_cid,
      )

      setTxStatus('submitted')
      setTxHash(transaction.hash)
      await transaction.wait()

      // ---- 4. Django: verify and save ----
      setTxStatus('confirming')
      await api.post('/credentials/issue/', {
        holder_address: holderAddress,
        credential_type: credentialType,
        credential_data: credentialData,
        credential_hash: prepared.credential_hash,
        ipfs_cid: prepared.ipfs_cid,
        signature,
        transaction_hash: transaction.hash,
      }, token)

      setTxStatus('confirmed')
    } catch (error) {
      // ApiError and WalletError already carry a sentence written for a person. Anything
      // else came from ethers or the chain and must be translated first — see the note in
      // HolderIdentity.jsx about why the obvious version of this line is wrong.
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
    setDetailValue('')
  }

  const selectedHolder = holders.find((h) => h.wallet_address === holderAddress)
  const canSubmit = holderAddress && credentialType

  if (loading) {
    return (
      <>
        <PageHeader title="Issue Credential" />
        <Card><LoadingState message="Loading holders..." /></Card>
      </>
    )
  }

  if (loadError) {
    return (
      <>
        <PageHeader title="Issue Credential" />
        <Card><ErrorMessage message={loadError} onRetry={loadHolders} /></Card>
      </>
    )
  }

  return (
    <>
      <PageHeader
        title="Issue Credential"
        description="Create a signed credential and anchor it to the blockchain."
      />

      <Card>
        {txStatus ? (
          <>
            <TransactionStatus
              status={txStatus}
              transactionHash={txHash}
              error={txError}
              onRetry={reset}
            />

            {txStatus === 'confirmed' && (
              <div className="row" style={{ marginTop: 'var(--space-4)' }}>
                <Button variant="primary" onClick={() => navigate('/issuer/credentials')}>
                  View issued credentials
                </Button>
                <Button variant="secondary" onClick={reset}>Issue another</Button>
              </div>
            )}
          </>
        ) : holders.length === 0 ? (
          <EmptyState
            title="No registered holders"
            description="Credentials can only be issued to holders who have registered their identity on the blockchain."
          />
        ) : (
          <form
            style={{ maxWidth: '440px' }}
            onSubmit={(event) => {
              event.preventDefault()
              setShowReview(true)
            }}
          >
            <Select
              label="Holder"
              value={holderAddress}
              onChange={(event) => setHolderAddress(event.target.value)}
              options={[
                { value: '', label: 'Select a holder' },
                // Choosing from a list rather than typing a 42-character address: one wrong
                // character would send the credential to an address nobody controls, and the
                // anchor is permanent.
                ...holders.map((h) => ({
                  value: h.wallet_address,
                  label: h.display_name ? `${h.display_name} (${h.short_address})` : h.short_address,
                })),
              ]}
            />

            <Select
              label="Credential type"
              value={credentialType}
              onChange={(event) => setCredentialType(event.target.value)}
              options={CREDENTIAL_TYPES}
            />

            <Input
              label="Credential information"
              value={detailValue}
              onChange={(event) => setDetailValue(event.target.value)}
              placeholder={credentialType === 'Student ID' ? 'Student number' : 'Reference'}
              hint="Optional. Stored inside the credential document."
            />

            <Button type="submit" variant="primary" disabled={!canSubmit}>
              Issue Credential
            </Button>
          </form>
        )}
      </Card>

      {/* The review step. Everything shown here is what will be signed and anchored. */}
      <Modal
        open={showReview}
        title="Review credential"
        onClose={() => setShowReview(false)}
        footer={
          <>
            <Button variant="secondary" onClick={() => setShowReview(false)}>Cancel</Button>
            <Button variant="primary" onClick={handleIssue}>Issue Credential</Button>
          </>
        }
      >
        <DataRow label="Holder">
          {selectedHolder?.display_name || selectedHolder?.short_address}
        </DataRow>
        <DataRow label="Type">{credentialType}</DataRow>
        <DataRow label="Issuer">{user?.display_name || user?.short_address}</DataRow>
        {detailValue && <DataRow label="Information">{detailValue}</DataRow>}

        <p style={{ marginTop: 'var(--space-4)' }}>
          MetaMask will ask you twice: once to <strong>sign</strong> the credential, which
          proves you issued it, and once to <strong>send</strong> the transaction that
          records it on the blockchain.
        </p>
        <p>This cannot be undone.</p>
      </Modal>
    </>
  )
}
