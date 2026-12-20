import { afterEach, describe, expect, it, vi } from 'vitest'
import {
  SimulatorApiError,
  startConversation,
  submitAudioTurn,
  submitTextTurn,
} from './simulator-api'

describe('simulator API', () => {
  afterEach(() => {
    vi.unstubAllGlobals()
  })

  it('normalizes the account identifier and returns a validated session', async () => {
    const fetchMock = vi.fn().mockResolvedValue(
      new Response(JSON.stringify({ session_id: 'session-1', reply: 'Hello', state: 'GREETING' }), {
        status: 200,
      }),
    )
    vi.stubGlobal('fetch', fetchMock)

    await expect(startConversation(' acc-88392 ', 'request-123')).resolves.toEqual({
      sessionId: 'session-1',
      reply: 'Hello',
      state: 'GREETING',
    })
    expect(fetchMock).toHaveBeenCalledWith(
      '/api/calls',
      expect.objectContaining({ body: JSON.stringify({ account_id: 'ACC-88392', creation_request_id: 'request-123' }), method: 'POST' }),
    )
  })

  it('uploads a completed audio blob as multipart and validates the voice response', async () => {
    const fetchMock = vi.fn().mockResolvedValue(new Response(JSON.stringify({
      heard: 'I can pay tomorrow',
      customer_text: 'I can pay tomorrow',
      reply: 'Thank you. I will note that.',
      state: 'NEGOTIATING',
      ended: false,
      disposition: null,
      hold_seconds: 0,
      timings_ms: { stt: 123, agent: 456 },
    }), { status: 200 }))
    vi.stubGlobal('fetch', fetchMock)

    const result = await submitAudioTurn('session-1', new Blob(['audio-data'], { type: 'audio/webm' }))
    expect(result).toEqual({
      heard: 'I can pay tomorrow',
      customer_text: 'I can pay tomorrow',
      reply: 'Thank you. I will note that.',
      state: 'NEGOTIATING',
      ended: false,
      disposition: null,
      holdSeconds: 0,
      timings_ms: { stt: 123, agent: 456 },
      responseJson: {
        heard: 'I can pay tomorrow',
        customer_text: 'I can pay tomorrow',
        reply: 'Thank you. I will note that.',
        state: 'NEGOTIATING',
        ended: false,
        disposition: null,
        hold_seconds: 0,
        timings_ms: { stt: 123, agent: 456 },
      },
    })
    expect(fetchMock).toHaveBeenCalledWith('/api/calls/session-1/voice', expect.objectContaining({
      method: 'POST',
      body: expect.any(FormData),
    }))
    expect(fetchMock.mock.calls[0][1].headers).toBeUndefined()
  })

  it('rejects a malformed successful turn response as uncertain', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(new Response(JSON.stringify({ reply: 'Missing state' }), { status: 200 })))
    await expect(submitTextTurn('session-1', 'Hello')).rejects.toMatchObject({ kind: 'uncertain' })
  })

  it('classifies validation errors as safe to correct', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(new Response(JSON.stringify({ detail: 'Unknown Account' }), { status: 404 })))
    await expect(startConversation('UNKNOWN')).rejects.toMatchObject({ kind: 'validation', message: 'Unknown Account', status: 404 } satisfies Partial<SimulatorApiError>)
  })

  it('renders structured detail errors without dumping raw payloads', async () => {\n    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(new Response(JSON.stringify({ detail: { field: 'account_id', reason: 'invalid' } }), { status: 422 })))\n    await expect(startConversation('UNKNOWN', 'request-123')).rejects.toMatchObject({ kind: 'validation', message: 'field: account_id\\nreason: invalid' })\n  })\n\n  it('classifies a network failure as uncertain', async () => {
    vi.stubGlobal('fetch', vi.fn().mockRejectedValue(new TypeError('Failed to fetch')))
    await expect(submitTextTurn('session-1', 'Hello')).rejects.toMatchObject({ kind: 'uncertain' })
  })
})
