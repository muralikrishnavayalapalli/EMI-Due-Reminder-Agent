// @vitest-environment jsdom
import { cleanup, render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import App from '@/App'
import { AppProviders } from '@/app/providers'
import { queryClient } from '@/lib/query-client'
import { columnLabel, columnName } from './dashboard-text'

const column = (day: number, promise = 0, person = 0, stopped = 0) => ({
  start: `2026-12-${day}T00:00:00+05:30`,
  promise,
  person,
  stopped,
})
const week = {
  calls: 6,
  open: 1,
  confirmed: 4,
  promises: 2,
  to_person: 1,
  columns: [column(25), column(26), column(27), column(28), column(29, 1, 0, 2), column(30, 1, 1, 1), column(31)],
  payments: [{ account_id: 'ACC-88392', amount: 8499, ptp_date: '2027-01-01' }],
  requests: [{ account_id: 'ACC-77120', result: 'DISPUTED', at: '2026-12-30T14:22:00+00:00' }],
}
const nothing = {
  ...week, calls: 0, open: 0, confirmed: 0, promises: 0, to_person: 0, columns: [column(31)], payments: [], requests: [],
}

let answers: Record<string, unknown>
let broken: boolean

beforeEach(() => {
  queryClient.clear()
  queryClient.setDefaultOptions({ queries: { retry: false } })
  answers = { week, today: nothing }
  broken = false
  vi.stubGlobal('scrollTo', vi.fn())
  vi.stubGlobal('fetch', async (url: string) => {
    const period = /period=(\w+)/.exec(url)?.[1]
    if (period && broken) return new Response('', { status: 500 })
    return new Response(JSON.stringify(period ? answers[period] : { status: 'ok' }))
  })
  render(
    <MemoryRouter initialEntries={['/dashboard']}>
      <AppProviders>
        <App />
      </AppProviders>
    </MemoryRouter>,
  )
})

afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
})

const number = (label: string) => screen.getByText(label, { selector: 'dt' }).nextElementSibling?.textContent

describe('Dashboard', () => {
  it('shows the totals of the last seven days', async () => {
    await screen.findByText('Calls ended')
    expect(number('Calls ended')).toBe('61 more left open')
    expect(number('Identity confirmed')).toBe('467% of all calls')
    expect(number('Promises recorded')).toBe('250% of confirmed')
    expect(number('Passed to a person')).toBe('125% of confirmed')
  })

  it('starts with the newest day that has calls, and shows another day after a click', async () => {
    const chart = within(await screen.findByRole('region', { name: 'How the calls ended' }))
    expect(chart.getByText('Wednesday 30 December')).toBeTruthy()
    await userEvent.click(chart.getByRole('button', { name: 'Tuesday 29 December: Promise 1, To a person 0, Stopped 2' }))
    expect(chart.getByText('Tuesday 29 December')).toBeTruthy()
  })

  it('lists the newest promises and requests', async () => {
    const promises = within(await screen.findByRole('region', { name: 'Newest promises' }))
    expect(promises.getByRole('listitem').textContent).toBe('₹8,499Rahul SharmaFri 1 Jan')
    const requests = within(screen.getByRole('region', { name: 'Waiting for a person' }))
    expect(requests.getByRole('listitem').textContent).toBe('Says something is wrongPriya Nair, Wed 30 Dec, 7:52 pm')
  })

  it('offers a demo call when there are no calls in the period', async () => {
    await screen.findByText('Calls ended')
    await userEvent.click(screen.getByRole('button', { name: 'Today' }))
    expect(await screen.findByText('No calls in this period')).toBeTruthy()
    expect(number('Identity confirmed')).toBe('0None yet')
    expect(screen.getByRole('link', { name: 'Start a demo call' }).getAttribute('href')).toBe('/demo')
  })

  it('says when the server does not answer, and tries again', async () => {
    await screen.findByText('Calls ended')
    broken = true
    await userEvent.click(screen.getByRole('button', { name: '4 weeks' }))
    await screen.findByRole('alert')
    broken = false
    answers.month = week
    await userEvent.click(screen.getByRole('button', { name: 'Try again' }))
    expect(await screen.findByText('Calls ended')).toBeTruthy()
  })
})

it('names the columns in Indian time', () => {
  const noon = { ...column(31), start: '2026-12-31T12:00:00+05:30' }
  expect([columnLabel(noon, 'today'), columnName(noon, 'today')]).toEqual(['12 pm', '12 pm to 4 pm'])
  expect([columnLabel(column(25), 'month'), columnName(column(25), 'month')]).toEqual(['25 Dec', '25 December to 31 December'])
})
