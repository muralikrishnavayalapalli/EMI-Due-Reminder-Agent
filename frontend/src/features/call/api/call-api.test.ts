import { afterEach, describe, expect, it, vi } from 'vitest'
import { CallApiError, sendRecording, sendText, startCall } from './call-api'

const turn = { reply: 'Hello', state: 'VERIFYING', ended: false, disposition: null, hold_seconds: 0 }
const answer = (body: unknown, status = 200) => vi.fn().mockResolvedValue(new Response(JSON.stringify(body), { status }))

describe('call API', () => {
  afterEach(() => {
    vi.unstubAllGlobals()
  })

  it('normalizes the account and returns a validated call', async () => {
    const fetchMock = answer({ session_id: 'call-1', reply: 'Hello', state: 'GREETING' })
    vi.stubGlobal('fetch', fetchMock)
    await expect(startCall(' acc-88392 ')).resolves.toEqual({ sessionId: 'call-1', reply: 'Hello', state: 'GREETING' })
    expect(fetchMock).toHaveBeenCalledWith(
      '/api/calls',
      expect.objectContaining({ body: JSON.stringify({ account_id: 'ACC-88392' }), method: 'POST' }),
    )
  })

  it('rejects an incomplete answer as uncertain', async () => {
    vi.stubGlobal('fetch', answer({ reply: 'Missing state' }))
    await expect(sendText('call-1', 'Hello')).rejects.toMatchObject({ kind: 'uncertain' })
  })

  it('keeps the status of a refused request', async () => {
    vi.stubGlobal('fetch', answer({ detail: 'Unknown Account' }, 404))
    await expect(startCall('UNKNOWN')).rejects.toMatchObject({ kind: 'refused', status: 404 } satisfies Partial<CallApiError>)
  })

  it('classifies a network failure as uncertain', async () => {
    vi.stubGlobal('fetch', vi.fn().mockRejectedValue(new TypeError('Failed to fetch')))
    await expect(sendText('call-1', 'Hello')).rejects.toMatchObject({ kind: 'uncertain' })
  })

  it('uploads a recording with the place where the customer interrupted', async () => {
    const fetchMock = answer({ ...turn, heard: 'yes speaking' })
    vi.stubGlobal('fetch', fetchMock)
    const result = await sendRecording('call-1', new Blob(['sound'], { type: 'audio/mp4;codecs=mp4a' }), 42)
    expect(result.heard).toBe('yes speaking')
    const [url, request] = fetchMock.mock.calls[0]
    expect(url).toBe('/api/calls/call-1/voice')
    expect(request.headers).toBeUndefined()
    const form = request.body as FormData
    expect((form.get('audio') as File).name).toBe('answer.mp4')
    expect(form.get('interrupt_at')).toBe('42')
  })

  it('tells a failed speech recognition apart from a lost request', async () => {
    vi.stubGlobal('fetch', answer({ detail: 'Speech-to-text failed' }, 502))
    await expect(sendRecording('call-1', new Blob(['sound']), 0)).rejects.toMatchObject({ kind: 'not-understood' })
  })
})
