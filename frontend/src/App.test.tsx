// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import App from './App'
import { AppProviders } from './app/providers'
import { queryClient } from './lib/query-client'

const fetchMock = vi.fn()

function open(path: string) {
  render(
    <MemoryRouter initialEntries={[path]}>
      <AppProviders>
        <App />
      </AppProviders>
    </MemoryRouter>,
  )
}

beforeEach(() => {
  queryClient.clear()
  fetchMock.mockResolvedValue(new Response(JSON.stringify({ status: 'ok' })))
  vi.stubGlobal('fetch', fetchMock)
  vi.stubGlobal('scrollTo', vi.fn())
})

afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
})

describe('app', () => {
  it('links only to pages that work', () => {
    open('/')
    const links = within(screen.getByRole('navigation', { name: 'Main' })).getAllByRole('link')
    expect(links.map((link) => link.textContent)).toEqual(['Home', 'Dashboard', 'Call history', 'Demo call'])
    expect(links[0].getAttribute('aria-current')).toBe('page')
  })

  it.each(['/escalations', '/unknown'])('sends %s to Home', async (path) => {
    open(path)
    expect(await screen.findByRole('heading', { level: 1 })).toHaveProperty(
      'textContent',
      'A voice agent that reminds people about their EMI',
    )
  })

  it('keeps the old simulator address working', () => {
    open('/simulator')
    expect(document.title).toBe('Demo call | EMI Due Reminder Agent')
  })

  it('says that this is a demo without real calls', () => {
    open('/')
    expect(screen.getByText(/you play the customer, and no real phone call is made/i)).toBeTruthy()
  })

  it('wakes the server up as soon as somebody visits', () => {
    open('/')
    expect(fetchMock.mock.calls.some(([url]) => String(url).endsWith('/health'))).toBe(true)
  })

  it('shows no customer names or account numbers on Home', () => {
    open('/')
    expect(document.body.textContent).not.toMatch(/Rahul|Priya|ACC-|8,?499/)
  })
})

describe('Home', () => {
  it('jumps to a place in the sample call', () => {
    open('/')
    fireEvent.change(screen.getByRole('slider', { name: 'Position in the sample call' }), { target: { value: '28' } })
    expect(screen.getByText('This Friday works for me.')).toBeTruthy()
  })

  it('plays and pauses the sample call', async () => {
    const user = userEvent.setup()
    open('/')
    await user.click(screen.getByRole('button', { name: 'Play the sample call' }))
    await user.click(screen.getByRole('button', { name: 'Pause the sample call' }))
    expect(screen.getByRole('button', { name: 'Play the sample call' })).toBeTruthy()
  })

  it('explains the chosen step', async () => {
    const user = userEvent.setup()
    open('/')
    await user.click(screen.getByRole('button', { name: 'Agree' }))
    expect(screen.getByRole('button', { name: 'Agree' }).getAttribute('aria-pressed')).toBe('true')
    expect(screen.getByText('When will they pay?')).toBeTruthy()
  })
})
