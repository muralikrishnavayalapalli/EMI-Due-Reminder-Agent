// @vitest-environment jsdom
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

class FakeUtterance {
  voice: { name: string } | null = null
  lang = ''
  rate = 1
  text: string
  onstart: (() => void) | null = null
  onend: (() => void) | null = null
  onerror: ((event: { error: string }) => void) | null = null
  onboundary: ((event: { charIndex: number }) => void) | null = null
  constructor(text: string) {
    this.text = text
  }
}

const online = { name: 'Microsoft Neerja Online (Natural)', lang: 'en-IN', localService: false }
const local = { name: 'Microsoft Heera', lang: 'en-IN', localService: true }

const synth = {
  speaking: false,
  pending: false,
  spoken: [] as FakeUtterance[],
  behave: null as unknown as (utterance: FakeUtterance) => void,
  getVoices: () => [local, online],
  cancel: vi.fn(() => {
    synth.speaking = false
  }),
  speak(utterance: FakeUtterance) {
    synth.spoken.push(utterance)
    synth.behave(utterance)
  },
}

const works = (utterance: FakeUtterance) => {
  window.setTimeout(() => {
    synth.speaking = true
    utterance.onstart?.()
  }, 100)
  window.setTimeout(() => {
    synth.speaking = false
    utterance.onend?.()
  }, 1100)
}

let speak: typeof import('./speech').speak

beforeEach(async () => {
  vi.useFakeTimers()
  vi.stubGlobal('SpeechSynthesisUtterance', FakeUtterance)
  vi.stubGlobal('speechSynthesis', synth)
  synth.speaking = false
  synth.spoken = []
  synth.cancel.mockClear()
  synth.behave = works
  vi.resetModules()
  ;({ speak } = await import('./speech'))
})

afterEach(() => {
  vi.useRealTimers()
  vi.unstubAllGlobals()
})

describe('voice of the agent', () => {
  it('speaks a short reply in one piece, a little faster than normal', () => {
    const done = vi.fn()
    speak('Thank you. That is ₹8,499.50 on Sunday. Is that correct?', done)
    vi.advanceTimersByTime(1200)
    expect(synth.spoken.map((item) => item.text)).toEqual(['Thank you. That is ₹8,499.50 on Sunday. Is that correct?'])
    expect(synth.spoken[0].rate).toBeGreaterThan(1)
    expect(done).toHaveBeenCalledExactlyOnceWith(true)
  })

  it('cuts a long reply between sentences and loses no word', () => {
    const text = 'This is one sentence of the reply. '.repeat(12).trim()
    speak(text, vi.fn())
    vi.advanceTimersByTime(20_000)
    expect(synth.spoken.length).toBeGreaterThan(1)
    expect(synth.spoken.map((item) => item.text).join('')).toBe(text)
  })

  it('does not cancel when nothing is spoken, because browsers then swallow the next reply', () => {
    speak('Hello.', vi.fn())
    expect(synth.cancel).not.toHaveBeenCalled()
  })

  it('waits a moment after it had to cancel', () => {
    synth.speaking = true
    speak('Hello.', vi.fn())
    expect(synth.cancel).toHaveBeenCalled()
    expect(synth.spoken).toHaveLength(0)
    vi.advanceTimersByTime(300)
    expect(synth.spoken).toHaveLength(1)
  })

  it.each([
    ['never starts', () => {}],
    ['reports an error', (item: FakeUtterance) => void window.setTimeout(() => item.onerror?.({ error: 'network' }), 50)],
  ])('uses a voice of the computer when the online voice %s', (_, fail) => {
    synth.behave = (item) => (item.voice?.name === online.name ? fail(item) : works(item))
    const done = vi.fn()
    speak('Hello.', done)
    vi.advanceTimersByTime(6000)
    expect(synth.spoken.map((item) => item.voice?.name)).toEqual([online.name, local.name])
    expect(done).toHaveBeenCalledExactlyOnceWith(true)

    synth.spoken = []
    speak('Second reply.', vi.fn())
    vi.advanceTimersByTime(500)
    expect(synth.spoken[0].voice?.name).toBe(local.name)
  })

  it('says so when no voice works', () => {
    synth.behave = () => {}
    const done = vi.fn()
    speak('Hello.', done)
    vi.advanceTimersByTime(10_000)
    expect(done).toHaveBeenCalledExactlyOnceWith(false)
  })

  it('goes on quickly when the browser forgets to report the end', () => {
    synth.behave = (item) => {
      window.setTimeout(() => {
        synth.speaking = true
        item.onstart?.()
      }, 100)
      window.setTimeout(() => (synth.speaking = false), 1000)
    }
    const done = vi.fn()
    speak('A reply with an end that nobody reports. '.repeat(3), done)
    vi.advanceTimersByTime(2600)
    expect(done).toHaveBeenCalledExactlyOnceWith(true)
  })

  it('stays silent after a cancel', () => {
    const done = vi.fn()
    speak('Hello.', done).cancel()
    vi.advanceTimersByTime(10_000)
    expect(done).not.toHaveBeenCalled()
  })

  it('is quiet for a moment and goes on from the last phrase', () => {
    const done = vi.fn()
    const sound = vi.fn()
    const speech = speak('Your payment is late, and I want to help you today.', done, { onSound: sound })
    vi.advanceTimersByTime(200)
    synth.spoken[0].onboundary?.({ charIndex: 28 })
    speech.pause()
    vi.advanceTimersByTime(5000)
    expect(done).not.toHaveBeenCalled()
    expect(speech.spokenCharacters()).toBe(28)

    speech.resume()
    vi.advanceTimersByTime(3000)
    expect(synth.spoken[1].text).toBe('and I want to help you today.')
    expect(sound).toHaveBeenCalledOnce()
    expect(done).toHaveBeenCalledExactlyOnceWith(true)
  })

  it.each([0, 3, 12, 30, 31, 99])('never goes on with an empty text, stopped at character %i', (at) => {
    const speech = speak('Thank you. Is that correct now?', vi.fn())
    vi.advanceTimersByTime(200)
    synth.spoken[0].onboundary?.({ charIndex: at })
    speech.pause()
    speech.resume()
    vi.advanceTimersByTime(500)
    expect(synth.spoken[1].text.trim()).not.toBe('')
  })

  it('stays silent when the call ends during the pause', () => {
    const done = vi.fn()
    const speech = speak('Hello, this is Asha.', done)
    vi.advanceTimersByTime(200)
    speech.pause()
    speech.cancel()
    speech.resume()
    vi.advanceTimersByTime(5000)
    expect(synth.spoken).toHaveLength(1)
    expect(done).not.toHaveBeenCalled()
  })
})
