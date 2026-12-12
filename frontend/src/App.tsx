import { useEffect, useState } from 'react'

import { ClaimDetail } from './components/ClaimDetail'
import { ClaimQueue } from './components/ClaimQueue'
import { Header } from './components/Header'
import { QuestionBox } from './components/QuestionBox'
import { WorkloadBar } from './components/WorkloadBar'
import { useLiveClaims, useWorkload } from './hooks'

export default function App() {
  const { claims, connected, lastEvent, versions, announcement } = useLiveClaims()
  const [selectedId, setSelectedId] = useState<string | null>(null)
  const [handler, setHandler] = useState(() => localStorage.getItem('handler') ?? '')
  const [decidedCount, setDecidedCount] = useState(0) // refreshes workload after our own decisions
  const workload = useWorkload(lastEvent, decidedCount)

  useEffect(() => localStorage.setItem('handler', handler), [handler])

  const selected = claims.find((c) => c.claim_id === selectedId) ?? null

  return (
    <div className="app">
      <Header
        connected={connected}
        handler={handler}
        onHandlerChange={setHandler}
        claimsSeen={claims.length}
        llmMode={workload?.ai.mode}
      />
      <WorkloadBar workload={workload} />
      <QuestionBox onSelect={setSelectedId} />
      <main className="main">
        <ClaimQueue
          claims={claims}
          selectedId={selectedId}
          onSelect={setSelectedId}
          flashId={lastEvent?.claim_id ?? null}
        />
        {selected ? (
          <ClaimDetail
            claimId={selected.claim_id}
            status={selected.status}
            version={versions[selected.claim_id] ?? 0}
            handler={handler}
            onDecided={() => setDecidedCount((n) => n + 1)}
          />
        ) : (
          <section className="panel detail muted">Select a claim to review it.</section>
        )}
      </main>
      <div className="visually-hidden" aria-live="polite">
        {announcement}
      </div>
    </div>
  )
}
