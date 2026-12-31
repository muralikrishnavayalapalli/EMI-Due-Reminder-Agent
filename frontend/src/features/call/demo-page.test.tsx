// @vitest-environment jsdom
import { act, cleanup, render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { StrictMode } from 'react'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { clearCalls, readCalls } from '@/lib/saved-calls'
import { DemoPage } from './demo-page'
import type { ListeningMode, MicrophoneEvents } from './voice/microphone'

/** Stands in for the real microphone, which needs a browser. */
const microphone = vi.hoisted(() => ({
  available: false,
  allowed: true,
  muted: false,
  mode: 'off' as ListeningMode,
  closed: 0,
  events: null as MicrophoneEvents | null,
}))

vi.mock('./voice/microphone', () => ({
  canRecord: () => microphone.available,
  Microphone: {
    open: async (events: MicrophoneEvents) => {
      if (!microphone.allowed) throw new DOMException('no', 'NotAllowedError')
      microphone.events = events
      return {
        setMode: (mode: ListeningMode) => (microphone.mode = mode),
        setMuted: (muted: boolean) => (microphone.muted = muted),
        agentStarted: () => {},
        close: () => (microphone.closed += 1),
      }
    },
  },
}))

type Reply = { body?: unknown; status?: number; fail?: boolean }
const opening = { session_id: 'call-1', reply: 'Hello. Am I speaking with Rahul Sharma?', state: 'GREETING' }
const turn = (reply: string, more = {}) => ({
  body: { reply, state: 'VERIFYING', ended: false, disposition: null, hold_seconds: 0, ...more },
})

const fetchMock = vi.fn()
let user: ReturnType<typeof userEvent.setup>

function serverSays(...replies: Reply[]) {
  for (const { body, status = 200, fail } of replies) {
    if (fail) fetchMock.mockRejectedValueOnce(new TypeError('Failed to fetch'))
    else fetchMock.mockResolvedValueOnce(new Response(JSON.stringify(body), { status }))
  }
}

const sentTexts = () =>
  fetchMock.mock.calls.filter(([url]) => String(url).endsWith('/turn')).map(([, request]) => JSON.parse(request.body).text)

async function startAsRahul() {
  render(
    <StrictMode>
      <MemoryRouter>
        <DemoPage />
      </MemoryRouter>
    </StrictMode>,
  )
  await user.click(screen.getByRole('button', { name: 'Start the call as Rahul Sharma' }))
  await screen.findByRole('heading', { name: 'You are Rahul Sharma' })
}

const answer = (text: string) => user.type(screen.getByRole('textbox', { name: 'Your answer' }), `${text}{Enter}`)
const customerLines = () => [...document.querySelectorAll('.transcript .customer')].map((line) => line.textContent)

beforeEach(() => {
  user = userEvent.setup()
  fetchMock.mockReset()
  clearCalls()
  vi.stubGlobal('fetch', fetchMock)
  vi.stubGlobal('scrollTo', vi.fn())
})

afterEach(() => {
  cleanup()
  vi.useRealTimers()
  vi.unstubAllGlobals()
})

describe('demo call by typing', () => {
  it('starts as the chosen customer and shows what this customer knows', async () => {
    serverSays({ body: opening })
    await startAsRahul()
    expect(JSON.parse(fetchMock.mock.calls[0][1].body)).toEqual({ account_id: 'ACC-88392' })
    expect(screen.getByText('Born in 1995, or PAN ends in 1234')).toBeTruthy()
    expect(screen.getByText('“Yes, speaking.”')).toBeTruthy()
  })

  it('keeps the cursor in the field after every answer', async () => {
    serverSays({ body: opening }, turn('Please tell me your year of birth.'))
    await startAsRahul()
    await answer('Yes, speaking.')
    await screen.findAllByText('Please tell me your year of birth.')
    expect(document.activeElement).toBe(screen.getByRole('textbox'))
    expect(screen.getByText('“My year of birth is 1995.”')).toBeTruthy()
  })

  it('hides the secret and says that the identity is confirmed', async () => {
    serverSays({ body: opening }, turn('Year of birth?'), turn('Thank you, Rahul.', { state: 'NEGOTIATING' }))
    await startAsRahul()
    await answer('Yes')
    await answer('It is 1995')
    expect(await screen.findByText('Identity confirmed')).toBeTruthy()
    expect(customerLines()).toEqual(['CustomerYes', 'CustomerIt is ••••'])
  })

  it('does not show an answer twice when it is given again', async () => {
    serverSays({ body: opening }, { fail: true }, turn('Year of birth?'))
    await startAsRahul()
    await answer('Yes, speaking.')
    expect(await screen.findByRole('alert')).toHaveProperty('textContent', 'Your answer may not have arrived. Please give it again.')
    const field = screen.getByRole<HTMLInputElement>('textbox')
    await waitFor(() => expect(field.value).toBe('Yes, speaking.'))
    await user.type(field, '{Enter}')
    await screen.findAllByText('Year of birth?')
    expect(customerLines()).toEqual(['CustomerYes, speaking.'])
    expect(sentTexts()).toEqual(['Yes, speaking.', 'Yes, speaking.'])
  })

  it('ends with a clear result and not with a code', async () => {
    serverSays({ body: opening }, turn('Your promise is recorded.', { state: 'ENDED', ended: true, disposition: 'PTP_AGREED' }))
    await startAsRahul()
    await answer('Yes')
    expect(await screen.findByText('Promise recorded')).toBeTruthy()
    expect(document.body.textContent).not.toContain('PTP_AGREED')
    expect(screen.getByRole('link', { name: 'See this call in the history' }).getAttribute('href')).toBe('/calls/call-1')
    expect(readCalls()).toMatchObject([{ id: 'call-1', disposition: 'PTP_AGREED', shape: [opening.reply.length, -3, 25] }])
    expect(readCalls()[0].endedAt).not.toBeNull()
    await user.click(screen.getByRole('button', { name: 'New call' }))
    expect(screen.getByRole('heading', { name: 'Who do you want to be?' })).toBeTruthy()
  })

  it('ignores an answer that comes after the call was ended', async () => {
    let arrive: (response: Response) => void = () => {}
    serverSays({ body: opening })
    fetchMock.mockReturnValueOnce(new Promise<Response>((resolve) => (arrive = resolve)))
    await startAsRahul()
    await answer('Yes')
    await user.click(screen.getByRole('button', { name: 'End call' }))
    await act(async () => arrive(new Response(JSON.stringify(turn('Too late.').body))))
    expect(screen.queryAllByText('Too late.')).toHaveLength(0)
    expect(screen.getByText('You ended the call before there was a result.')).toBeTruthy()
  })

  it('explains why a customer can not be called', async () => {
    serverSays({ body: { detail: 'Customer is on the do-not-call list' }, status: 403 })
    render(<DemoPage />)
    await user.click(screen.getByRole('button', { name: 'Start the call as Priya Nair' }))
    expect((await screen.findByRole('alert')).textContent).toContain('not to call Priya again')
  })

  it('asks once if somebody is still there when the waiting time is over', async () => {
    serverSays({ body: opening }, turn('Take your time.', { hold_seconds: 0.2 }), turn('Hello, are you still there?'))
    await startAsRahul()
    await answer('Wait a minute')
    expect((await screen.findAllByText('Hello, are you still there?')).length).toBeGreaterThan(0)
    expect(sentTexts()).toEqual(['Wait a minute', ''])
    expect(customerLines()).toEqual(['CustomerWait a minute'])
  })
})

describe('demo call by voice', () => {
  const recording = new Blob(['sound'], { type: 'audio/webm' })
  const spokenTurn = (reply: string, heard: string) => ({ body: { ...turn(reply).body, heard } })
  const say = () => act(() => microphone.events?.onSpeech())
  const stop = (blob: Blob | null = recording) => act(async () => void microphone.events?.onAnswer(blob))

  beforeEach(() => {
    microphone.available = true
    microphone.allowed = true
    microphone.mode = 'off'
    microphone.closed = 0
  })

  afterEach(() => {
    microphone.available = false
  })

  it('listens by itself and goes on after every answer, without a button', async () => {
    serverSays({ body: opening }, spokenTurn('Year of birth?', 'Yes, speaking.'), spokenTurn('Thank you.', 'It is 1995'))
    await startAsRahul()
    expect(microphone.mode).toBe('answer')
    say()
    expect(screen.getByText('Listening')).toBeTruthy()
    await stop()
    await screen.findAllByText('Year of birth?')
    expect(fetchMock.mock.calls[1][0]).toBe('/api/calls/call-1/voice')
    expect(microphone.mode).toBe('answer')
    say()
    await stop()
    await screen.findAllByText('Thank you.')
    expect(customerLines()).toEqual(['CustomerYes, speaking.', 'CustomerIt is 1995'])
    expect(microphone.closed).toBe(0)
  })

  it('does not listen while the agent is thinking', async () => {
    serverSays({ body: opening })
    fetchMock.mockReturnValueOnce(new Promise(() => {}))
    await startAsRahul()
    say()
    await stop()
    expect(screen.getByText('One moment')).toBeTruthy()
    expect(microphone.mode).toBe('off')
  })

  it('does not send a noise', async () => {
    serverSays({ body: opening })
    await startAsRahul()
    say()
    await stop(null)
    expect(screen.getByText('Your turn')).toBeTruthy()
    expect(microphone.mode).toBe('answer')
    expect(fetchMock).toHaveBeenCalledTimes(1)
  })

  it('can be muted and turned on again', async () => {
    serverSays({ body: opening })
    await startAsRahul()
    const mute = screen.getByRole('button', { name: 'Mute the microphone' })
    await user.click(mute)
    expect([microphone.mode, microphone.muted]).toEqual(['off', true])
    expect(screen.getByText('Your microphone is off')).toBeTruthy()
    await user.click(mute)
    expect([microphone.mode, microphone.muted]).toEqual(['answer', false])
  })

  it('asks if somebody is still there after a long silence, but not when muted', async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true })
    user = userEvent.setup({ advanceTimers: vi.advanceTimersByTime })
    serverSays({ body: opening }, turn('Hello, are you still there?'))
    await startAsRahul()
    await user.click(screen.getByRole('button', { name: 'Mute the microphone' }))
    await act(() => vi.advanceTimersByTimeAsync(60_000))
    expect(sentTexts()).toEqual([])
    await user.click(screen.getByRole('button', { name: 'Mute the microphone' }))
    await act(() => vi.advanceTimersByTimeAsync(15_100))
    expect(sentTexts()).toEqual([''])
  })

  it('switches to typing when the microphone is refused', async () => {
    microphone.allowed = false
    serverSays({ body: opening })
    await startAsRahul()
    expect(screen.getByRole('textbox', { name: 'Your answer' })).toBeTruthy()
    expect(screen.getByRole('alert').textContent).toContain('microphone is not available')
  })

  it('closes the microphone when the call ends, and ignores what was still recorded', async () => {
    serverSays({ body: opening })
    await startAsRahul()
    say()
    await user.click(screen.getByRole('button', { name: 'End call' }))
    await stop()
    expect(microphone.closed).toBe(1)
    expect(fetchMock).toHaveBeenCalledTimes(1)
  })

  it('stops the agent when the customer interrupts, and tells the server where', async () => {
    class FakeUtterance {
      onstart: (() => void) | null = null
      onboundary: ((event: { charIndex: number }) => void) | null = null
      text: string
      constructor(text: string) {
        this.text = text
      }
    }
    const synth = {
      speaking: false,
      getVoices: () => [],
      cancel: vi.fn(),
      speak(utterance: FakeUtterance) {
        synth.speaking = true
        utterance.onstart?.()
        utterance.onboundary?.({ charIndex: 12 })
      },
    }
    vi.stubGlobal('SpeechSynthesisUtterance', FakeUtterance)
    vi.stubGlobal('speechSynthesis', synth)
    serverSays({ body: opening }, spokenTurn('Year of birth?', 'Yes'))
    await startAsRahul()
    expect(screen.getByText('The agent is speaking')).toBeTruthy()
    expect(microphone.mode).toBe('interrupt')
    say()
    expect(synth.cancel).toHaveBeenCalled()
    await stop()
    await screen.findAllByText('Year of birth?')
    expect((fetchMock.mock.calls[1][1].body as FormData).get('interrupt_at')).toBe('12')
  })
})
