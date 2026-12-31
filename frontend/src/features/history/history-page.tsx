import { Mic, Search } from 'lucide-react'
import { useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import type { CallResult } from '@/components/shared/result-chip'
import { describeResult } from '@/features/call/call-text'
import { customerName } from '@/features/call/customers'
import { clearCalls, useSavedCalls } from '@/lib/saved-calls'
import { usePageTitle } from '@/lib/use-page-title'
import { CallDetail } from './call-detail'
import { CallList } from './call-list'
import './history.css'

const filters: { value: CallResult | 'all'; label: string }[] = [
  { value: 'all', label: 'All' },
  { value: 'promise', label: 'Promise recorded' },
  { value: 'person', label: 'Passed to a person' },
  { value: 'stopped', label: 'Stopped' },
]

export function HistoryPage() {
  usePageTitle('Call history')
  const { callId } = useParams()
  const calls = useSavedCalls()
  const [filter, setFilter] = useState<CallResult | 'all'>('all')
  const [search, setSearch] = useState('')
  const [clearing, setClearing] = useState(false)

  if (!calls.length && !callId) {
    return (
      <div className="wrap history-empty">
        <h1>No calls yet</h1>
        <p className="muted">Your demo calls appear here, with the transcript and every step.</p>
        <Link className="button button-main" to="/demo">
          <Mic size={22} aria-hidden="true" />
          Start a demo call
        </Link>
      </div>
    )
  }

  const words = search.trim().toLowerCase()
  const found = calls.filter(
    (call) =>
      (filter === 'all' || describeResult(call.disposition).result === filter) &&
      `${customerName(call.accountId)} ${call.accountId}`.toLowerCase().includes(words),
  )
  const chosenId = callId ?? found[0]?.id

  return (
    <div className="wrap full-page history-page" data-view={callId ? 'detail' : 'list'}>
      <div className="history-heading">
        <h1>Call history</h1>
        <p className="muted">Demo calls from this browser. Other visitors don’t see this list.</p>
        {clearing ? (
          <span className="clear-list">
            Clear the list in this browser?
            <button
              onClick={() => {
                clearCalls()
                setClearing(false)
              }}
            >
              Yes, clear it
            </button>
            <button onClick={() => setClearing(false)}>No</button>
          </span>
        ) : (
          <span className="clear-list">
            <button onClick={() => setClearing(true)}>Clear the list</button>
          </span>
        )}
      </div>
      <div className="history-tools">
        <label className="search">
          <Search size={20} aria-hidden="true" />
          <input
            type="search"
            aria-label="Search by name or account"
            placeholder="Name or account"
            value={search}
            onChange={(event) => setSearch(event.target.value)}
          />
        </label>
        <div className="filters" role="group" aria-label="Result">
          {filters.map(({ value, label }) => (
            <button key={value} aria-pressed={filter === value} onClick={() => setFilter(value)}>
              {label}
            </button>
          ))}
        </div>
        <span className="muted" aria-live="polite">
          {found.length === 1 ? '1 call' : `${found.length} calls`}
        </span>
      </div>
      <div className="history-grid">
        <div className="call-list-box">
          {found.length ? (
            <CallList calls={found} chosenId={chosenId} />
          ) : (
            <div className="nothing-found">
              <p>No calls found</p>
              <button
                className="button button-dark"
                onClick={() => {
                  setFilter('all')
                  setSearch('')
                }}
              >
                Show all calls
              </button>
            </div>
          )}
        </div>
        {chosenId && <CallDetail key={chosenId} id={chosenId} />}
      </div>
    </div>
  )
}
