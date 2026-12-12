import { useState } from 'react'

import { clock, money } from '../format'
import { CAUSE_LABELS, LIABILITY_LABELS, type ClaimSummary } from '../types'
import { BandBadge, Chip, StatusBadge } from './Badges'

type View = 'open' | 'decided' | 'all'

interface Props {
  claims: ClaimSummary[]
  selectedId: string | null
  onSelect: (claimId: string) => void
  flashId: string | null
}

export function ClaimQueue({ claims, selectedId, onSelect, flashId }: Props) {
  const [view, setView] = useState<View>('open')
  const shown = claims.filter((c) =>
    view === 'all' ? true : view === 'decided' ? c.status === 'decided' : c.status !== 'decided',
  )
  const count = (v: View) =>
    v === 'all' ? claims.length : claims.filter((c) => (v === 'decided') === (c.status === 'decided')).length

  return (
    <section className="panel queue" aria-label="Claim queue">
      <div className="panel-head">
        <h2>Queue</h2>
        <div className="tabs" role="tablist">
          {(['open', 'decided', 'all'] as View[]).map((v) => (
            <button
              key={v}
              type="button"
              role="tab"
              aria-selected={view === v}
              className={view === v ? 'active' : ''}
              onClick={() => setView(v)}
            >
              {v[0].toUpperCase() + v.slice(1)} ({count(v)})
            </button>
          ))}
        </div>
      </div>

      {shown.length === 0 ? (
        <p className="muted empty">No claims yet. Start the feed to receive claims.</p>
      ) : (
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Priority</th>
                <th>Claim</th>
                <th>Suggested cause / liability</th>
                <th>Indicators</th>
                <th>Cost</th>
                <th>Status</th>
              </tr>
            </thead>
            <tbody>
              {shown.map((c) => (
                <tr
                  key={c.claim_id}
                  tabIndex={0}
                  aria-selected={c.claim_id === selectedId}
                  className={[
                    c.claim_id === selectedId ? 'selected' : '',
                    c.claim_id === flashId ? 'flash' : '',
                  ].join(' ')}
                  onClick={() => onSelect(c.claim_id)}
                  onKeyDown={(e) => {
                    if (e.key === 'Enter' || e.key === ' ') {
                      e.preventDefault()
                      onSelect(c.claim_id)
                    }
                  }}
                >
                  <td>
                    <BandBadge band={c.priority_band} score={c.priority_score} />
                  </td>
                  <td>
                    <strong>{c.claim_id}</strong>
                    <div className="muted small">
                      {clock(c.received_at)}, {c.location}
                    </div>
                  </td>
                  <td>
                    {c.cause_code ? CAUSE_LABELS[c.cause_code] : '–'}
                    <div className="muted small">
                      {c.liability ? LIABILITY_LABELS[c.liability] : ''}
                      {c.uncertain && <Chip tone="warn">Uncertain</Chip>}
                    </div>
                  </td>
                  <td>
                    <div className="chips">
                      {c.vulnerable && <Chip tone="alert">Vulnerable</Chip>}
                      {c.injury && <Chip tone="alert">Injury</Chip>}
                      {c.represented && <Chip>Solicitor</Chip>}
                      {!c.drivable && <Chip>Not drivable</Chip>}
                      {c.commercial && <Chip>Commercial</Chip>}
                    </div>
                  </td>
                  <td>{money(c.estimated_cost_gbp)}</td>
                  <td>
                    <StatusBadge status={c.status} />
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  )
}
