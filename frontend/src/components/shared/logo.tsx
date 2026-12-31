/** Two voices in one sign: the agent goes up, the customer goes down. */
export function Logo({ size = 36 }: { size?: number }) {
  return (
    <svg className="logo" width={size} height={size} viewBox="0 0 48 48" aria-hidden="true">
      <rect width="48" height="48" rx="13" />
      <path className="logo-agent" d="M12 24V16M20 24V9" />
      <path className="logo-customer" d="M28 24V38M36 24V31" />
    </svg>
  )
}
