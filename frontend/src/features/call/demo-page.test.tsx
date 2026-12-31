// @vitest-environment jsdom
import { act, cleanup, render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { StrictMode } from 'react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { DemoPage } from './demo-page'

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
      <DemoPage />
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
  const stopTrack = vi.fn()

  class FakeRecorder {
    static size = 5000
    state = 'inactive'
    mimeType = 'audio/webm'
    ondataavailable: ((event: { data: Blob }) => void) | null = null
    onstop: (() => void) | null = null
    start() {
      this.state = 'recording'
    }
    stop() {
      this.state = 'inactive'
      this.ondataavailable?.({ data: new Blob(['x'.repeat(FakeRecorder.size)]) })
      this.onstop?.()
    }
  }

  function allowMicrophone(getUserMedia: () => Promise<unknown>) {
    vi.stubGlobal('MediaRecorder', FakeRecorder)
    Object.defineProperty(navigator, 'mediaDevices', { configurable: true, value: { getUserMedia } })
  }

  beforeEach(() => {
    FakeRecorder.size = 5000
    stopTrack.mockReset()
    allowMicrophone(async () => ({ active: true, getTracks: () => [{ stop: stopTrack }] }))
  })

  afterEach(() => {
    Reflect.deleteProperty(navigator, 'mediaDevices')
  })

  it('sends a spoken answer and shows what the server understood', async () => {
    serverSays({ body: opening }, { body: { ...turn('Year of birth?').body, heard: 'Yes, speaking.' } })
    await startAsRahul()
    await user.click(screen.getByRole('button', { name: 'Speak' }))
    await user.click(await screen.findByRole('button', { name: 'Send my answer' }))
    await screen.findAllByText('Year of birth?')
    expect(fetchMock.mock.calls[1][0]).toBe('/api/calls/call-1/voice')
    expect(customerLines()).toEqual(['CustomerYes, speaking.'])
  })

  it('closes the microphone before the agent answers', async () => {
    serverSays({ body: opening }, { body: { ...turn('Year of birth?').body, heard: 'Yes' } })
    await startAsRahul()
    await user.click(screen.getByRole('button', { name: 'Speak' }))
    await user.click(await screen.findByRole('button', { name: 'Send my answer' }))
    await screen.findAllByText('Year of birth?')
    expect(stopTrack).toHaveBeenCalledOnce()
  })

  it('does not send an empty recording', async () => {
    FakeRecorder.size = 10
    serverSays({ body: opening })
    await startAsRahul()
    await user.click(screen.getByRole('button', { name: 'Speak' }))
    await user.click(await screen.findByRole('button', { name: 'Send my answer' }))
    expect((await screen.findByRole('alert')).textContent).toContain('did not hear anything')
    expect(fetchMock).toHaveBeenCalledTimes(1)
  })

  it('switches to typing when the microphone is refused', async () => {
    allowMicrophone(() => Promise.reject(new DOMException('no', 'NotAllowedError')))
    serverSays({ body: opening })
    await startAsRahul()
    await user.click(screen.getByRole('button', { name: 'Speak' }))
    expect(await screen.findByRole('textbox', { name: 'Your answer' })).toBeTruthy()
    expect(screen.getByRole('alert').textContent).toContain('microphone is not available')
  })

  it('switches the microphone off when the call ends', async () => {
    serverSays({ body: opening })
    await startAsRahul()
    await user.click(screen.getByRole('button', { name: 'Speak' }))
    await screen.findByRole('button', { name: 'Send my answer' })
    await user.click(screen.getByRole('button', { name: 'End call' }))
    expect(stopTrack).toHaveBeenCalled()
    expect(fetchMock).toHaveBeenCalledTimes(1)
  })

  it('tells the server where the customer interrupted the agent', async () => {
    class FakeUtterance {
      onstart: (() => void) | null = null
      onboundary: ((event: { charIndex: number }) => void) | null = null
      text: string
      constructor(text: string) {
        this.text = text
      }
    }
    vi.stubGlobal('SpeechSynthesisUtterance', FakeUtterance)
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
    vi.stubGlobal('speechSynthesis', synth)
    serverSays({ body: opening }, { body: { ...turn('Year of birth?').body, heard: 'Yes' } })
    await startAsRahul()
    expect(screen.getByText('The agent is speaking')).toBeTruthy()
    await user.click(screen.getByRole('button', { name: 'Speak' }))
    await user.click(await screen.findByRole('button', { name: 'Send my answer' }))
    await screen.findAllByText('Year of birth?')
    expect((fetchMock.mock.calls[1][1].body as FormData).get('interrupt_at')).toBe('12')
  })
})
