import { useState, type FormEvent } from 'react'

import { api } from '../api'
import { money } from '../format'
import type { Answer } from '../types'
import { BandBadge } from './Badges'

const EXAMPLES = [
  'Show claims where the recommended liability outcome is uncertain',
  'High-value claims with Hastings this morning',
  'How many uncertain claims per cause code?',
]

export function QuestionBox({ onSelect }: { onSelect: (claimId: string) => void }) {
  const [question, setQuestion] = useState('')
  const [answer, setAnswer] = useState<Answer | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const ask = async (q: string) => {
    if (!q.trim()) return
    setQuestion(q)
    setBusy(true)
    setError(null)
    try {
      setAnswer(await api.ask(q))
    } catch {
      setError('The question service is not available right now.')
    } finally {
      setBusy(false)
    }
  }

  const onSubmit = (e: FormEvent) => {
    e.preventDefault()
    void ask(question)
  }

  const filters = Object.entries(answer?.spec?.filters ?? {}).filter(([, v]) => v !== null)

  return (
    <section className="panel ask" aria-label="Ask about the claims">
      <form onSubmit={onSubmit} className="ask-form">
        <label htmlFor="question" className="visually-hidden">
          Ask a question about the claims
        </label>
        <input
          id="question"
          value={question}
          onChange={(e) => setQuestion(e.target.value)}
          placeholder='Ask about the claims, e.g. "P1 claims with an injury"'
          maxLength={500}
        />
        <button type="submit" className="primary" disabled={busy || !question.trim()}>
          {busy ? 'Asking…' : 'Ask'}
        </button>
      </form>
      <div className="examples">
        {EXAMPLES.map((q) => (
          <button key={q} type="button" className="link" onClick={() => void ask(q)}>
            {q}
          </button>
        ))}
      </div>

      <div aria-live="polite">
        {error && <p className="error">{error}</p>}
        {answer && (
          <div className="answer">
            <p className="answer-text">{answer.answer}</p>
            {answer.spec && !answer.spec.unsupported && (
              <p className="muted small">
                Read as: {answer.spec.interpretation}{' '}
                {filters.map(([k, v]) => (
                  <code key={k}>
                    {k}={Array.isArray(v) ? v.join('|') : String(v)}
                  </code>
                ))}
                {answer.spec.group_by !== 'none' && <code>group_by={answer.spec.group_by}</code>}
                {answer.spec.metric !== 'count' && <code>metric={answer.spec.metric}</code>}
              </p>
            )}
            {answer.result && answer.result.claims.length > 0 && answer.spec?.group_by === 'none' && (
              <ul className="answer-claims">
                {answer.result.claims.map((c) => (
                  <li key={c.claim_id}>
                    <button type="button" className="link" onClick={() => onSelect(c.claim_id)}>
                      <BandBadge band={c.priority_band} /> {c.claim_id}, {c.location},{' '}
                      {money(c.estimated_cost_gbp)}
                      {c.tp_insurer ? `, ${c.tp_insurer}` : ''}
                    </button>
                  </li>
                ))}
              </ul>
            )}
          </div>
        )}
      </div>
    </section>
  )
}
