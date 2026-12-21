import type { TraceSummary } from '../types/observability-types'
export function TraceTable({ traces, selected, onSelect }: { traces: TraceSummary[]; selected: string; onSelect: (traceId: string) => void }) {
  return <div className="workspace-card"><div className="card-heading"><div><p className="eyebrow">Recent traces</p><h2>Request timeline index</h2></div></div>
    {traces.length === 0 ? <p className="helper-text">No trace events in this process buffer yet.</p> : <div style={{ overflowX: 'auto' }}>
      <table style={{ width: '100%', textAlign: 'left', fontSize: 12, borderCollapse: 'collapse' }}><thead><tr><th>Trace ID</th><th>Events</th><th>Last activity</th></tr></thead>
      <tbody>{traces.map(trace => <tr key={trace.trace_id} onClick={() => onSelect(trace.trace_id)} style={{ cursor: 'pointer', background: selected === trace.trace_id ? '#eef1ff' : 'transparent' }}>
        <td style={{ padding: 10, fontFamily: 'monospace' }}>{trace.trace_id}</td><td>{trace.event_count}</td><td>{new Date(trace.last_event_at * 1000).toLocaleTimeString()}</td>
      </tr>)}</tbody></table></div>}</div>
}
