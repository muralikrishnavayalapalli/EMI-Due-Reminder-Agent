import { describe, expect, it } from 'vitest'
import { createAnswerDetector, createInterruptDetector, type SpeechStatus } from './speech-detector'

type Detector = (level: number, now: number) => SpeechStatus

/** Feeds [milliseconds, loudness] parts in steps of 50 ms and returns every new status. */
function listen(detect: Detector, parts: [number, number][]): SpeechStatus[] {
  const seen: SpeechStatus[] = []
  let now = 0
  for (const [duration, level] of parts) {
    for (const end = now + duration; now < end; now += 50) {
      const status = detect(level, now)
      if (seen.at(-1) !== status) seen.push(status)
      if (status === 'done') return seen
    }
  }
  return seen
}

const last = (parts: [number, number][]) => listen(createAnswerDetector(), parts).at(-1)

describe('answer of the customer', () => {
  it('ends after somebody spoke and then stopped', () => {
    expect(last([[500, 0.004], [1500, 0.12], [1000, 0.004]])).toBe('speaking')
    expect(last([[500, 0.004], [1500, 0.12], [1400, 0.004]])).toBe('done')
  })

  it('waits during a short pause inside a sentence', () => {
    expect(last([[1000, 0.1], [900, 0.004], [500, 0.1]])).toBe('speaking')
  })

  it('ignores a click or a cough', () => {
    expect(last([[500, 0.004], [100, 0.3], [2000, 0.004]])).toBe('silent')
  })

  it('does not take a steady fan for speech, however long it runs', () => {
    expect(listen(createAnswerDetector(), [[60_000, 0.015]])).toEqual(['silent'])
  })

  it('ends a very long answer, counted from its first word', () => {
    expect(last([[30_000, 0.004], [19_000, 0.1]])).toBe('speaking')
    expect(last([[30_000, 0.004], [21_000, 0.1]])).toBe('done')
  })
})

describe('interrupting the agent', () => {
  it('does not take the voice of the agent from the speakers for the customer', () => {
    const detect = createInterruptDetector()
    expect(listen(detect, [[600, 0.12], [200, 0.02], [3000, 0.13], [300, 0.01], [3000, 0.12]])).not.toContain('speaking')
  })

  it('notices a customer who speaks louder than that', () => {
    expect(listen(createInterruptDetector(), [[1500, 0.08], [600, 0.3]])).toContain('speaking')
  })

  it('notices a customer with headphones, where no voice of the agent comes back', () => {
    expect(listen(createInterruptDetector(), [[1500, 0.004], [600, 0.09]])).toContain('speaking')
  })

  it('ignores a short noise', () => {
    expect(listen(createInterruptDetector(), [[1500, 0.004], [200, 0.4], [1000, 0.004]])).not.toContain('speaking')
  })
})
