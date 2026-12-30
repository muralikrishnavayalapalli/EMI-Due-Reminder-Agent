import { describe, expect, it } from 'vitest'
import { formatTime, soundPicture, type Segment } from './sound-picture'

const call: Segment[] = [
  { speaker: 'agent', from: 0, to: 4 },
  { speaker: 'customer', from: 5, to: 8 },
]

describe('sound picture', () => {
  it('draws one bar per slot, and the same bars every time', () => {
    const bars = soundPicture(call, 10, 40)
    expect(bars).toHaveLength(40)
    expect(soundPicture(call, 10, 40)).toEqual(bars)
  })

  it('knows who speaks, and leaves the pauses silent', () => {
    const bars = soundPicture(call, 10, 10)
    expect(bars.map((bar) => bar.speaker)).toEqual([
      'agent', 'agent', 'agent', 'agent', null, 'customer', 'customer', 'customer', null, null,
    ])
    expect(bars[4].height).toBe(0)
    expect(bars.every((bar) => bar.height <= 1)).toBe(true)
    expect(bars[1].height).toBeGreaterThan(0)
  })

  it('writes a time in minutes and seconds', () => {
    expect(formatTime(5.9)).toBe('0:05')
    expect(formatTime(72)).toBe('1:12')
  })
})
