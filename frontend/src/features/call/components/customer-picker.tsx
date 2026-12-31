import { LoaderCircle, Mic } from 'lucide-react'
import { demoCustomers, type DemoCustomer } from '../customers'

interface CustomerPickerProps {
  startingId: string | null
  notice: string | null
  onChoose: (customer: DemoCustomer) => void
}

export function CustomerPicker({ startingId, notice, onChoose }: CustomerPickerProps) {
  return (
    <div className="wrap picker">
      <h1>Who do you want to be?</h1>
      <p className="picker-intro">
        Choose a customer. The agent starts the call and your microphone stays on, like in a phone call. You can also
        type. The customers and the company are invented, and no phone rings.
      </p>
      {notice && (
        <p className="notice" role="alert">
          {notice}
        </p>
      )}
      <ul className="customers">
        {demoCustomers.map((customer) => {
          const starting = startingId === customer.accountId
          return (
            <li key={customer.accountId}>
              <h2>{customer.name}</h2>
              <dl>
                <div>
                  <dt>Loan</dt>
                  <dd>{customer.loan}</dd>
                </div>
                <div>
                  <dt>Amount due</dt>
                  <dd>{customer.amount}</dd>
                </div>
                <div>
                  <dt>Due</dt>
                  <dd>{customer.daysLate} days late</dd>
                </div>
              </dl>
              <button
                className="button button-main"
                aria-label={`${starting ? 'Starting' : 'Start'} the call as ${customer.name}`}
                aria-disabled={startingId !== null}
                onClick={() => startingId === null && onChoose(customer)}
              >
                {starting ? <LoaderCircle className="spin" size={22} /> : <Mic size={22} />}
                {starting ? 'Starting' : 'Start the call'}
              </button>
            </li>
          )
        })}
      </ul>
      <div className="picker-notes muted">
        <p aria-live="polite">
          {startingId
            ? 'Connecting. Please allow the microphone if the browser asks. A sleeping server needs up to one minute.'
            : 'The free server sleeps when nobody uses it. The first call can take up to one minute to start.'}
        </p>
        <p>
          Your voice and your words go to the server and to Groq, which turns them into text and answers. Please don’t
          say anything private.
        </p>
      </div>
    </div>
  )
}
