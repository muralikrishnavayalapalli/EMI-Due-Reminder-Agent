import { useSyncExternalStore } from 'react'

const KEY = 'emi-calls'
const MOST_CALLS = 50

/** What this browser remembers about a call. The words stay on the server. */
export interface SavedCall {
  id: string
  accountId: string
  startedAt: string
  endedAt: string | null
  disposition: string | null
  /** Length of every line: above 0 for the agent, below 0 for the customer. Enough for a small picture. */
  shape: number[]
}

let lastText: string | null = null
let lastCalls: SavedCall[] = []
const listeners = new Set<() => void>()

export function readCalls(): SavedCall[] {
  let text: string | null
  try {
    text = localStorage.getItem(KEY)
  } catch {
    return lastCalls
  }
  if (text !== lastText) {
    lastText = text
    lastCalls = parse(text)
  }
  return lastCalls
}

export function saveCall(call: SavedCall): void {
  write([call, ...readCalls().filter(({ id }) => id !== call.id)].slice(0, MOST_CALLS))
}

export function updateCall(id: string, changes: Partial<Omit<SavedCall, 'id'>>): void {
  if (readCalls().some((call) => call.id === id)) {
    write(readCalls().map((call) => (call.id === id ? { ...call, ...changes } : call)))
  }
}

export function clearCalls(): void {
  write([])
}

export function useSavedCalls(): SavedCall[] {
  return useSyncExternalStore(subscribe, readCalls)
}

function subscribe(listener: () => void) {
  listeners.add(listener)
  window.addEventListener('storage', listener)
  return () => {
    listeners.delete(listener)
    window.removeEventListener('storage', listener)
  }
}

function write(calls: SavedCall[]): void {
  try {
    localStorage.setItem(KEY, JSON.stringify(calls))
  } catch {
    // The call itself works without a history.
  }
  listeners.forEach((listener) => listener())
}

function parse(text: string | null): SavedCall[] {
  try {
    const value: unknown = JSON.parse(text ?? '[]')
    return Array.isArray(value) ? value.filter(isSavedCall) : []
  } catch {
    return []
  }
}

function isSavedCall(value: unknown): value is SavedCall {
  if (typeof value !== 'object' || value === null) return false
  const call = value as Record<keyof SavedCall, unknown>
  return (
    typeof call.id === 'string' &&
    typeof call.accountId === 'string' &&
    typeof call.startedAt === 'string' &&
    Array.isArray(call.shape)
  )
}
