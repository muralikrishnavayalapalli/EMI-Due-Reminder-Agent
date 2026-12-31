import { Check, Square, UserRound } from 'lucide-react'

export type CallResult = 'promise' | 'person' | 'stopped'

const results = {
  promise: { label: 'Promise recorded', icon: Check },
  person: { label: 'Passed to a person', icon: UserRound },
  stopped: { label: 'Stopped', icon: Square },
}

export function ResultChip({ result }: { result: CallResult }) {
  const { label, icon: Icon } = results[result]
  return (
    <span className={`chip chip-${result}`}>
      <Icon size={16} strokeWidth={2.4} aria-hidden="true" />
      {label}
    </span>
  )
}
