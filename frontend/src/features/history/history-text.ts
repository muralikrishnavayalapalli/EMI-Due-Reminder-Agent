import type { ReportLine, ReportStep } from './call-report-api'
import type { Segment } from '@/lib/sound-picture'

const CHARACTERS_PER_SECOND = 14
const PAUSE = 0.6

const ENDINGS: Record<string, string> = {
  PTP_AGREED: 'with a promise',
  HARDSHIP_ESCALATED: 'customer can’t pay now',
  DISPUTED: 'customer says something is wrong',
  ESCALATED: 'customer wants to talk to a person',
  CUSTOMER_ENDED: 'the customer hung up',
  ALREADY_PAID: 'customer says it is paid',
  WRONG_PERSON: 'wrong person',
  IDENTITY_DECLINED: 'customer did not want to share a secret detail',
  FAILED_AUTH: 'identity not confirmed',
  DO_NOT_CALL: 'customer wants no more calls',
  NO_RESPONSE: 'no answer',
  TERMINATED_ABUSE: 'after a warning',
}

/** What the code did, in words. Unknown steps get null, so a newer server never shows a raw name. */
export function describeStep(step: ReportStep): string | null {
  switch (step.type) {
    case 'INTRODUCTION':
      return 'The agent explained who it is and why it calls'
    case 'VERIFY':
      return step.success ? 'Identity confirmed' : 'The secret detail was wrong'
    case 'PTP_PROPOSED':
      return `Day and amount are allowed: ${promise(step)}`
    case 'PTP':
      return `Promise recorded after a clear yes: ${promise(step)}`
    case 'ESCALATION':
      return 'Request for a person saved'
    case 'DISPOSITION':
      return `Call ended: ${ENDINGS[step.status ?? ''] ?? 'by the agent'}`
    case 'SILENCE':
      return 'Nobody answered'
    case 'HOLD':
      return 'The customer asked for a moment, and the agent waited'
    case 'ABUSE_WARNING':
      return 'The agent asked for respectful words'
    case 'BLOCKED_TOOL':
      return 'The code stopped the AI: this step was not allowed'
    case 'BLOCKED_REPLY':
      return 'The code replaced an answer of the AI that was not allowed'
    case 'SPEECH_ERROR':
      return 'The recording could not be turned into text'
    case 'MODEL_ERROR':
      return 'The AI did not answer'
    default:
      return null
  }
}

function promise({ amount, ptp_date }: ReportStep): string {
  const day = new Date(`${ptp_date}T00:00:00`)
  const weekday = day.toLocaleDateString('en-GB', { weekday: 'long' })
  const date = day.toLocaleDateString('en-GB', { day: 'numeric', month: 'long' })
  return `₹${(amount ?? 0).toLocaleString('en-IN')} on ${weekday}, ${date}`
}

export function secondsBetween(start: string, end: string): number {
  return Math.max(0, (Date.parse(end) - Date.parse(start)) / 1000)
}

export function formatDay(value: string, now = new Date()): string {
  const day = new Date(value)
  const midnight = (date: Date) => new Date(date.getFullYear(), date.getMonth(), date.getDate()).getTime()
  const daysAgo = Math.round((midnight(now) - midnight(day)) / 86_400_000)
  if (daysAgo === 0) return 'Today'
  if (daysAgo === 1) return 'Yesterday'
  return day.toLocaleDateString('en-GB', { day: 'numeric', month: 'short', year: 'numeric' })
}

export function formatHour(value: string): string {
  return new Date(value).toLocaleTimeString('en', { hour: 'numeric', minute: '2-digit' })
}

export function shapeOf(lines: ReportLine[]): number[] {
  return lines.map(({ speaker, text }) => (speaker === 'agent' ? 1 : -1) * Math.max(1, text.length))
}

/** No sound is saved, so the picture uses the length of the words. */
export function segmentsOf(shape: number[]): Segment[] {
  let time = 0
  return shape.map((length) => {
    const from = time
    const to = from + Math.max(0.8, Math.abs(length) / CHARACTERS_PER_SECOND)
    time = to + PAUSE
    return { speaker: length > 0 ? 'agent' : 'customer', from, to }
  })
}
