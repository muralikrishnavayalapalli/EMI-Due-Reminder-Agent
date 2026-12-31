import { apiUrl } from '@/lib/api-client'
import type { Speaker } from '@/lib/sound-picture'

export interface ReportLine {
  speaker: Speaker
  /** Empty means silence. */
  text: string
  interrupted: boolean
}

export interface ReportStep {
  type: string
  at: string
  success?: boolean
  ptp_date?: string
  amount?: number
  status?: string
}

export interface CallReport {
  accountId: string
  startedAt: string
  endedAt: string | null
  disposition: string | null
  lines: ReportLine[]
  steps: ReportStep[]
}

export class UnknownCallError extends Error {}

export async function getCallReport(id: string, signal?: AbortSignal): Promise<CallReport> {
  const response = await fetch(apiUrl(`/calls/${encodeURIComponent(id)}`), { signal })
  if (response.status === 404) throw new UnknownCallError('Unknown call')
  if (!response.ok) throw new Error(`Error ${response.status}`)
  const body = (await response.json()) as Record<string, unknown> | null
  if (typeof body?.account_id !== 'string' || !Array.isArray(body.lines) || !Array.isArray(body.steps)) {
    throw new Error('Incomplete answer')
  }
  return {
    accountId: body.account_id,
    startedAt: String(body.started_at),
    endedAt: typeof body.ended_at === 'string' ? body.ended_at : null,
    disposition: typeof body.disposition === 'string' ? body.disposition : null,
    lines: body.lines as ReportLine[],
    steps: body.steps as ReportStep[],
  }
}
