import { useEffect, useState } from 'react'

import { api } from './api'
import { compareClaims, mergeClaim } from './queue'
import type { ClaimSummary, LiveEvent, Workload } from './types'

/** The claim queue: fetched once over REST, then kept up to date by WebSocket events. */
export function useLiveClaims() {
  const [claims, setClaims] = useState<ClaimSummary[]>([])
  const [connected, setConnected] = useState(false)
  const [lastEvent, setLastEvent] = useState<LiveEvent | null>(null)
  // Bumped per claim on each event, so an open detail panel knows to re-fetch.
  const [versions, setVersions] = useState<Record<string, number>>({})
  const [announcement, setAnnouncement] = useState('')

  useEffect(() => {
    let socket: WebSocket | null = null
    let retryTimer: ReturnType<typeof setTimeout> | undefined
    let attempts = 0
    let stopped = false

    const loadAll = () =>
      api
        .claims()
        .then((list) => setClaims([...list].sort(compareClaims)))
        .catch(() => {}) // the socket's reconnect loop retries

    const connect = () => {
      const scheme = window.location.protocol === 'https:' ? 'wss' : 'ws'
      socket = new WebSocket(`${scheme}://${window.location.host}/ws`)
      socket.onopen = () => {
        attempts = 0
        setConnected(true)
        loadAll() // after every (re)connect, so events missed while offline are not lost
      }
      socket.onmessage = (message) => {
        const event = JSON.parse(message.data) as LiveEvent
        setClaims((queue) => mergeClaim(queue, event.data))
        setLastEvent(event)
        setVersions((v) => ({ ...v, [event.claim_id]: (v[event.claim_id] ?? 0) + 1 }))
        const c = event.data
        if (event.type === 'claim.updated' && c.status === 'triaged' && c.priority_band === 'P1') {
          setAnnouncement(`New P1 claim ${c.claim_id}`)
        }
      }
      socket.onclose = () => {
        setConnected(false)
        if (!stopped) retryTimer = setTimeout(connect, Math.min(1000 * 2 ** attempts++, 10_000))
      }
    }

    connect()
    return () => {
      stopped = true
      clearTimeout(retryTimer)
      socket?.close()
    }
  }, [])

  return { claims, connected, lastEvent, versions, announcement }
}

/** Workload numbers, refreshed shortly after any claim event (debounced). */
export function useWorkload(lastEvent: LiveEvent | null, refreshKey: number) {
  const [workload, setWorkload] = useState<Workload | null>(null)

  useEffect(() => {
    const timer = setTimeout(() => {
      api.workload().then(setWorkload).catch(() => {})
    }, 300)
    return () => clearTimeout(timer)
  }, [lastEvent, refreshKey])

  return workload
}
