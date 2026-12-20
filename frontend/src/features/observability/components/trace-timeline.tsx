import type { TelemetryEvent } from '../types/observability-types'
export function TraceTimeline({ events }: { events: TelemetryEvent[] }) {
  return <div className="workspace-card"><div className="card-heading"><div><p className="eyebrow">Selected trace</p><h2>Trace spans & request events</h2></div></div>
    {events.length === 0 ? <p className="helper-text">Select a trace to inspect its safe event timeline.</p> : <ol style={{ display: 'grid', gap: 12, paddingLeft: 22 }}>
      {events.map((event, index) => <li key={`${event.at}-${index}`}><strong>{event.event}</strong> <span className="helper-text">{event.stage ?? event.route ?? ''}</span>
        <p className="helper-text">{new Date(event.at * 1000).toLocaleTimeString()} · {event.duration_ms ?? '—'} ms · {event.error_type ?? (event.success === false ? 'failed' : 'safe telemetry')}</p></li>)}
    </ol>}</div>
}
