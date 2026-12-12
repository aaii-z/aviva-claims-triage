import { describe, expect, it } from 'vitest'

import { mergeClaim } from './queue'
import type { ClaimSummary } from './types'

function claim(id: string, changes: Partial<ClaimSummary> = {}): ClaimSummary {
  return {
    claim_id: id,
    received_at: `2026-03-23T08:${id.padStart(2, '0')}:00+00:00`,
    status: 'new',
    location: 'Norwich',
    vulnerable: false,
    injury: false,
    represented: false,
    drivable: true,
    commercial: false,
    tp_insurer: null,
    estimated_cost_gbp: null,
    priority_score: null,
    priority_band: null,
    cause_code: null,
    liability: null,
    uncertain: null,
    ...changes,
  }
}

const ids = (q: ClaimSummary[]) => q.map((c) => c.claim_id)

describe('mergeClaim', () => {
  it('orders by band, then score, then oldest; untriaged last', () => {
    let q: ClaimSummary[] = []
    q = mergeClaim(q, claim('1'))
    q = mergeClaim(q, claim('2', { priority_band: 'P2', priority_score: 45 }))
    q = mergeClaim(q, claim('3', { priority_band: 'P1', priority_score: 40 })) // floor rule
    q = mergeClaim(q, claim('4', { priority_band: 'P2', priority_score: 55 }))
    q = mergeClaim(q, claim('5', { priority_band: 'P2', priority_score: 55 }))
    expect(ids(q)).toEqual(['3', '4', '5', '2', '1'])
  })

  it('replaces an updated claim instead of adding it twice', () => {
    let q = mergeClaim([], claim('1'))
    q = mergeClaim(q, claim('2', { priority_band: 'P3', priority_score: 25 }))
    q = mergeClaim(q, claim('1', { status: 'triaged', priority_band: 'P1', priority_score: 80 }))
    expect(ids(q)).toEqual(['1', '2'])
    expect(q[0].status).toBe('triaged')
  })
})
