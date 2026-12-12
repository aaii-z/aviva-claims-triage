import { percent } from '../format'
import type { Workload } from '../types'

export function WorkloadBar({ workload }: { workload: Workload | null }) {
  if (!workload) return <section className="workload muted">Loading workload…</section>
  const open = (workload.by_status.new ?? 0) + (workload.by_status.triaged ?? 0)
  const maxHour = Math.max(1, ...workload.per_hour.map((h) => h.received))
  const ai = workload.ai

  return (
    <section className="workload" aria-label="Workload overview">
      <Stat label="Open" value={open} />
      <Stat label="Open P1" value={workload.open_by_band.P1 ?? 0} tone="alert" />
      <Stat label="Open P2" value={workload.open_by_band.P2 ?? 0} />
      <Stat label="Uncertain" value={workload.open_uncertain} tone="warn" />
      <Stat label="Decided" value={workload.decisions} />
      <Stat
        label="Agreed with AI"
        value={percent(workload.agreement_rate)}
        hint="Share of decisions that confirmed the suggestion"
      />

      <div className="stat hours" title="Claims received per hour (decided in dark)">
        <span className="stat-label">Per hour</span>
        <div className="bars">
          {workload.per_hour.map((h) => (
            <div key={h.hour} className="bar" aria-label={`${h.hour}:00 ${h.received} received, ${h.decided} decided`}>
              <div className="bar-received" style={{ height: `${(h.received / maxHour) * 100}%` }}>
                <div className="bar-decided" style={{ height: `${h.received ? (h.decided / h.received) * 100 : 0}%` }} />
              </div>
              <span>{h.hour}</span>
            </div>
          ))}
        </div>
      </div>

      <div className="stat ai" title="LLM monitoring">
        <span className="stat-label">AI</span>
        <span>
          {ai.llm_calls} calls, {ai.failed_calls} failed
        </span>
        {ai.mode === 'live' ? (
          <span>
            ${ai.total_cost_usd.toFixed(3)}, {ai.mean_latency_ms ? Math.round(ai.mean_latency_ms) : 0} ms avg
          </span>
        ) : (
          <span>{ai.mode === 'replay' ? 'replay: saved replies, no model cost' : 'test stub, no model'}</span>
        )}
        <span>fallback {percent(ai.fallback_share)}</span>
      </div>
    </section>
  )
}

function Stat({ label, value, tone, hint }: { label: string; value: number | string; tone?: string; hint?: string }) {
  return (
    <div className={`stat ${tone ?? ''}`} title={hint}>
      <span className="stat-label">{label}</span>
      <span className="stat-value">{value}</span>
    </div>
  )
}
