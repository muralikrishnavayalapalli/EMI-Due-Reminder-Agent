import { describe, expect, it } from 'vitest'
import { createSpeechDetector, type SpeechStatus } from './speech-detector'

/** Feeds [milliseconds, loudness] parts in steps of 50 ms and returns the last answer. */
function listen(parts: [number, number][]): SpeechStatus {
  const detect = createSpeechDetector()
  let now = 0
  let status: SpeechStatus = 'waiting'
  for (const [duration, level] of parts) {
    for (let end = now + duration; now < end && status !== 'done' && status !== 'nothing'; now += 50) {
      status = detect(level, now)
    }
  }
  return status
}

describe('speech detector', () => {
  it('ends after somebody spoke and then stopped', () => {
    expect(listen([[500, 0.004], [1500, 0.12], [1000, 0.004]])).toBe('speaking')
    expect(listen([[500, 0.004], [1500, 0.12], [1400, 0.004]])).toBe('done')
  })

  it('waits during a short pause inside a sentence', () => {
    expect(listen([[1000, 0.1], [900, 0.004], [500, 0.1]])).toBe('speaking')
  })

  it('ignores a click or a cough', () => {
    expect(listen([[500, 0.004], [100, 0.3], [2000, 0.004]])).toBe('waiting')
  })

  it('gives up when nobody speaks', () => {
    expect(listen([[9000, 0.004]])).toBe('nothing')
  })

  it('does not take a steady fan for speech', () => {
    expect(listen([[9000, 0.015]])).toBe('nothing')
  })

  it('ends a very long answer', () => {
    expect(listen([[21000, 0.1]])).toBe('done')
  })
})
