import HashDisplay from './HashDisplay'
import './TransactionStatus.css'

/**
 * TransactionStatus — the progress of a blockchain transaction.
 *
 * WHY DOES THIS DESERVE ITS OWN COMPONENT?
 *   Because four different workflows need exactly the same thing: registering an identity,
 *   issuing a credential, granting access and revoking it. Writing these states four times
 *   would guarantee they drift apart.
 *
 * THE STATES, AND WHY EACH ONE IS SHOWN SEPARATELY
 *
 *       preparing   Django is hashing the document and storing it on IPFS
 *       wallet      MetaMask is open, waiting for the user to approve
 *       submitted   the transaction is on the network, waiting to be mined
 *       confirming  it is mined; Django is checking it and saving the record
 *       confirmed   done
 *       failed      something went wrong
 *
 *   The UI brief is explicit that we must not pretend a blockchain transaction is instant.
 *   These stages mean genuinely different things to the user: "wallet" is a prompt to go and
 *   look at the MetaMask window, while "submitted" means there is nothing to do but wait. A
 *   single spinner would leave someone staring at a frozen screen not knowing which.
 */

const STEPS = [
  { key: 'preparing', label: 'Preparing document', hint: 'Calculating the fingerprint and storing the document.' },
  { key: 'wallet', label: 'Waiting for your wallet', hint: 'Please confirm the transaction in MetaMask.' },
  { key: 'submitted', label: 'Transaction submitted', hint: 'Waiting for the network to include it in a block.' },
  { key: 'confirming', label: 'Confirming', hint: 'Verifying the transaction on the blockchain.' },
  { key: 'confirmed', label: 'Confirmed', hint: 'The record is now on the blockchain.' },
]

export default function TransactionStatus({ status, transactionHash, error, onRetry }) {
  if (!status) return null

  if (status === 'failed') {
    return (
      // role="alert" so a screen reader announces the failure immediately.
      <div className="tx tx--failed" role="alert">
        <h3 className="tx__title">Transaction failed</h3>
        <p className="tx__message">{error || 'The blockchain transaction was not completed.'}</p>
        {onRetry && (
          <button type="button" className="btn btn--secondary" onClick={onRetry}>
            Try again
          </button>
        )}
      </div>
    )
  }

  const currentIndex = STEPS.findIndex((step) => step.key === status)

  return (
    // role="status" is the polite form: announced when convenient, without interrupting.
    <div className="tx" role="status">
      <ol className="tx__steps">
        {STEPS.map((step, index) => {
          // Each step is one of three things, and each is shown with a SYMBOL as well as a
          // colour, so the state is never conveyed by colour alone.
          const state =
            index < currentIndex ? 'done' : index === currentIndex ? 'active' : 'pending'

          return (
            <li key={step.key} className={`tx__step tx__step--${state}`}>
              <span className="tx__marker" aria-hidden="true">
                {state === 'done' ? '✓' : state === 'active' ? '•' : '○'}
              </span>
              <span className="tx__label">
                {step.label}
                {/* Only the current step explains itself — showing every hint at once
                    would be a wall of text. */}
                {state === 'active' && <span className="tx__hint">{step.hint}</span>}
              </span>
            </li>
          )
        })}
      </ol>

      {transactionHash && (
        <div className="tx__receipt">
          <span className="tx__receipt-label">Transaction</span>
          <HashDisplay value={transactionHash} label="transaction hash" />
        </div>
      )}
    </div>
  )
}
