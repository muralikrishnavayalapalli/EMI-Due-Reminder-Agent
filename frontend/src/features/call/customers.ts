export interface DemoCustomer {
  accountId: string
  name: string
  firstName: string
  loan: string
  amount: string
  daysLate: number
  panLast4: string
  birthYear: string
}

/** The two invented customers from app/seed.py. Their secrets are public on purpose: visitors play them. */
export const demoCustomers: DemoCustomer[] = [
  {
    accountId: 'ACC-88392',
    name: 'Rahul Sharma',
    firstName: 'Rahul',
    loan: 'Personal loan',
    amount: '₹8,499',
    daysLate: 12,
    panLast4: '1234',
    birthYear: '1995',
  },
  {
    accountId: 'ACC-77120',
    name: 'Priya Nair',
    firstName: 'Priya',
    loan: 'Two-wheeler loan',
    amount: '₹12,500',
    daysLate: 5,
    panLast4: '5678',
    birthYear: '1990',
  },
]

export function customerName(accountId: string): string {
  return demoCustomers.find((customer) => customer.accountId === accountId)?.name ?? accountId
}
