import type { Band, Status } from '../types'

export function BandBadge({ band, score }: { band: Band | null; score?: number | null }) {
  if (!band) return <span className="band band-none">Triage…</span>
  return (
    <span className={`band band-${band}`} title={`Priority ${band}, score ${score ?? '–'}`}>
      {band}
      {score !== undefined && score !== null && <small>{score}</small>}
    </span>
  )
}

export function StatusBadge({ status }: { status: Status }) {
  const label = { new: 'New', triaged: 'To review', decided: 'Decided' }[status]
  return <span className={`status status-${status}`}>{label}</span>
}

export function Chip({ tone = 'plain', children }: { tone?: 'plain' | 'warn' | 'alert'; children: string }) {
  return <span className={`chip chip-${tone}`}>{children}</span>
}
