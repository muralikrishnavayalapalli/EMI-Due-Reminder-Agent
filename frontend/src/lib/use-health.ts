import { useQuery } from '@tanstack/react-query'
import { getHealth } from '@/lib/api-client'

/** The free server sleeps when nobody uses it. This request wakes it up. */
export function useHealth() {
  return useQuery({ queryKey: ['health'], queryFn: getHealth, staleTime: 5 * 60_000 })
}
