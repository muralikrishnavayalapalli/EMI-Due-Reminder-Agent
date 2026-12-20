export type TelemetryEvent = {
  at: number; trace_id: string; event: string; stage?: string; route?: string; method?: string;
  status?: number; duration_ms?: number; provider?: string; model?: string; error_type?: string;
  input_bytes?: number; segment_count?: number; transcript_chars?: number; reply_chars?: number; success?: boolean
}
export type ObservabilityOverview = { storage: string; deployment_scope: string; buffer_size: number; events_in_buffer: number; trace_count: number }
export type TraceSummary = { trace_id: string; event_count: number; started_at: number; last_event_at: number; events: TelemetryEvent[] }
