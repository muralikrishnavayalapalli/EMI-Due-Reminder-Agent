import type { Column, Period } from './dashboard-api'

// The server counts Indian days, so the page names them in Indian time too.
const INDIA = 'Asia/Kolkata'
const REASONS: Record<string, string> = {
  HARDSHIP_ESCALATED: 'Can’t pay now',
  DISPUTED: 'Says something is wrong',
  ESCALATED: 'Wants to talk to a person',
}

const format = (value: string, options: Intl.DateTimeFormatOptions) =>
  new Date(value).toLocaleString('en-GB', { timeZone: INDIA, ...options })

const hour = (value: string) =>
  new Date(value).toLocaleTimeString('en-US', { timeZone: INDIA, hour: 'numeric' }).toLowerCase()

export function columnLabel({ start }: Column, period: Period): string {
  if (period === 'today') return hour(start)
  if (period === 'week') return format(start, { weekday: 'short' })
  return format(start, { day: 'numeric', month: 'short' })
}

/** The long form for the line above the chart and for screen readers. */
export function columnName({ start }: Column, period: Period): string {
  const day = { day: 'numeric', month: 'long' } as const
  if (period === 'week') return format(start, { weekday: 'long', ...day })
  const length = period === 'today' ? 4 * 3_600_000 : 6 * 86_400_000
  const end = new Date(Date.parse(start) + length).toISOString()
  return period === 'today' ? `${hour(start)} to ${hour(end)}` : `${format(start, day)} to ${format(end, day)}`
}

export const share = (part: number, whole: number, of: string) =>
  whole ? `${Math.round((part / whole) * 100)}% of ${of}` : 'None yet'

export const rupees = (amount: number) => `₹${amount.toLocaleString('en-IN')}`

export const paymentDay = (date: string) =>
  new Date(`${date}T00:00:00Z`).toLocaleDateString('en-GB', {
    timeZone: 'UTC',
    weekday: 'short',
    day: 'numeric',
    month: 'short',
  })

export const requestReason = (result: string) => REASONS[result] ?? 'Needs a person'

export const requestTime = (at: string) =>
  `${format(at, { weekday: 'short', day: 'numeric', month: 'short' })}, ${new Date(at)
    .toLocaleTimeString('en-US', { timeZone: INDIA, hour: 'numeric', minute: '2-digit' })
    .toLowerCase()}`
