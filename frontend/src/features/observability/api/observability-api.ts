import { apiUrl } from '@/lib/api-client'
import type { ObservabilityOverview, TraceSummary, TelemetryEvent } from '../types/observability-types'
const headers = { 'X-API-Key': import.meta.env.VITE_ADMIN_API_KEY ?? '' }
async function request<T>(path: string): Promise<T> {
  const response = await fetch(apiUrl(path), { headers })
  if (!response.ok) {
    if (response.status === 401) throw new Error('Observability API needs the configured admin API key.')
    throw new Error(`Observability request failed (${response.status})`)
  }
  return response.json() as Promise<T>
}
export const getObservabilityOverview = () => request<ObservabilityOverview>('/observability/overview')
export const getTraces = () => request<TraceSummary[]>('/observability/traces?limit=100')
export const getLogs = () => request<{ storage: string; entries: TelemetryEvent[] }>('/observability/logs?limit=150')
