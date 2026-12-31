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
  /** Feeds [milliseconds, loudness of the agent, loudness of the customer]. The agent is quiet while the detector checks. */
  function call(parts: [number, number, number][]) {
    const detector = createInterruptDetector()
    detector.agentStarted(0)
    let now = 0
    let quiet = false
    let stops = 0
    for (const [duration, agent, customer] of parts) {
      for (const end = now + duration; now < end; now += 50) {
        const status = detector.check(Math.hypot(quiet ? 0.004 : agent, customer), now)
        if (status === 'speaking') return { interrupted: true, stops }
        if (status === 'checking' && !quiet) stops += 1
        quiet = status === 'checking'
      }
    }
    return { interrupted: false, stops }
  }

  it('does not take the voice of the agent from the speakers for the customer', () => {
    expect(call([[600, 0.12, 0], [200, 0.02, 0], [3000, 0.13, 0], [300, 0.01, 0], [3000, 0.12, 0]])).toEqual({
      interrupted: false,
      stops: 0,
    })
  })

  it.each([
    ['with headphones', 0.004, 0.06],
    ['who is as loud as the agent', 0.1, 0.1],
    ['who is a little louder than the agent', 0.1, 0.13],
    ['who is much louder', 0.08, 0.3],
  ])('notices a customer %s', (_, agent, customer) => {
    expect(call([[1500, agent, 0], [1500, agent, customer]]).interrupted).toBe(true)
  })

  it('goes on after a cough, and does not call it an interruption', () => {
    expect(call([[1500, 0.05, 0], [200, 0.05, 0.4], [3000, 0.05, 0]])).toEqual({ interrupted: false, stops: 1 })
  })

  it('becomes more careful after each false alarm', () => {
    const knocks = Array.from({ length: 12 }, (): [number, number, number][] => [[200, 0.05, 0.09], [1300, 0.05, 0]]).flat()
    expect(call([[1500, 0.05, 0], ...knocks]).stops).toBeLessThan(6)
  })
})
