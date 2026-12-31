import type { Segment } from '@/lib/sound-picture'

export interface SampleLine extends Segment {
  text: string
}

export const SAMPLE_LENGTH = 48

/** Written for this page. It names no customer and no amount. */
export const sampleCall: SampleLine[] = [
  { speaker: 'agent', from: 0, to: 5.5, text: 'Hello, this is Asha, an automated assistant from Demo Finance. Am I speaking with the account holder?' },
  { speaker: 'customer', from: 6, to: 8, text: 'Yes, speaking.' },
  { speaker: 'agent', from: 8.5, to: 14.5, text: 'Thank you. Please tell me your year of birth, so I can confirm it is you.' },
  { speaker: 'customer', from: 15, to: 18, text: 'The customer says the year. It is hidden in the saved call.' },
  { speaker: 'agent', from: 18.5, to: 26, text: 'That matches, thank you. Your monthly payment is late. When can you pay it?' },
  { speaker: 'customer', from: 27, to: 30, text: 'This Friday works for me.' },
  { speaker: 'agent', from: 30.5, to: 38, text: 'That is the full amount on Friday, through the official app. Is that correct?' },
  { speaker: 'customer', from: 39, to: 41, text: 'Yes, that is correct.' },
  { speaker: 'agent', from: 41.5, to: 47, text: 'Thank you. Your promise is recorded. Have a good day.' },
]
