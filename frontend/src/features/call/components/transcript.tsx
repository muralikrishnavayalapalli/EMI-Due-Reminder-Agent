import { ShieldCheck } from 'lucide-react'
import { useEffect, useRef } from 'react'
import type { CallLine } from '../call-types'

export function Transcript({ lines, waiting }: { lines: CallLine[]; waiting: boolean }) {
  const listRef = useRef<HTMLOListElement>(null)

  useEffect(() => {
    // Scroll only the transcript. scrollIntoView would move the whole page.
    if (listRef.current) listRef.current.scrollTop = listRef.current.scrollHeight
  }, [lines, waiting])

  useEffect(() => {
    // Also show the newest line when the box appears on a phone, or when the window changes.
    const list = listRef.current
    if (!list || typeof ResizeObserver === 'undefined') return
    const observer = new ResizeObserver(() => {
      list.scrollTop = list.scrollHeight
    })
    observer.observe(list)
    return () => observer.disconnect()
  }, [])

  return (
    <section className="card transcript-card">
      <h2>Transcript</h2>
      <ol className="transcript" ref={listRef} tabIndex={0} aria-label="Lines of the call" aria-live="polite">
        {lines.map((line) =>
          line.kind === 'check' ? (
            <li key={line.id} className="check">
              <ShieldCheck size={18} aria-hidden="true" />
              {line.text}
            </li>
          ) : (
            <li key={line.id} className={line.kind}>
              <span className="who">
                {line.kind === 'agent' ? 'Agent' : 'Customer'}
                {line.unconfirmed && ' (maybe not received)'}
              </span>
              {line.text}
              {line.interrupted && <small className="muted">You interrupted here</small>}
            </li>
          ),
        )}
        {waiting && <li className="muted">The agent is thinking.</li>}
      </ol>
    </section>
  )
}
