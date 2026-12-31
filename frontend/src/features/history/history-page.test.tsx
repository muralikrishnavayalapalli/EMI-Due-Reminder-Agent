// @vitest-environment jsdom
import { act, cleanup, render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import App from '@/App'
import { AppProviders } from '@/app/providers'
import { queryClient } from '@/lib/query-client'
import { clearCalls, saveCall } from '@/lib/saved-calls'
import { describeStep, formatDay } from './history-text'

const start = '2026-12-31T04:00:00.000Z'
const report = {
  account_id: 'ACC-88392',
  started_at: start,
  ended_at: '2026-12-31T04:01:12.000Z',
  disposition: 'PTP_AGREED',
  lines: [
    { speaker: 'agent', text: 'Am I speaking with Rahul Sharma?', interrupted: true },
    { speaker: 'customer', text: 'Yes, speaking.', interrupted: false },
    { speaker: 'customer', text: '', interrupted: false },
  ],
  steps: [
    { type: 'VERIFY', at: '2026-12-31T04:00:20.000Z', success: true },
    { type: 'PTP', at: '2026-12-31T04:01:05.000Z', ptp_date: '2027-01-01', amount: 8499 },
    { type: 'SOMETHING_NEW', at: '2026-12-31T04:01:06.000Z' },
  ],
}
const answers = new Map<string, () => Response>()
const fetchMock = vi.fn(async (url: string) => {
  const answer = [...answers].find(([part]) => url.includes(part))
  return answer ? answer[1]() : new Response(JSON.stringify({ status: 'ok' }))
})

function open(path = '/calls') {
  render(
    <MemoryRouter initialEntries={[path]}>
      <AppProviders>
        <App />
      </AppProviders>
    </MemoryRouter>,
  )
}

const rows = () => within(screen.getByRole('list', { name: 'Your calls' })).getAllByRole('link')

beforeEach(() => {
  queryClient.clear()
  clearCalls()
  answers.clear()
  answers.set('/calls/', () => new Response(JSON.stringify(report)))
  vi.stubGlobal('fetch', fetchMock)
  vi.stubGlobal('scrollTo', vi.fn())
  const base = { startedAt: start, endedAt: report.ended_at, shape: [60, -14] }
  saveCall({ ...base, id: 'call-3', accountId: 'ACC-88392', disposition: 'DO_NOT_CALL' })
  saveCall({ ...base, id: 'call-2', accountId: 'ACC-77120', disposition: 'DISPUTED' })
  saveCall({ ...base, id: 'call-1', accountId: 'ACC-88392', disposition: 'PTP_AGREED' })
})

afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
})

describe('call history', () => {
  it('invites to a demo call when this browser has no calls', () => {
    clearCalls()
    open()
    expect(screen.getByText('No calls yet')).toBeTruthy()
    expect(screen.getByRole('link', { name: 'Start a demo call' }).getAttribute('href')).toBe('/demo')
  })

  it('lists the calls of this browser with a result in words', () => {
    open()
    expect(rows()).toHaveLength(3)
    expect(rows()[0].textContent).toContain('Rahul Sharma')
    expect(rows()[0].textContent).toContain('Promise recorded')
    expect(rows()[0].textContent).toContain('1:12')
    expect(document.body.textContent).not.toMatch(/PTP_AGREED|DO_NOT_CALL/)
  })

  it('filters by result and by name, and can show everything again', async () => {
    const user = userEvent.setup()
    open()
    await user.click(screen.getByRole('button', { name: 'Passed to a person' }))
    expect(rows().map((row) => row.getAttribute('href'))).toEqual(['/calls/call-2'])
    await user.type(screen.getByRole('searchbox'), 'rahul')
    expect(screen.getByText('No calls found')).toBeTruthy()
    await user.click(screen.getByRole('button', { name: 'Show all calls' }))
    expect(rows()).toHaveLength(3)
  })

  it('shows the transcript and what the code did', async () => {
    const user = userEvent.setup()
    open()
    await user.click(rows()[0])
    expect(await screen.findByText('Yes, speaking.')).toBeTruthy()
    expect(screen.getByText('Customer interrupted here')).toBeTruthy()
    expect(screen.getByText('(silence)')).toBeTruthy()
    await user.click(screen.getByRole('button', { name: 'What happened' }))
    expect(screen.getByText('Identity confirmed')).toBeTruthy()
    expect(screen.getByText('Promise recorded after a clear yes: ₹8,499 on Friday, 1 January')).toBeTruthy()
    expect(document.body.textContent).not.toContain('SOMETHING_NEW')
  })

  it('explains a call that the server no longer has', async () => {
    answers.set('/calls/', () => new Response('{}', { status: 404 }))
    open('/calls/call-1')
    expect(await screen.findByText('The server does not have this call any more.')).toBeTruthy()
  })

  it('clears the list only after a second click', async () => {
    const user = userEvent.setup()
    open()
    await user.click(screen.getByRole('button', { name: 'Clear the list' }))
    expect(rows()).toHaveLength(3)
    await user.click(screen.getByRole('button', { name: 'Yes, clear it' }))
    expect(screen.getByText('No calls yet')).toBeTruthy()
  })

  it('reads the call aloud line by line, with two voices', async () => {
    const spoken: { text: string; voice: string; end: () => void }[] = []
    vi.stubGlobal('SpeechSynthesisUtterance', class {
      voice = { name: '' }
      text: string
      constructor(text: string) {
        this.text = text
      }
    })
    vi.stubGlobal('speechSynthesis', {
      speaking: false,
      getVoices: () => [{ name: 'Neerja', lang: 'en-IN' }, { name: 'Prabhat', lang: 'en-IN' }],
      cancel: vi.fn(),
      speak: (item: { text: string; voice: { name: string }; onstart: () => void; onend: () => void }) => {
        spoken.push({ text: item.text, voice: item.voice.name, end: () => (item.onstart(), item.onend()) })
      },
    })
    const lines = [report.lines[0], { ...report.lines[1], text: 'It is ••••.' }]
    answers.set('/calls/', () => new Response(JSON.stringify({ ...report, lines })))
    const user = userEvent.setup()
    open('/calls/call-1')
    await user.click(await screen.findByRole('button', { name: 'Read the call aloud' }))
    expect(spoken).toMatchObject([{ text: 'Am I speaking with Rahul Sharma?', voice: 'Neerja' }])
    act(() => spoken[0].end())
    expect(spoken[1]).toMatchObject({ text: 'It is hidden.', voice: 'Prabhat' })
    await user.click(screen.getByRole('button', { name: 'Stop reading' }))
    act(() => spoken[1].end())
    expect(spoken).toHaveLength(2)
  })
})

describe('history texts', () => {
  it('names the day the way people do', () => {
    const now = new Date(2026, 11, 31, 10)
    expect(formatDay(new Date(2026, 11, 31, 0, 5).toISOString(), now)).toBe('Today')
    expect(formatDay(new Date(2026, 11, 30, 23, 55).toISOString(), now)).toBe('Yesterday')
    expect(formatDay(new Date(2026, 10, 2).toISOString(), now)).toBe('2 Nov 2026')
  })

  it('describes a wrong secret', () => {
    expect(describeStep({ type: 'VERIFY', at: start, success: false })).toBe('The secret detail was wrong')
  })
})
