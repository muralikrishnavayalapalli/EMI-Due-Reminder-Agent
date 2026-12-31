import { useState } from 'react'

const steps = [
  {
    name: 'Greet',
    question: 'Is this the right person?',
    answer: 'The agent says its name, its company and that it is automated. Then it asks for the customer by name. It does not mention a loan yet.',
    otherwise: 'If somebody else answers, it says sorry and ends the call.',
  },
  {
    name: 'Verify',
    question: 'Can they prove it?',
    answer: 'The customer gives one secret detail. The code compares it, not the AI.',
    otherwise: 'After two wrong tries the call ends, and nothing about the loan was said.',
  },
  {
    name: 'Agree',
    question: 'When will they pay?',
    answer: 'The customer names a day and an amount in their own words. The code checks both against fixed limits.',
    otherwise: 'The agent reads them back and waits for a clear yes.',
  },
  {
    name: 'Close',
    question: 'What happens next?',
    answer: 'The result is saved with every step, so the project can show later why a call ended that way.',
    otherwise: 'If the customer needs help, the agent saves a request for a person.',
  },
]

export function CallSteps() {
  const [chosen, setChosen] = useState(0)
  const step = steps[chosen]

  return (
    <section className="wrap section call-steps">
      <div className="steps-list">
        <h2>How a call works</h2>
        <div role="group" aria-label="Steps of a call">
          {steps.map((item, index) => (
            <button key={item.name} aria-pressed={index === chosen} onClick={() => setChosen(index)}>
              {item.name}
            </button>
          ))}
        </div>
      </div>
      <div className="step-detail" aria-live="polite">
        <h3>{step.question}</h3>
        <p>{step.answer}</p>
        <p className="muted">{step.otherwise}</p>
      </div>
    </section>
  )
}
