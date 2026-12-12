import { type FormEvent, useState } from 'react'

import { api, ApiError } from '../api'
import {
  CAUSE_LABELS,
  LIABILITY_LABELS,
  type CauseCode,
  type Liability,
  type Suggestion,
} from '../types'

const MIN_REASON = 10

interface Props {
  claimId: string
  suggestion: Suggestion | null
  handler: string
  onDecided: () => void
}

export function DecisionForm({ claimId, suggestion, handler, onDecided }: Props) {
  const [cause, setCause] = useState<CauseCode | ''>(suggestion?.cause_code ?? '')
  const [liability, setLiability] = useState<Liability | ''>(suggestion?.liability ?? '')
  const [reason, setReason] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [saving, setSaving] = useState(false)

  const agrees =
    suggestion !== null && cause === suggestion.cause_code && liability === suggestion.liability
  const reasonOk = agrees || reason.trim().length >= MIN_REASON
  const canSubmit = handler.trim() !== '' && cause !== '' && liability !== '' && reasonOk && !saving

  const submit = async (e: FormEvent) => {
    e.preventDefault()
    if (!canSubmit) return
    setSaving(true)
    setError(null)
    try {
      await api.decide(claimId, {
        handler: handler.trim(),
        cause_code: cause,
        liability,
        reason: reason.trim() || undefined,
      })
      setReason('')
      onDecided()
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Could not save the decision.')
    } finally {
      setSaving(false)
    }
  }

  return (
    <form className="decision" onSubmit={submit}>
      <div className="row">
        <label>
          Cause code
          <select value={cause} onChange={(e) => setCause(e.target.value as CauseCode)}>
            <option value="" disabled>
              Choose…
            </option>
            {Object.entries(CAUSE_LABELS).map(([code, label]) => (
              <option key={code} value={code}>
                {label}
                {code === suggestion?.cause_code ? ' (suggested)' : ''}
              </option>
            ))}
          </select>
        </label>
        <label>
          Liability
          <select value={liability} onChange={(e) => setLiability(e.target.value as Liability)}>
            <option value="" disabled>
              Choose…
            </option>
            {Object.entries(LIABILITY_LABELS).map(([code, label]) => (
              <option key={code} value={code}>
                {label}
                {code === suggestion?.liability ? ' (suggested)' : ''}
              </option>
            ))}
          </select>
        </label>
      </div>

      {!agrees && (
        <label>
          Why are you changing the suggestion? (required, {MIN_REASON}+ characters)
          <textarea value={reason} onChange={(e) => setReason(e.target.value)} rows={2} maxLength={1000} />
        </label>
      )}

      {handler.trim() === '' && <p className="hint">Enter your name in the header to decide.</p>}
      {error && (
        <p className="error" role="alert">
          {error}
        </p>
      )}

      <button type="submit" className="primary" disabled={!canSubmit}>
        {saving ? 'Saving…' : agrees ? 'Confirm suggestion' : 'Submit override'}
      </button>
    </form>
  )
}
