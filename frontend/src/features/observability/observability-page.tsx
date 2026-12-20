import { useEffect, useState } from 'react'
import { AlertCircle, RefreshCw } from 'lucide-react'
import { getObservabilityOverview, getTraces, getLogs } from './api/observability-api'
import { TraceTable } from './components/trace-table'
import { TraceTimeline } from './components/trace-timeline'
import { LogsExplorer } from './components/logs-explorer'
import type { ObservabilityOverview, TraceSummary, TelemetryEvent } from './types/observability-types'
export function ObservabilityPage() {
  const [overview, setOverview] = useState<ObservabilityOverview | null>(null)
  const [traces, setTraces] = useState<TraceSummary[]>([])
  const [logs, setLogs] = useState<TelemetryEvent[]>([])
  const [selected, setSelected] = useState('')
  const [error, setError] = useState('')
  async function refresh() {
    try {
      setError('')
      const [summary, traceRows, logRows] = await Promise.all([getObservabilityOverview(), getTraces(), getLogs()])
      setOverview(summary); setTraces(traceRows); setLogs(logRows.entries)
      if (!selected && traceRows.length) setSelected(traceRows[traceRows.length - 1].trace_id)
    } catch (err) { setError(err instanceof Error ? err.message : 'Could not load observability data') }
  }
  useEffect(() => { void refresh() }, [])
  const selectedEvents = traces.find(trace => trace.trace_id === selected)?.events ?? []
  return <div className="overview-stack"><section className="workspace-card">
    <div className="card-heading"><div><p className="eyebrow">Developer diagnostics</p><h2>Observability Console</h2></div>
      <button className="secondary-action" onClick={() => void refresh()}><RefreshCw size={15} /> Refresh</button></div>
    <p className="helper-text" style={{ marginTop: 12 }}>Process-local, single-process telemetry. A bounded in-memory ring buffer (size configurable with OBSERVABILITY_BUFFER_SIZE) resets on process restart and is not shared across workers.</p>
    {overview && <div className="workflow-grid" style={{ marginTop: 20 }}><article><p className="eyebrow">Storage scope</p><h3>{overview.storage} / {overview.deployment_scope}</h3></article>
      <article><p className="eyebrow">Events retained</p><h3>{overview.events_in_buffer} / {overview.buffer_size}</h3></article><article><p className="eyebrow">Traces in buffer</p><h3>{overview.trace_count}</h3></article></div>}
    {error && <div className="simulator-error"><AlertCircle size={16} />{error}</div>}</section>
    <TraceTable traces={traces} selected={selected} onSelect={setSelected}/><TraceTimeline events={selectedEvents}/><LogsExplorer entries={logs}/></div>
}
