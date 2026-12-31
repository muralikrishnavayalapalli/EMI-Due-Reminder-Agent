import { describe, expect, it } from 'vitest'
import { describeResult, explainStartError, hideDigits, suggestAnswer } from './call-text'
import { demoCustomers } from './customers'

const [rahul] = demoCustomers

describe('call texts', () => {
  it('never shows a raw result code', () => {
    expect(describeResult('PTP_AGREED').result).toBe('promise')
    expect(describeResult('DISPUTED').result).toBe('person')
    expect(describeResult('ESCALATED').result).toBe('person')
    expect(describeResult('SOMETHING_NEW').text).not.toContain('SOMETHING_NEW')
    expect(describeResult(null).text).toContain('You ended the call')
  })

  it('suggests an answer that fits the question', () => {
    const thursday = new Date(2026, 11, 31)
    expect(suggestAnswer('VERIFYING', '', rahul)).toBe('My year of birth is 1995.')
    expect(suggestAnswer('NEGOTIATING', 'When can you pay it?', rahul, thursday)).toBe('I can pay the full amount on Sunday.')
    expect(suggestAnswer('NEGOTIATING', 'That is ₹8,499 on Sunday. Is that correct?', rahul, thursday)).toBe('Yes, that is correct.')
  })

  it('explains why a customer can not be called', () => {
    expect(explainStartError(403, rahul)).toContain('not to call Rahul')
    expect(explainStartError(429, rahul)).toContain('Too many wrong answers')
    expect(explainStartError(undefined, rahul)).toContain('waking up')
  })

  it('hides the secret but keeps an amount', () => {
    expect(hideDigits('It is 1995, and 8,499 is right')).toBe('It is ••••, and 8,499 is right')
  })
})
