import { useEffect, useState } from 'react'
import { api, ApiError } from '../../api/client'
import Button from '../../components/ui/Button'
import { Card, DataRow, PageHeader } from '../../components/ui/Card'
import { FileInput, Select } from '../../components/ui/Field'
import HashDisplay from '../../components/ui/HashDisplay'
import Modal from '../../components/ui/Modal'
import StatusBadge from '../../components/ui/StatusBadge'
import { EmptyState, ErrorMessage, LoadingState } from '../../components/ui/States'
import TransactionStatus from '../../components/ui/TransactionStatus'
import { useAuth } from '../../context/AuthContext'
import { describeContractError, getContract, toBytes32 } from '../../lib/contract'
import { WalletError } from '../../lib/wallet'

/**
 * HolderIdentity — the Holder's identity record, and where they register it (Flow A).
 *
 * THE FULL FLOW THIS COMPONENT DRIVES
 *
 *     User picks a file and confirms
 *              |
 *     POST /api/identities/prepare/     Django hashes it and stores it on IPFS
 *              |                        -> { document_hash, ipfs_cid }
 *     contract.registerIdentity(...)    MetaMask opens; the user approves
 *              |                        -> transaction hash
 *     tx.wait()                         wait for the network to mine it
 *              |
 *     POST /api/identities/register/    Django checks the chain and saves the record
 *              |
 *     the identity appears on this page
 *
 * WHY THREE STEPS INSTEAD OF ONE REQUEST?
 *     Because the signing happens here, in the browser, and Django cannot do it — it has no
 *     private key, and must not have one, or the identity would not belong to the user. So
 *     the flow has to pause while MetaMask waits for approval, and no single HTTP request
 *     can wait for that.
 *
 * WHY IS THERE A CONFIRMATION DIALOG BEFORE ANY OF IT?
 *     Registering is irreversible. The hash is anchored on the blockchain and the contract
 *     refuses a second registration, so a wrong file cannot be replaced later. The dialog is
 *     cheap insurance against uploading the wrong document.
 */

const DOCUMENT_TYPES = [
  { value: 'National ID', label: 'National ID' },
  { value: 'Passport', label: 'Passport' },
  { value: 'Driving Licence', label: 'Driving Licence' },
  { value: 'Student ID', label: 'Student ID' },
]

export default function HolderIdentity() {
  const { token } = useAuth()

  // The identity we already have, if any.
  const [identity, setIdentity] = useState(null)
  const [loading, setLoading] = useState(true)
  const [loadError, setLoadError] = useState(null)

  // The registration form.
  const [file, setFile] = useState(null)
  const [documentType, setDocumentType] = useState('National ID')
  const [showConfirm, setShowConfirm] = useState(false)

  // The transaction in progress.
  const [txStatus, setTxStatus] = useState(null)
  const [txHash, setTxHash] = useState(null)
  const [txError, setTxError] = useState(null)

  /**
   * Load the identity from the server.
   *
   * The endpoint returns { identity: null } rather than 404 when there is none, because
   * "not registered yet" is a normal state and not an error — so it must not trigger the
   * error branch.
   */
  async function loadIdentity() {
    setLoading(true)
    setLoadError(null)

    try {
      const data = await api.get('/identities/me/', token)
      setIdentity(data.identity)
    } catch (error) {
      setLoadError(error.message || 'Unable to load your identity.')
    } finally {
      // `finally` guarantees the spinner stops even if the request failed — otherwise a
      // failure would leave the page loading forever.
      setLoading(false)
    }
  }

  // Runs once when the page opens. Effects are the right tool here because this
  // synchronises React with an external system: the API.
  useEffect(() => {
    loadIdentity()
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [token])

  /** The whole registration, from upload to saved record. */
  async function handleRegister() {
    setShowConfirm(false)
    setTxError(null)
    setTxHash(null)

    try {
      // ---- 1. Django: hash the document and store it on IPFS ----
      setTxStatus('preparing')

      // FormData is how a file is sent over HTTP. We deliberately do NOT set Content-Type:
      // the browser must add it itself, because it has to include the multipart boundary.
      const formData = new FormData()
      formData.append('document', file)
      formData.append('document_type', documentType)

      const prepared = await api.upload('/identities/prepare/', formData, token)

      // ---- 2. MetaMask: anchor the hash and CID on-chain ----
      setTxStatus('wallet')
      const contract = await getContract(token)

      // toBytes32 rejects a hash of the wrong length, so a truncated value fails loudly
      // here rather than being anchored wrongly and only surfacing at verification.
      const transaction = await contract.registerIdentity(
        toBytes32(prepared.document_hash),
        prepared.ipfs_cid,
      )

      // The transaction is now on the network but not yet mined.
      setTxStatus('submitted')
      setTxHash(transaction.hash)

      // tx.wait() resolves once it is included in a block. Until then the record does not
      // really exist, which is why we must not tell Django about it yet.
      await transaction.wait()

      // ---- 3. Django: verify it on-chain and save ----
      setTxStatus('confirming')
      await api.post('/identities/register/', {
        document_hash: prepared.document_hash,
        ipfs_cid: prepared.ipfs_cid,
        transaction_hash: transaction.hash,
        document_type: documentType,
      }, token)

      setTxStatus('confirmed')
      await loadIdentity()
    } catch (error) {
      // Choosing the right message matters, and the obvious version of this line is wrong.
      //
      //     setTxError(error?.message || describeContractError(error))   // BUG
      //
      // Almost every JavaScript error has a `message`, so that fallback would essentially
      // never run — and an ethers failure would put its raw internal dump on screen
      // ("could not coalesce error (error={ code: -32000 ...")). The UI brief forbids that.
      //
      // ApiError and WalletError are ours and already carry a sentence written for a user.
      // Anything else came from ethers or the chain and must be translated first.
      const friendly =
        error instanceof ApiError || error instanceof WalletError
          ? error.message
          : describeContractError(error)

      setTxError(friendly)
      setTxStatus('failed')
    }
  }

  function resetForm() {
    setTxStatus(null)
    setTxError(null)
    setTxHash(null)
    setFile(null)
  }

  // ---- rendering -----------------------------------------------------------------------

  if (loading) {
    return (
      <>
        <PageHeader title="My Identity" />
        <Card><LoadingState message="Loading your identity..." /></Card>
      </>
    )
  }

  if (loadError) {
    return (
      <>
        <PageHeader title="My Identity" />
        <Card><ErrorMessage message={loadError} onRetry={loadIdentity} /></Card>
      </>
    )
  }

  // -- Already registered: show the record ------------------------------------------------
  if (identity) {
    return (
      <>
        <PageHeader
          title="My Identity"
          description="Your identity document and its record on the blockchain."
        />

        <Card title="Identity">
          <DataRow label="Status"><StatusBadge status="verified" label="Registered" /></DataRow>
          <DataRow label="Wallet address">
            <HashDisplay value={identity.wallet_address} label="wallet address" />
          </DataRow>
          <DataRow label="Document">{identity.document_type || 'Identity document'}</DataRow>
          <DataRow label="Registered">
            {new Date(identity.created_at).toLocaleDateString('en-GB', {
              day: '2-digit', month: 'short', year: 'numeric',
            })}
          </DataRow>
        </Card>

        {/* Blockchain and storage details are real, but SECONDARY. The UI brief asks for an
            identity system that uses blockchain, not a blockchain explorer — so this sits
            below the identity itself rather than dominating the page. */}
        <div style={{ marginTop: 'var(--space-4)' }}>
          <Card title="Blockchain and storage">
            <DataRow label="Document hash">
              <HashDisplay value={identity.document_hash} label="document hash" chars={8} />
            </DataRow>
            <DataRow label="IPFS CID">
              <HashDisplay value={identity.ipfs_cid} label="IPFS CID" chars={8} />
            </DataRow>
            <DataRow label="Transaction">
              <HashDisplay value={identity.blockchain_tx_hash} label="transaction hash" chars={8} />
            </DataRow>
            <DataRow label="Network">Local Ethereum network (Ganache)</DataRow>
          </Card>
        </div>
      </>
    )
  }

  // -- Not registered: the registration form ----------------------------------------------
  return (
    <>
      <PageHeader
        title="My Identity"
        description="Register your identity to anchor it to the blockchain."
      />

      <Card>
        {txStatus ? (
          <>
            <TransactionStatus
              status={txStatus}
              transactionHash={txHash}
              error={txError}
              onRetry={resetForm}
            />

            {txStatus === 'confirmed' && (
              <div style={{ marginTop: 'var(--space-4)' }}>
                <Button variant="primary" onClick={loadIdentity}>View my identity</Button>
              </div>
            )}
          </>
        ) : (
          <>
            <EmptyState
              title="No identity registered"
              description="Upload an identity document to register. The document is stored on IPFS, and only its fingerprint is written to the blockchain — your personal data never goes on-chain."
            />

            <form
              style={{ maxWidth: '440px', margin: '0 auto' }}
              onSubmit={(event) => {
                event.preventDefault()
                setShowConfirm(true)
              }}
            >
              <Select
                label="Document type"
                value={documentType}
                onChange={(event) => setDocumentType(event.target.value)}
                options={DOCUMENT_TYPES}
              />

              <FileInput
                label="Identity document"
                accept=".pdf,.png,.jpg,.jpeg"
                onChange={(event) => setFile(event.target.files[0] || null)}
                hint="PDF or image, up to 10 MB."
              />

              <Button type="submit" variant="primary" disabled={!file}>
                Register Identity
              </Button>
            </form>
          </>
        )}
      </Card>

      {/* Confirmation before an irreversible action, as the UI brief requires. */}
      <Modal
        open={showConfirm}
        title="Register your identity?"
        onClose={() => setShowConfirm(false)}
        footer={
          <>
            <Button variant="secondary" onClick={() => setShowConfirm(false)}>Cancel</Button>
            <Button variant="primary" onClick={handleRegister}>Continue</Button>
          </>
        }
      >
        <p>
          Your document will be stored on IPFS and its fingerprint recorded on the blockchain.
        </p>
        <p>
          This cannot be undone — a wallet can only register one identity. MetaMask will ask
          you to confirm the transaction.
        </p>
      </Modal>
    </>
  )
}
