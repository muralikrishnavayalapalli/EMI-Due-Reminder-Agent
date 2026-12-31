import type { AgentState } from '../call-types'

const steps: { state: AgentState; name: string }[] = [
  { state: 'GREETING', name: 'Greet' },
  { state: 'VERIFYING', name: 'Verify' },
  { state: 'NEGOTIATING', name: 'Agree' },
  { state: 'ENDED', name: 'Close' },
]

export function CallProgress({ state }: { state: AgentState }) {
  const current = steps.findIndex((step) => step.state === state)
  return (
    <ol className="call-progress" aria-label="Progress of the call">
      {steps.map((step, index) => (
        <li key={step.name} className={index <= current ? 'reached' : ''} aria-current={index === current ? 'step' : undefined}>
          {step.name}
        </li>
      ))}
    </ol>
  )
}
