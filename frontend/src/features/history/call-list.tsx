import { Link } from 'react-router-dom'
import { ResultChip } from '@/components/shared/result-chip'
import { SoundBars } from '@/components/shared/sound-bars'
import { describeResult } from '@/features/call/call-text'
import { customerName } from '@/features/call/customers'
import type { SavedCall } from '@/lib/saved-calls'
import { formatTime, soundPicture } from '@/lib/sound-picture'
import { formatDay, formatHour, secondsBetween, segmentsOf } from './history-text'

export function CallList({ calls, chosenId }: { calls: SavedCall[]; chosenId?: string }) {
  return (
    <ul className="call-list" aria-label="Your calls">
      {calls.map((call) => {
        const segments = segmentsOf(call.shape)
        const total = segments.at(-1)?.to ?? 1
        return (
          <li key={call.id}>
            <Link to={`/calls/${call.id}`} aria-current={call.id === chosenId}>
              <span className="call-name">
                <strong>{customerName(call.accountId)}</strong>
                <small>{call.accountId}</small>
              </span>
              <ResultChip result={describeResult(call.disposition).result} />
              <span className="call-shape">
                <SoundBars bars={soundPicture(segments, total, 30)} position={total} />
                <small>{call.endedAt ? formatTime(secondsBetween(call.startedAt, call.endedAt)) : 'Unfinished'}</small>
              </span>
              <span className="call-when">
                {formatDay(call.startedAt)}
                <small>{formatHour(call.startedAt)}</small>
              </span>
            </Link>
          </li>
        )
      })}
    </ul>
  )
}
