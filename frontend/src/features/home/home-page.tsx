import { Mic } from 'lucide-react'
import { Link } from 'react-router-dom'
import { ResultChip, type CallResult } from '@/components/shared/result-chip'
import { usePageTitle } from '@/lib/use-page-title'
import { CallSteps } from './call-steps'
import { SampleCall } from './sample-call'
import './home.css'

const results: { result: CallResult; text: string }[] = [
  { result: 'promise', text: 'The day and the amount are saved after a clear yes.' },
  { result: 'person', text: 'The customer has a problem or needs different terms, so the agent asks for a person and saves the reason.' },
  { result: 'stopped', text: 'Wrong person, wrong secret or no answer. The call ends politely.' },
]

const safeguards = [
  { title: 'Private until verified', text: 'The loan is never mentioned before the customer proves who they are.' },
  { title: 'No guessed promises', text: '“Maybe” is not a yes. Only a clear yes to a day and an amount is saved.' },
  { title: 'Fixed limits', text: 'The AI can’t accept a date or an amount outside the rules, even if it wants to please.' },
  { title: 'One sentence stops it', text: '“Don’t call me” ends the call, and the agent can’t start another call with that customer.' },
]

export function HomePage() {
  usePageTitle()

  return (
    <>
      <section className="wrap hero">
        <h1>A voice agent that reminds people about their EMI</h1>
        <div className="hero-side">
          <p>
            It checks who is speaking, agrees on a payment day and knows when a person must help. Try it here: you play
            the customer, and no real phone call is made.
          </p>
          <Link className="button button-main" to="/demo">
            <Mic size={22} aria-hidden="true" />
            Play the customer
          </Link>
        </div>
      </section>

      <div className="wrap">
        <SampleCall />
      </div>

      <CallSteps />

      <section className="wrap section">
        <h2>Every call ends with a clear result</h2>
        <ul className="results">
          {results.map(({ result, text }) => (
            <li key={result}>
              <ResultChip result={result} />
              <p>{text}</p>
            </li>
          ))}
        </ul>
      </section>

      <section className="wrap section safeguards">
        <h2>Careful with people and their money</h2>
        <dl>
          {safeguards.map(({ title, text }) => (
            <div key={title}>
              <dt>{title}</dt>
              <dd>{text}</dd>
            </div>
          ))}
        </dl>
      </section>

      <section className="closing">
        <div className="wrap">
          <h2>Answer the agent yourself</h2>
          <Link className="button button-dark" to="/demo">
            <Mic size={22} aria-hidden="true" />
            Start a demo call
          </Link>
        </div>
      </section>
    </>
  )
}
