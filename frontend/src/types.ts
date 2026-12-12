// Mirrors the backend Pydantic models (see /docs on the API for the full schema).

export type Band = 'P1' | 'P2' | 'P3' | 'P4'
export type Status = 'new' | 'triaged' | 'decided'
export type Liability = 'FAULT' | 'NON_FAULT' | 'SPLIT'
export type CauseCode =
  | 'REAR_END'
  | 'JUNCTION_TURNING'
  | 'LANE_CHANGE_OVERTAKING'
  | 'SIDE_SWIPE'
  | 'PARKED_STATIONARY'
  | 'REVERSING'
  | 'LOSS_OF_CONTROL'
  | 'MULTI_VEHICLE'
  | 'PEDESTRIAN_CYCLIST'
  | 'MALICIOUS_HIT_AND_RUN'

export const CAUSE_LABELS: Record<CauseCode, string> = {
  REAR_END: 'Rear-end collision',
  JUNCTION_TURNING: 'Junction or turning',
  LANE_CHANGE_OVERTAKING: 'Lane change / overtaking',
  SIDE_SWIPE: 'Side-swipe',
  PARKED_STATIONARY: 'Parked or stationary vehicle hit',
  REVERSING: 'Reversing',
  LOSS_OF_CONTROL: 'Loss of control',
  MULTI_VEHICLE: 'Multi-vehicle',
  PEDESTRIAN_CYCLIST: 'Pedestrian or cyclist',
  MALICIOUS_HIT_AND_RUN: 'Malicious damage / hit-and-run',
}

export const LIABILITY_LABELS: Record<Liability, string> = {
  FAULT: 'Fault',
  NON_FAULT: 'Non-fault',
  SPLIT: 'Split',
}

export interface ClaimSummary {
  claim_id: string
  received_at: string
  status: Status
  location: string
  vulnerable: boolean
  injury: boolean
  represented: boolean
  drivable: boolean
  commercial: boolean
  tp_insurer: string | null
  estimated_cost_gbp: number | null
  priority_score: number | null
  priority_band: Band | null
  cause_code: CauseCode | null
  liability: Liability | null
  uncertain: boolean | null
}

export interface Claim {
  claim_id: string
  enol_timestamp: string
  policy: { policy_number: string; brand: string; cover_type: string }
  customer: { vulnerability_flag: boolean }
  incident: {
    loss_datetime: string
    location: string
    circumstances_text: string
    police_reported: boolean
    police_report_reference: string | null
  }
  vehicle: { make: string; model: string; year: number; commercial_use: boolean; drivable: boolean }
  third_party: {
    present: boolean
    represented: boolean
    insurer: string | null
    number_of_vehicles: number
    injury_indicated: boolean
  }
  bodily_injury: {
    present: boolean
    reported_by: string
    details: string
    medical_attention_sought: boolean
  }
  damage: { areas: string[]; estimated_repair_cost_gbp: number | null }
  attachments: { type: string; description: string }[]
}

export interface Suggestion {
  cause_code: CauseCode
  liability: Liability
  confidence: number
  evidence: string[]
  rationale: string
}

export interface Flag {
  code: string
  message: string
}

export interface Assessment {
  id: number
  claim_id: string
  suggestion: Suggestion | null
  source: 'llm' | 'rules_fallback' | 'none'
  uncertain: boolean
  flags: Flag[]
  priority: { score: number; band: Band; reasons: string[] }
  model: string | null
  prompt_version: string | null
  trace: string[]
}

export interface Decision {
  id: number
  decided_at: string
  handler: string
  cause_code: CauseCode
  liability: Liability
  agreed: boolean
  reason: string | null
}

export interface AuditEvent {
  at: string
  actor: string
  event_type: string
  details: Record<string, unknown>
}

export interface Workload {
  total: number
  by_status: Partial<Record<Status, number>>
  open_by_band: Partial<Record<Band, number>>
  open_uncertain: number
  decisions: number
  agreement_rate: number | null
  per_hour: { hour: string; received: number; decided: number }[]
  ai: {
    llm_calls: number
    failed_calls: number
    fallback_share: number | null
    total_cost_usd: number
    mean_latency_ms: number | null
    mode: 'live' | 'replay' | 'fake'
  }
}

export interface FeedStatus {
  playing: boolean
  speed: number
  sent: number
  total: number
}

export interface QuerySpec {
  interpretation: string
  unsupported: boolean
  unsupported_reason: string | null
  filters: Record<string, unknown>
  group_by: string
  metric: string
  sort: string
  limit: number
}

export interface Answer {
  question: string
  answer: string
  spec: QuerySpec | null
  result: {
    total_matching: number
    aggregate: number | null
    groups: { key: string | null; value: number | null }[]
    claims: ClaimSummary[]
  } | null
}

export interface LiveEvent {
  type: 'claim.received' | 'claim.updated'
  claim_id: string
  data: ClaimSummary
}
