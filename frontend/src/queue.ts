import type { ClaimSummary } from './types'

// Same order as the server: band (P1 first, untriaged last), then score, then oldest.
export function compareClaims(a: ClaimSummary, b: ClaimSummary): number {
  const band = (c: ClaimSummary) => c.priority_band ?? 'P9'
  if (band(a) !== band(b)) return band(a) < band(b) ? -1 : 1
  const score = (b.priority_score ?? -1) - (a.priority_score ?? -1)
  if (score !== 0) return score
  return a.received_at.localeCompare(b.received_at)
}

// Add a new claim or replace an existing one, keeping the queue in order.
export function mergeClaim(queue: ClaimSummary[], claim: ClaimSummary): ClaimSummary[] {
  return [...queue.filter((c) => c.claim_id !== claim.claim_id), claim].sort(compareClaims)
}
