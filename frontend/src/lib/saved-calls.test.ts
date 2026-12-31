// @vitest-environment jsdom
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { clearCalls, readCalls, saveCall, updateCall, type SavedCall } from './saved-calls'

const call = (id: string): SavedCall => ({
  id, accountId: 'ACC-88392', startedAt: '2026-12-31T04:00:00.000Z', endedAt: null, disposition: null, shape: [70],
})

describe('calls of this browser', () => {
  beforeEach(() => clearCalls())

  it('puts the newest call first and updates one call', () => {
    saveCall(call('a'))
    saveCall(call('b'))
    updateCall('a', { disposition: 'PTP_AGREED' })
    expect(readCalls().map(({ id, disposition }) => [id, disposition])).toEqual([['b', null], ['a', 'PTP_AGREED']])
  })

  it('keeps the last 50 calls', () => {
    for (let index = 0; index < 55; index += 1) saveCall(call(String(index)))
    expect(readCalls()).toHaveLength(50)
    expect(readCalls()[0].id).toBe('54')
  })

  it('saves no words of the call', () => {
    saveCall(call('a'))
    expect(localStorage.getItem('emi-calls')).not.toContain('text')
  })

  it.each(['not json', '{"a":1}', '[{"id":5}]'])('survives broken data: %s', (broken) => {
    localStorage.setItem('emi-calls', broken)
    expect(readCalls()).toEqual([])
  })

  it('works when the browser blocks the storage', () => {
    const blocked = vi.spyOn(Storage.prototype, 'setItem').mockImplementation(() => {
      throw new DOMException('no', 'QuotaExceededError')
    })
    expect(() => saveCall(call('a'))).not.toThrow()
    blocked.mockRestore()
  })
})
