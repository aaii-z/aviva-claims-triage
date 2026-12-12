import { useEffect, useState, type ReactNode } from 'react'

import { api, ApiError } from '../api'
import { clock, money, percent } from '../format'
import {
  CAUSE_LABELS,
  LIABILITY_LABELS,
  type Assessment,
  type AuditEvent,
  type Claim,
  type Decision,
  type Status,
} from '../types'
import { BandBadge, StatusBadge } from './Badges'
import { DecisionForm } from './DecisionForm'

// Flags that question the suggestion itself (the rest are missing-evidence notes).
const INFO_FLAGS = new Set(['MISSING_COST', 'NO_PHOTOS'])

interface Props {
  claimId: string
  status: Status
  version: number // bumps when this claim changes, to re-fetch
  handler: string
  onDecided: () => void
}

interface Detail {
  claim: Claim
  assessment: Assessment | null
  audit: AuditEvent[]
  decisions: Decision[]
}

export function ClaimDetail({ claimId, status, version, handler, onDecided }: Props) {
  const [detail, setDetail] = useState<Detail | null>(null)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    let cancelled = false
    Promise.all([
      api.claim(claimId),
      api.assessment(claimId).catch((e) => (e instanceof ApiError && e.status === 404 ? null : Promise.reject(e))),
      api.audit(claimId),
      api.decisions(claimId),
    ])
      .then(([claim, assessment, audit, decisions]) => {
        if (!cancelled) {
          setDetail({ claim, assessment, audit, decisions })
          setError(null)
        }
      })
      .catch(() => !cancelled && setError('Could not load this claim.'))
    return () => {
      cancelled = true
    }
  }, [claimId, version])

  if (error) return <section className="panel detail error">{error}</section>
  if (!detail || detail.claim.claim_id !== claimId)
    return <section className="panel detail muted">Loading {claimId}…</section>

  const { claim, assessment, audit, decisions } = detail
  const s = assessment?.suggestion ?? null
  const conflicts = assessment?.flags.filter((f) => !INFO_FLAGS.has(f.code)) ?? []
  const notes = assessment?.flags.filter((f) => INFO_FLAGS.has(f.code)) ?? []
  const latest = decisions[0]
  const form = (
    <DecisionForm
      key={`${claimId}-${assessment?.id}-${decisions.length}`}
      claimId={claimId}
      suggestion={s}
      handler={handler}
      onDecided={onDecided}
    />
  )

  return (
    <section className="panel detail" aria-label={`Claim ${claimId}`}>
      <div className="panel-head">
        <h2>{claim.claim_id}</h2>
        <BandBadge band={assessment?.priority.band ?? null} score={assessment?.priority.score} />
        <StatusBadge status={status} />
      </div>
      <p className="muted small">
        Received {clock(claim.enol_timestamp)}, loss at {clock(claim.incident.loss_datetime)},{' '}
        {claim.incident.location}
      </p>

      <h3>What happened</h3>
      <blockquote>{highlight(claim.incident.circumstances_text, s?.evidence ?? [])}</blockquote>

      {assessment && (
        <>
          <h3>Why this priority</h3>
          <ul className="reasons">
            {assessment.priority.reasons.length ? (
              assessment.priority.reasons.map((r) => <li key={r}>{r}</li>)
            ) : (
              <li>No priority indicators</li>
            )}
          </ul>

          <h3>AI suggestion</h3>
          {s ? (
            <div className={`suggestion ${assessment.uncertain ? 'uncertain' : ''}`}>
              <div className="suggestion-main">
                <strong>{CAUSE_LABELS[s.cause_code]}</strong>, {LIABILITY_LABELS[s.liability]}
                <span className="muted small">
                  {' '}
                  <span title="Reported by the model itself, not a measured probability">
                    model-reported confidence {percent(s.confidence)} (uncalibrated)
                  </span>
                  ,{' '}
                  {assessment.source === 'llm' ? assessment.model : 'keyword rules (model unavailable)'}
                </span>
              </div>
              {s.rationale && <p>{s.rationale}</p>}
              {assessment.uncertain && (
                <p className="warn-text">
                  <strong>Uncertain: check carefully before deciding.</strong>
                </p>
              )}
            </div>
          ) : (
            <p className="warn-text">No suggestion: this claim needs a full manual review.</p>
          )}

          {conflicts.length > 0 && (
            <ul className="flags">
              {conflicts.map((f) => (
                <li key={f.code} className="flag-warn">
                  {f.message}
                </li>
              ))}
            </ul>
          )}
          {notes.length > 0 && (
            <ul className="flags">
              {notes.map((f) => (
                <li key={f.code}>{f.message}</li>
              ))}
            </ul>
          )}
        </>
      )}

      <h3>Claim facts</h3>
      <dl className="facts">
        <Fact label="Vulnerable customer" value={yes(claim.customer.vulnerability_flag)} alert={claim.customer.vulnerability_flag} />
        <Fact
          label="Injury"
          value={
            claim.bodily_injury.present
              ? `Yes (${claim.bodily_injury.reported_by.replace('_', ' ') || 'unspecified'})${claim.bodily_injury.medical_attention_sought ? ', medical attention' : ''}`
              : claim.third_party.injury_indicated
                ? 'Third party indicates injury'
                : 'No'
          }
          alert={claim.bodily_injury.present || claim.third_party.injury_indicated}
        />
        <Fact
          label="Third party"
          value={
            claim.third_party.present
              ? `${claim.third_party.insurer ?? 'Insurer unknown'}, ${claim.third_party.number_of_vehicles} vehicle(s)${claim.third_party.represented ? ', has solicitor' : ''}`
              : 'None'
          }
        />
        <Fact label="Vehicle" value={`${claim.vehicle.make} ${claim.vehicle.model} ${claim.vehicle.year}${claim.vehicle.commercial_use ? ', commercial' : ''}`} />
        <Fact label="Drivable" value={yes(claim.vehicle.drivable)} alert={!claim.vehicle.drivable} />
        <Fact label="Damage" value={claim.damage.areas.join(', ')} />
        <Fact label="Estimated cost" value={money(claim.damage.estimated_repair_cost_gbp)} />
        <Fact label="Police reported" value={yes(claim.incident.police_reported)} />
        <Fact label="Photos" value={String(claim.attachments.length)} />
        <Fact label="Cover" value={claim.policy.cover_type} />
      </dl>

      <h3>Decision</h3>
      {latest && (
        <p className="decided">
          {latest.agreed ? 'Confirmed' : 'Overridden'} by {latest.handler} at {clock(latest.decided_at)}:{' '}
          {CAUSE_LABELS[latest.cause_code]}, {LIABILITY_LABELS[latest.liability]}
          {latest.reason && <span className="muted"> ("{latest.reason}")</span>}
        </p>
      )}
      {status === 'new' ? (
        <p className="muted">Waiting for triage…</p>
      ) : latest ? (
        <details>
          <summary className="link-like">Change this decision</summary>
          {form}
        </details>
      ) : (
        form
      )}

      <details className="audit">
        <summary>Audit trail ({audit.length} events)</summary>
        <ol>
          {audit.map((e, i) => (
            <li key={i}>
              <span className="muted small">{clock(e.at)}</span> <strong>{e.event_type}</strong> by {e.actor}
              {e.event_type === 'triage.completed' && Array.isArray(e.details.trace) && (
                <ul className="trace">
                  {(e.details.trace as string[]).map((line) => (
                    <li key={line}>{line}</li>
                  ))}
                </ul>
              )}
              {typeof e.details.reason === 'string' && <div className="muted">"{e.details.reason}"</div>}
            </li>
          ))}
        </ol>
      </details>
    </section>
  )
}

function Fact({ label, value, alert = false }: { label: string; value: string; alert?: boolean }) {
  return (
    <>
      <dt>{label}</dt>
      <dd className={alert ? 'alert-text' : ''}>{value}</dd>
    </>
  )
}

const yes = (v: boolean) => (v ? 'Yes' : 'No')

/** Mark the evidence quotes the model gave inside the original text. */
function highlight(text: string, quotes: string[]): ReactNode[] {
  const lower = text.toLowerCase()
  const ranges = quotes
    .map((q) => q.trim().replace(/[.]$/, '').toLowerCase())
    .filter(Boolean)
    .map((q) => [lower.indexOf(q), q.length] as const)
    .filter(([start]) => start >= 0)
    .sort((a, b) => a[0] - b[0])
  const out: ReactNode[] = []
  let at = 0
  for (const [start, length] of ranges) {
    if (start < at) continue // overlapping quote
    out.push(text.slice(at, start), <mark key={start}>{text.slice(start, start + length)}</mark>)
    at = start + length
  }
  out.push(text.slice(at))
  return out
}
