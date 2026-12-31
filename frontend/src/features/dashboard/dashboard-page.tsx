import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { Mic } from 'lucide-react'
import { useState } from 'react'
import { Link } from 'react-router-dom'
import { customerName } from '@/features/call/customers'
import { usePageTitle } from '@/lib/use-page-title'
import { CallsChart } from './calls-chart'
import { getTotals, type Period, type Totals } from './dashboard-api'
import { paymentDay, requestReason, requestTime, rupees, share } from './dashboard-text'
import './dashboard.css'

const periods: { value: Period; label: string }[] = [
  { value: 'today', label: 'Today' },
  { value: 'week', label: '7 days' },
  { value: 'month', label: '4 weeks' },
]

export function DashboardPage() {
  usePageTitle('Dashboard')
  const [period, setPeriod] = useState<Period>('week')
  const { data, isError, isPlaceholderData, refetch } = useQuery({
    queryKey: ['totals', period],
    queryFn: async ({ signal }) => ({ period, totals: await getTotals(period, signal) }),
    placeholderData: keepPreviousData,
  })

  return (
    <div className="wrap full-page dashboard-page" aria-busy={isPlaceholderData}>
      <div className="dashboard-heading">
        <h1>Dashboard</h1>
        <p className="muted">All demo calls in Indian time. Nobody’s transcript is shown.</p>
        <div className="periods" role="group" aria-label="Period">
          {periods.map(({ value, label }) => (
            <button key={value} aria-pressed={period === value} onClick={() => setPeriod(value)}>
              {label}
            </button>
          ))}
        </div>
      </div>
      {isError ? (
        <div className="dashboard-message" role="alert">
          <p>The totals could not be loaded. The server may still be waking up.</p>
          <button className="button button-dark" onClick={() => refetch()}>
            Try again
          </button>
        </div>
      ) : data ? (
        <Numbers totals={data.totals} period={data.period} />
      ) : (
        <p className="dashboard-message" role="status">
          Loading the totals. A sleeping server needs up to a minute.
        </p>
      )}
    </div>
  )
}

function Numbers({ totals, period }: { totals: Totals; period: Period }) {
  const { calls, open, confirmed, promises, toPerson, payments, requests } = totals
  const numbers = [
    { label: 'Calls ended', value: calls, note: open ? `${open} more left open` : 'None left open' },
    { label: 'Identity confirmed', value: confirmed, note: share(confirmed, calls, 'all calls') },
    { label: 'Promises recorded', value: promises, note: share(promises, confirmed, 'confirmed') },
    { label: 'Passed to a person', value: toPerson, note: share(toPerson, confirmed, 'confirmed') },
  ]
  return (
    <>
      <dl className="numbers">
        {numbers.map(({ label, value, note }) => (
          <div key={label}>
            <dt>{label}</dt>
            <dd>
              <strong>{value}</strong>
              <span className="muted">{note}</span>
            </dd>
          </div>
        ))}
      </dl>
      <div className="dashboard-grid">
        {calls ? (
          <CallsChart key={period} columns={totals.columns} period={period} />
        ) : (
          <section className="box no-calls">
            <h2>No calls in this period</h2>
            <Link className="button button-main" to="/demo">
              <Mic size={22} aria-hidden="true" />
              Start a demo call
            </Link>
          </section>
        )}
        <section className="box list-box" aria-labelledby="payments-title">
          <h2 id="payments-title">Newest promises</h2>
          {payments.length ? (
            <ul>
              {payments.map(({ account_id, amount, ptp_date }, index) => (
                <li key={index}>
                  <span>
                    <strong>{rupees(amount)}</strong>
                    <small>{customerName(account_id)}</small>
                  </span>
                  <span>{paymentDay(ptp_date)}</span>
                </li>
              ))}
            </ul>
          ) : (
            <p className="muted">No promises in this period.</p>
          )}
        </section>
        <section className="box list-box" aria-labelledby="requests-title">
          <h2 id="requests-title">Waiting for a person</h2>
          {requests.length ? (
            <ul>
              {requests.map(({ account_id, result, at }, index) => (
                <li key={index}>
                  <span>
                    <strong>{requestReason(result)}</strong>
                    <small>
                      {customerName(account_id)}, {requestTime(at)}
                    </small>
                  </span>
                </li>
              ))}
            </ul>
          ) : (
            <p className="muted">Nobody is waiting.</p>
          )}
        </section>
      </div>
    </>
  )
}
