import type {
  Answer,
  Assessment,
  AuditEvent,
  CauseCode,
  Claim,
  ClaimSummary,
  Decision,
  FeedStatus,
  Liability,
  Workload,
} from './types'

export class ApiError extends Error {
  readonly status: number

  constructor(status: number, message: string) {
    super(message)
    this.status = status
  }
}

async function request<T>(path: string, body?: unknown): Promise<T> {
  const response = await fetch(path, {
    method: body === undefined ? 'GET' : 'POST',
    headers: body === undefined ? undefined : { 'Content-Type': 'application/json' },
    body: body === undefined ? undefined : JSON.stringify(body),
  })
  if (!response.ok) {
    const payload = await response.json().catch(() => null)
    throw new ApiError(response.status, errorMessage(payload) ?? response.statusText)
  }
  return response.json() as Promise<T>
}

// FastAPI sends a string for our own errors and a list for validation errors.
function errorMessage(payload: { detail?: unknown } | null): string | null {
  const detail = payload?.detail
  if (typeof detail === 'string') return detail
  if (Array.isArray(detail)) return detail.map((d: { msg?: string }) => d.msg).join('; ')
  return null
}

export const api = {
  claims: () => request<ClaimSummary[]>('/api/claims'),
  claim: (id: string) => request<Claim>(`/api/claims/${id}`),
  assessment: (id: string) => request<Assessment>(`/api/claims/${id}/assessment`),
  audit: (id: string) => request<AuditEvent[]>(`/api/claims/${id}/audit`),
  decisions: (id: string) => request<Decision[]>(`/api/claims/${id}/decisions`),
  decide: (
    id: string,
    body: { handler: string; cause_code: CauseCode; liability: Liability; reason?: string },
  ) => request<Decision>(`/api/claims/${id}/decision`, body),
  workload: () => request<Workload>('/api/workload'),
  ask: (question: string) => request<Answer>('/api/questions', { question }),
  feedStatus: () => request<FeedStatus>('/api/feed'),
  play: () => request<FeedStatus>('/api/feed/play', {}),
  pause: () => request<FeedStatus>('/api/feed/pause', {}),
  setSpeed: (speed: number) => request<FeedStatus>('/api/feed/speed', { speed }),
}
