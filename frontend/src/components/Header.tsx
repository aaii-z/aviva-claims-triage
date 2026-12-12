import { useEffect, useState } from 'react'

import { api } from '../api'
import type { FeedStatus } from '../types'

const SPEEDS = [30, 60, 120, 600]

interface Props {
  connected: boolean
  handler: string
  onHandlerChange: (name: string) => void
  claimsSeen: number
  llmMode?: 'live' | 'replay' | 'fake'
}

const MODE_LABELS = {
  live: 'AI: live model',
  replay: 'AI: replay (saved replies)',
  fake: 'AI: test stub',
}

export function Header({ connected, handler, onHandlerChange, claimsSeen, llmMode }: Props) {
  const [feed, setFeed] = useState<FeedStatus | null>(null)

  // Refresh the feed status whenever a new claim arrives (or we reconnect).
  useEffect(() => {
    api.feedStatus().then(setFeed).catch(() => setFeed(null))
  }, [claimsSeen, connected])

  const run = (action: Promise<FeedStatus>) => action.then(setFeed).catch(() => {})

  return (
    <header className="header">
      <div className="brand">
        <h1>ENOL Liability Triage</h1>
        <span className={`live ${connected ? 'on' : 'off'}`} role="status">
          {connected ? 'Connected' : 'Reconnecting…'}
        </span>
        {llmMode && <span className={`mode ${llmMode}`}>{MODE_LABELS[llmMode]}</span>}
      </div>

      <div className="feed" aria-label="Claim feed simulator">
        <span className="feed-label">
          Feed {feed ? `${feed.sent}/${feed.total}` : '–'}
        </span>
        {feed && feed.total > 0 && feed.sent === feed.total ? (
          <span className="feed-done">Feed complete</span>
        ) : feed?.playing ? (
          <button type="button" onClick={() => run(api.pause())}>
            Pause
          </button>
        ) : (
          <button type="button" className="primary" onClick={() => run(api.play())}>
            {feed?.sent ? 'Resume' : 'Start feed'}
          </button>
        )}
        <label>
          Speed
          <select
            value={feed?.speed ?? 60}
            onChange={(e) => run(api.setSpeed(Number(e.target.value)))}
          >
            {[...new Set([...SPEEDS, feed?.speed ?? 60])].sort((a, b) => a - b).map((s) => (
              <option key={s} value={s}>
                ×{s}
              </option>
            ))}
          </select>
        </label>
      </div>

      <label className="handler">
        Handler
        <input
          value={handler}
          placeholder="Your name"
          onChange={(e) => onHandlerChange(e.target.value)}
          maxLength={80}
        />
      </label>
    </header>
  )
}
