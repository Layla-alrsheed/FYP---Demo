import { DataRow } from './Card'
import HashDisplay from './HashDisplay'
import { formatDateTime } from '../../lib/format'
import './VerificationResult.css'

/**
 * VerificationResult — the outcome of a verification.
 *
 * THE UI BRIEF CALLS THIS "ONE OF THE MOST IMPORTANT SCREENS IN THE ENTIRE PROJECT", and it
 * is right: it is the moment the whole system delivers its answer. So the result must be
 * unmissable and impossible to misread.
 *
 * HOW EACH OUTCOME IS MADE UNAMBIGUOUS
 *   Every result carries a SYMBOL, a HEADLINE IN WORDS, and a plain-language explanation —
 *   in addition to colour. Read in black and white, or by someone who cannot distinguish red
 *   from green, "✕ IDENTITY NOT VERIFIED" is still completely clear. Colour alone would fail
 *   roughly 1 in 12 men, and red/green is precisely the pair most often confused.
 *
 * WHY EACH FAILURE EXPLAINS ITSELF DIFFERENTLY
 *   "Not verified" and "access denied" mean completely different things, and the verifier
 *   needs to know which. One says the document may have been altered; the other says they
 *   simply have no permission and should ask the holder. A single generic "failed" would
 *   leave them unable to act.
 */

const RESULTS = {
  VERIFIED: {
    tone: 'success',
    symbol: '✓',
    headline: 'CREDENTIAL VERIFIED',
  },
  NOT_VERIFIED: {
    tone: 'error',
    symbol: '✕',
    headline: 'CREDENTIAL NOT VERIFIED',
  },
  ACCESS_DENIED: {
    tone: 'neutral',
    symbol: '—',
    headline: 'ACCESS DENIED',
  },
  CREDENTIAL_INVALID: {
    tone: 'error',
    symbol: '✕',
    headline: 'CREDENTIAL INVALID',
  },
  CREDENTIAL_REVOKED: {
    tone: 'warning',
    symbol: '⚠',
    headline: 'CREDENTIAL REVOKED',
  },
}

export default function VerificationResult({ result, onVerifyAnother }) {
  if (!result) return null

  const config = RESULTS[result.result] || RESULTS.NOT_VERIFIED

  return (
    // role="status" so the outcome is announced to a screen reader when it appears — the
    // result is the whole point of the page, and it must not be silent.
    <div className={`vresult vresult--${config.tone}`} role="status">
      <div className="vresult__banner">
        <span className="vresult__symbol" aria-hidden="true">{config.symbol}</span>
        <div>
          <h2 className="vresult__headline">{config.headline}</h2>
          <p className="vresult__reason">{result.reason}</p>
        </div>
      </div>

      {/* Supporting facts, shown only when there is something real to show. A failed
          verification deliberately reveals nothing about the holder's credential. */}
      {result.verified && (
        <div className="vresult__details">
          <DataRow label="Holder">
            {/* The holder's name is shown only on a SUCCESSFUL result, and only because the
                holder granted this verifier access. A failed verification reveals nothing
                about them — see the `result.verified` guard around this whole block. */}
            {result.holder_name && <div className="cell-name">{result.holder_name}</div>}
            <HashDisplay value={result.holder_address} label="holder address" />
          </DataRow>
          <DataRow label="Credential">{result.credential_type}</DataRow>
          <DataRow label="Issuer">
            {result.issuer_name ? (
              <>
                <div className="cell-name">{result.issuer_name}</div>
                {/* "Government" or "Company". This is the single most useful fact about an
                    issuer a verifier is being asked to trust, so it is shown next to the
                    name rather than left in a detail panel. */}
                {result.issuer_type && (
                  <div className="text-secondary text-sm">{result.issuer_type}</div>
                )}
              </>
            ) : (
              <HashDisplay value={result.issuer_address} label="issuer address" />
            )}
          </DataRow>
          <DataRow label="Verified at">{formatDateTime(new Date().toISOString())}</DataRow>
          <DataRow label="Credential hash">
            <HashDisplay value={result.credential_hash} label="credential hash" chars={8} />
          </DataRow>
          <DataRow label="Blockchain transaction">
            <HashDisplay value={result.blockchain_tx_hash} label="transaction hash" chars={8} />
          </DataRow>
        </div>
      )}

      {onVerifyAnother && (
        <div className="vresult__actions">
          <button type="button" className="btn btn--secondary" onClick={onVerifyAnother}>
            Verify another credential
          </button>
        </div>
      )}
    </div>
  )
}
