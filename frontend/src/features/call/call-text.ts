import type { CallResult } from '@/components/shared/result-chip'
import type { AgentState } from './call-types'
import type { DemoCustomer } from './customers'

const RESULTS: Record<string, { result: CallResult; text: string }> = {
  PTP_AGREED: { result: 'promise', text: 'You promised to pay, and the agent saved the day and the amount.' },
  HARDSHIP_ESCALATED: { result: 'person', text: 'You can’t pay now. The agent saved a request for a person.' },
  DISPUTED: { result: 'person', text: 'You say something is wrong. The agent saved a request for a person.' },
  ESCALATED: { result: 'person', text: 'You wanted to talk to a person. The agent saved a request.' },
  CUSTOMER_ENDED: { result: 'stopped', text: 'You ended the call before there was a result.' },
  ALREADY_PAID: { result: 'stopped', text: 'You say it is already paid. The agent saved that.' },
  WRONG_PERSON: { result: 'stopped', text: 'Somebody else answered. The agent did not mention the loan.' },
  IDENTITY_DECLINED: { result: 'stopped', text: 'You did not want to share a secret detail. The agent accepted that and did not mention the loan.' },
  FAILED_AUTH: { result: 'stopped', text: 'The secret detail was wrong too often. The agent did not mention the loan.' },
  DO_NOT_CALL: { result: 'stopped', text: 'You asked not to be called. This customer can’t be called any more.' },
  NO_RESPONSE: { result: 'stopped', text: 'The agent heard nothing and ended the call.' },
  TERMINATED_ABUSE: { result: 'stopped', text: 'The agent ended the call after a warning.' },
}

/** null means that you ended the call yourself. */
export function describeResult(disposition: string | null): { result: CallResult; text: string } {
  if (!disposition) return { result: 'stopped', text: 'You ended the call before there was a result.' }
  return RESULTS[disposition] ?? { result: 'stopped', text: 'The agent ended the call.' }
}

export function suggestAnswer(state: AgentState, lastReply: string, customer: DemoCustomer, today = new Date()): string {
  if (state === 'GREETING') return 'Yes, speaking.'
  if (state === 'VERIFYING') return `My year of birth is ${customer.birthYear}.`
  if (/correct\?|right\?/i.test(lastReply)) return 'Yes, that is correct.'
  const day = new Date(today.getFullYear(), today.getMonth(), today.getDate() + 3)
  return `I can pay the full amount on ${day.toLocaleDateString('en', { weekday: 'long' })}.`
}

export function explainStartError(status: number | undefined, customer: DemoCustomer): string {
  if (status === 403) return `Somebody asked the agent not to call ${customer.firstName} again. Please choose the other customer.`
  if (status === 429) return `Too many wrong answers for ${customer.firstName}. Please choose the other customer, or try again tomorrow.`
  if (status === 404) return `The server does not know ${customer.firstName}. The demo data is missing.`
  return 'The server did not answer. It may still be waking up. Please try again.'
}

/** The server also hides these digits as soon as the identity check is over. */
export function hideDigits(text: string): string {
  return text.replace(/\d{4,}/g, '••••')
}
