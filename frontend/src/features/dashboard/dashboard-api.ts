import { apiUrl } from '@/lib/api-client'

export type Period = 'today' | 'week' | 'month'

export interface Column {
  start: string
  promise: number
  person: number
  stopped: number
}

export interface Totals {
  calls: number
  open: number
  confirmed: number
  promises: number
  toPerson: number
  columns: Column[]
  payments: { account_id: string; amount: number; ptp_date: string }[]
  requests: { account_id: string; result: string; at: string }[]
}

export async function getTotals(period: Period, signal?: AbortSignal): Promise<Totals> {
  const response = await fetch(apiUrl(`/stats?period=${period}`), { signal })
  if (!response.ok) throw new Error(`Error ${response.status}`)
  const body = (await response.json()) as Record<string, unknown> | null
  if (!Array.isArray(body?.columns) || !Array.isArray(body.payments) || !Array.isArray(body.requests)) {
    throw new Error('Incomplete answer')
  }
  return {
    calls: Number(body.calls),
    open: Number(body.open),
    confirmed: Number(body.confirmed),
    promises: Number(body.promises),
    toPerson: Number(body.to_person),
    columns: body.columns as Column[],
    payments: body.payments as Totals['payments'],
    requests: body.requests as Totals['requests'],
  }
}
