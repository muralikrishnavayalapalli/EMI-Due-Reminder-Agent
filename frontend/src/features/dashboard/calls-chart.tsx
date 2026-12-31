import { useState } from 'react'
import type { Column, Period } from './dashboard-api'
import { columnLabel, columnName } from './dashboard-text'

const KINDS = [
  { key: 'promise', label: 'Promise' },
  { key: 'person', label: 'To a person' },
  { key: 'stopped', label: 'Stopped' },
] as const

const total = (column: Column) => column.promise + column.person + column.stopped

export function CallsChart({ columns, period }: { columns: Column[]; period: Period }) {
  // Starts with the newest column that has calls.
  const [chosen, setChosen] = useState(() => {
    const newest = columns.findLastIndex((column) => total(column) > 0)
    return newest < 0 ? columns.length - 1 : newest
  })
  // At least 4, so that a single call is not a giant bar.
  const highest = Math.max(4, ...columns.map(total))
  const current = columns[chosen] ?? columns[0]

  return (
    <section className="box chart-box" aria-labelledby="chart-title">
      <div className="chart-heading">
        <h2 id="chart-title">How the calls ended</h2>
        <div className="legend" aria-live="polite">
          <strong>{columnName(current, period)}</strong>
          {KINDS.map(({ key, label }) => (
            <span key={key}>
              <i className={`bar-${key}`} aria-hidden="true" />
              {label} <strong>{current[key]}</strong>
            </span>
          ))}
        </div>
      </div>
      <div className="chart">
        {columns.map((column, index) => (
          <button
            key={column.start}
            aria-pressed={index === chosen}
            aria-label={`${columnName(column, period)}: ${KINDS.map(({ key, label }) => `${label} ${column[key]}`).join(', ')}`}
            onClick={() => setChosen(index)}
          >
            <span className="plot">
              <span className="bars" style={{ height: `${(total(column) / highest) * 100}%` }}>
                <span className="count">{total(column) || ''}</span>
                {KINDS.toReversed().map(
                  ({ key }) => column[key] > 0 && <i key={key} className={`bar-${key}`} style={{ flexGrow: column[key] }} />,
                )}
              </span>
            </span>
            <span className="column-label">{columnLabel(column, period)}</span>
          </button>
        ))}
      </div>
    </section>
  )
}
