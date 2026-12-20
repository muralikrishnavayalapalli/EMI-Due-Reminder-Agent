import type { TelemetryEvent } from '../types/observability-types'
export function LogsExplorer({ entries }: { entries: TelemetryEvent[] }) {
  return <div className="workspace-card"><div className="card-heading"><div><p className="eyebrow">Safe diagnostics</p><h2>Recent process events</h2></div></div>
    <p className="helper-text">Default-redacted metadata only. Transcripts, audio, customer PII, credentials, prompts and tracebacks are not displayed.</p>
    <div style={{ display: 'grid', gap: 8, marginTop: 18 }}>{entries.slice().reverse().map((entry, index) => <div key={`${entry.at}-${index}`} style={{ borderBottom: '1px solid #e7eaf0', padding: '8px 0' }}>
      <strong style={{ fontSize: 12 }}>{entry.event}</strong><span className="helper-text"> · {entry.stage ?? entry.route ?? 'event'} · {new Date(entry.at * 1000).toLocaleTimeString()}</span>
      <div className="helper-text">{entry.duration_ms !== undefined ? `${entry.duration_ms} ms` : ''}{entry.status !== undefined ? ` · HTTP ${entry.status}` : ''}{entry.error_type ? ` · ${entry.error_type}` : ''}</div>
    </div>)}</div></div>
}
