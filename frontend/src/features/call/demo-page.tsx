import { useCallback, useEffect, useRef, useState } from 'react'
import { usePageTitle } from '@/lib/use-page-title'
import { CallStage } from './components/call-stage'
import { CustomerCard } from './components/customer-card'
import { CustomerPicker } from './components/customer-picker'
import { CallProgress } from './components/call-progress'
import { Transcript } from './components/transcript'
import { useCall } from './use-call'
import './call.css'

export function DemoPage() {
  usePageTitle('Demo call')
  const [view, setView] = useState<'voice' | 'transcript'>('voice')
  const pageRef = useRef<HTMLDivElement>(null)
  // The bars move 20 times a second, so the loudness goes to CSS and not through React.
  const showLevel = useCallback((level: number) => {
    pageRef.current?.style.setProperty('--level', String(Math.min(1, level * 7)))
  }, [])
  const call = useCall(showLevel)

  const choosing = call.phase === 'choose' || call.phase === 'starting'

  useEffect(() => {
    window.scrollTo(0, 0)
  }, [choosing])

  if (choosing || !call.customer) {
    return (
      <CustomerPicker
        startingId={call.phase === 'starting' ? (call.customer?.accountId ?? null) : null}
        notice={call.notice}
        onChoose={(customer) => {
          setView('voice')
          void call.start(customer)
        }}
      />
    )
  }

  return (
    <div className="wrap call-page" data-view={view} ref={pageRef}>
      <div className="call-heading">
        <div>
          <h1>Demo call</h1>
          <p className="muted">You play the customer. No phone rings.</p>
        </div>
        <CallProgress state={call.agentState} />
      </div>
      <div className="view-switch" role="group" aria-label="Show">
        <button aria-pressed={view === 'voice'} onClick={() => setView('voice')}>
          Voice
        </button>
        <button aria-pressed={view === 'transcript'} onClick={() => setView('transcript')}>
          Transcript
        </button>
      </div>
      <div className="call-grid">
        <CallStage call={call} customer={call.customer} />
        <div className="call-side">
          <CustomerCard customer={call.customer} />
          <Transcript lines={call.lines} waiting={call.phase === 'thinking'} />
        </div>
      </div>
    </div>
  )
}
