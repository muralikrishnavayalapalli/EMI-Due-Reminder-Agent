import { useQuery } from '@tanstack/react-query'
import { ArrowLeft, Play, Square } from 'lucide-react'
import { useState } from 'react'
import { Link } from 'react-router-dom'
import { ResultChip } from '@/components/shared/result-chip'
import { SoundBars } from '@/components/shared/sound-bars'
import { describeResult } from '@/features/call/call-text'
import { customerName } from '@/features/call/customers'
import { canSpeak } from '@/features/call/voice/speech'
import { formatTime, soundPicture } from '@/lib/sound-picture'
import { getCallReport, UnknownCallError, type CallReport } from './call-report-api'
import { describeStep, formatDay, formatHour, secondsBetween, segmentsOf, shapeOf } from './history-text'
import { useReader } from './use-reader'

export function CallDetail({ id }: { id: string }) {
  const { data, error, isFetching, refetch } = useQuery({
    queryKey: ['call', id],
    queryFn: ({ signal }) => getCallReport(id, signal),
    retry: (failures, reason) => failures < 2 && !(reason instanceof UnknownCallError),
  })

  return (
    <section className="card call-detail" aria-label="Chosen call">
      <Link className="back-link" to="/calls">
        <ArrowLeft size={20} aria-hidden="true" />
        All calls
      </Link>
      {data ? (
        <Report report={data} />
      ) : isFetching ? (
        <p className="muted" role="status">
          Loading the call. A sleeping server needs up to one minute.
        </p>
      ) : error instanceof UnknownCallError ? (
        <p role="alert">The server does not have this call any more.</p>
      ) : (
        <div role="alert">
          <p>The server did not answer.</p>
          <button className="button button-dark" onClick={() => void refetch()}>
            Try again
          </button>
        </div>
      )}
    </section>
  )
}

function Report({ report }: { report: CallReport }) {
  const [tab, setTab] = useState<'transcript' | 'steps'>('transcript')
  const { position, reading, silent, read, toggle } = useReader(report.lines)
  const { result, text } = describeResult(report.disposition)
  const segments = segmentsOf(shapeOf(report.lines))
  const total = segments.at(-1)?.to ?? 1

  return (
    <>
      <div className="detail-heading">
        <h2>{customerName(report.accountId)}</h2>
        <ResultChip result={result} />
        <p className="muted">
          {formatDay(report.startedAt)}, {formatHour(report.startedAt)}. {text}
        </p>
      </div>
      <div className="reader">
        {canSpeak() && (
          <button className="play-button" onClick={toggle} aria-label={reading ? 'Stop reading' : 'Read the call aloud'}>
            {reading ? <Square size={20} fill="currentColor" /> : <Play size={22} fill="currentColor" />}
          </button>
        )}
        <SoundBars bars={soundPicture(segments, total, 64)} position={segments[position]?.to ?? 0} />
      </div>
      {silent && <p role="alert">Your browser did not play the voice. You can read the transcript.</p>}
      <div className="detail-tabs" role="group" aria-label="Show">
        <button aria-pressed={tab === 'transcript'} onClick={() => setTab('transcript')}>
          Transcript
        </button>
        <button aria-pressed={tab === 'steps'} onClick={() => setTab('steps')}>
          What happened
        </button>
      </div>
      {tab === 'transcript' ? (
        <ol className="transcript" tabIndex={0} aria-label="Lines of the call">
          {report.lines.map((line, index) => (
            <li key={index} className={`${line.speaker} ${index === position ? 'current' : ''}`}>
              <span className="who">{line.speaker === 'agent' ? 'Agent' : 'Customer'}</span>
              {line.text || <span className="muted">(silence)</span>}
              {line.interrupted && <small className="muted">Customer interrupted here</small>}
              {canSpeak() && line.text && (
                <button className="read-line" onClick={() => read(index)} aria-label={`Read from line ${index + 1}`}>
                  <Play size={14} fill="currentColor" />
                </button>
              )}
            </li>
          ))}
        </ol>
      ) : (
        <ol className="steps" tabIndex={0} aria-label="Steps of the call">
          {report.steps.map((step, index) => {
            const description = describeStep(step)
            return (
              description && (
                <li key={index}>
                  <span className="time">{formatTime(secondsBetween(report.startedAt, step.at))}</span>
                  {description}
                </li>
              )
            )
          })}
          {report.steps.length === 0 && <li className="muted">The call stopped before anything was decided.</li>}
        </ol>
      )}
    </>
  )
}
