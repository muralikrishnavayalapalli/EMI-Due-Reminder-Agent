import { apiUrl } from '@/lib/api-client'
import type { AgentState, StartedCall, TurnAnswer, VoiceAnswer } from '../call-types'

/** The free server needs up to a minute to wake up. */
const START_TIMEOUT_MS = 90_000
const TURN_TIMEOUT_MS = 45_000
const agentStates = new Set<string>(['GREETING', 'VERIFYING', 'NEGOTIATING', 'ENDED'] satisfies AgentState[])

/**
 * refused: the server said no and changed nothing.
 * not-understood: the recording could not be turned into text, and nothing was changed.
 * uncertain: nobody knows if the server got the request.
 */
export type CallErrorKind = 'refused' | 'not-understood' | 'uncertain'

export class CallApiError extends Error {
  readonly kind: CallErrorKind
  readonly status?: number

  constructor(kind: CallErrorKind, message: string, status?: number) {
    super(message)
    this.name = 'CallApiError'
    this.kind = kind
    this.status = status
  }
}

export async function startCall(accountId: string): Promise<StartedCall> {
  const payload = await post('/calls', { account_id: accountId.trim().toUpperCase() }, START_TIMEOUT_MS)
  if (!isRecord(payload) || !isText(payload.session_id) || !isText(payload.reply) || !isAgentState(payload.state)) {
    throw incomplete()
  }
  return { sessionId: payload.session_id, reply: payload.reply, state: payload.state }
}

export async function sendText(sessionId: string, text: string): Promise<TurnAnswer> {
  return toTurn(await post(`/calls/${encodeURIComponent(sessionId)}/turn`, { text }, TURN_TIMEOUT_MS))
}

export async function sendRecording(sessionId: string, recording: Blob, interruptAt: number): Promise<VoiceAnswer> {
  const form = new FormData()
  form.append('audio', recording, fileName(recording.type))
  form.append('interrupt_at', String(interruptAt))
  const payload = await post(`/calls/${encodeURIComponent(sessionId)}/voice`, form, TURN_TIMEOUT_MS)
  if (!isRecord(payload) || typeof payload.heard !== 'string') throw incomplete()
  return { ...toTurn(payload), heard: payload.heard }
}

/** The speech service looks at the file ending. Safari records mp4, the others webm or ogg. */
function fileName(type: string): string {
  if (type.includes('mp4')) return 'answer.mp4'
  return type.includes('ogg') ? 'answer.ogg' : 'answer.webm'
}

async function post(path: string, body: Record<string, string> | FormData, timeoutMs: number): Promise<unknown> {
  const controller = new AbortController()
  const timeout = globalThis.setTimeout(() => controller.abort(), timeoutMs)
  const isForm = body instanceof FormData

  try {
    const response = await fetch(apiUrl(path), {
      method: 'POST',
      headers: isForm ? undefined : { 'Content-Type': 'application/json' },
      body: isForm ? body : JSON.stringify(body),
      signal: controller.signal,
    })
    const payload: unknown = await response.json().catch(() => null)
    if (response.ok) return payload

    const detail = isRecord(payload) && typeof payload.detail === 'string' ? payload.detail : `Error ${response.status}`
    if (detail === 'Speech-to-text failed') throw new CallApiError('not-understood', detail, response.status)
    throw new CallApiError(response.status < 500 ? 'refused' : 'uncertain', detail, response.status)
  } catch (error) {
    if (error instanceof CallApiError) throw error
    throw new CallApiError('uncertain', 'The connection was interrupted.')
  } finally {
    globalThis.clearTimeout(timeout)
  }
}

function toTurn(payload: unknown): TurnAnswer {
  if (
    !isRecord(payload) ||
    !isText(payload.reply) ||
    !isAgentState(payload.state) ||
    typeof payload.ended !== 'boolean' ||
    !(typeof payload.disposition === 'string' || payload.disposition === null) ||
    typeof payload.hold_seconds !== 'number'
  ) {
    throw incomplete()
  }
  return {
    reply: payload.reply,
    state: payload.state,
    ended: payload.ended,
    disposition: payload.disposition,
    holdSeconds: payload.hold_seconds,
  }
}

function incomplete() {
  return new CallApiError('uncertain', 'The server sent an incomplete answer.')
}

function isText(value: unknown): value is string {
  return typeof value === 'string' && value.length > 0
}

function isAgentState(value: unknown): value is AgentState {
  return typeof value === 'string' && agentStates.has(value)
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null
}
