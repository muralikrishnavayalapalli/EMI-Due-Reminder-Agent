import type { DemoCustomer } from '../customers'

export function CustomerCard({ customer }: { customer: DemoCustomer }) {
  return (
    <section className="card">
      <h2>You are {customer.name}</h2>
      <dl className="customer-facts">
        <div>
          <dt>Loan</dt>
          <dd>{customer.loan}</dd>
        </div>
        <div>
          <dt>Amount due</dt>
          <dd>
            {customer.amount}, {customer.daysLate} days late
          </dd>
        </div>
        <div className="wide">
          <dt>Your secret detail</dt>
          <dd>
            Born in {customer.birthYear}, or PAN ends in {customer.panLast4}
          </dd>
        </div>
      </dl>
    </section>
  )
}
