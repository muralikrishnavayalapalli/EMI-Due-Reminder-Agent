import { apiUrl } from '../../../lib/api-client'
import type { AgentState, StartConversationResponse, TextTurnResponse } from '../types/simulator-types'

const REQUEST_TIMEOUT_MS = 20_000
const agentStates = new Set<AgentState>(['GREETING', 'VERIFYING', 'NEGOTIATING', 'ENDED'])

export type SimulatorErrorKind = 'validation' | 'uncertain'

export class SimulatorApiError extends Error {
  readonly kind: SimulatorErrorKind
  readonly status?: number

  constructor(kind: SimulatorErrorKind, message: string, status?: number) {
    super(message)
    this.name = 'SimulatorApiError'
    this.kind = kind
    this.status = status
  }
}

export async function startConversation(accountId: string, creationRequestId?: string): Promise<StartConversationResponse> {
  const body: Record<string, string> = { account_id: accountId.trim().toUpperCase() }
  if (creationRequestId) body.creation_request_id = creationRequestId
  const payload = await post('/calls', body)

  if (!isStartConversationResponse(payload)) {
    throw new SimulatorApiError('uncertain', 'The server returned an incomplete session response.')
  }

  return { sessionId: payload.session_id, reply: payload.reply, state: payload.state }
}

export async function submitTextTurn(sessionId: string, text: string): Promise<TextTurnResponse> {
  const payload = await post(`/calls/${encodeURIComponent(sessionId)}/turn`, { text })

  if (!isTextTurnResponse(payload)) {
    throw new SimulatorApiError('uncertain', 'The server returned an incomplete turn response.')
  }

  return mapTurn(payload)
}

export interface AudioTurnResponse extends TextTurnResponse {
  heard: string
  customer_text: string
  timings_ms: { stt: number; agent: number }
  responseJson: Record<string, unknown>
}

export async function submitAudioTurn(sessionId: string, audio: Blob): Promise<AudioTurnResponse> {
  const controller = new AbortController()
  const timeout = globalThis.setTimeout(() => controller.abort(), REQUEST_TIMEOUT_MS)
  const form = new FormData()
  form.append('audio', audio, 'hands-free.webm')

  try {
    const response = await fetch(apiUrl(`/calls/${encodeURIComponent(sessionId)}/voice`), {
      method: 'POST',
      body: form,
      signal: controller.signal,
    })
    const payload = await readJson(response)
    if (!response.ok) {
      const message = getErrorMessage(payload, response.status)
      throw new SimulatorApiError(
        response.status >= 400 && response.status < 500 ? 'validation' : 'uncertain',
        message,
        response.status,
      )
    }
    if (!isAudioTurnResponse(payload)) {
      throw new SimulatorApiError('uncertain', 'The server returned an incomplete audio response.')
    }
    return { ...mapTurn(payload), heard: payload.heard, customer_text: payload.customer_text, timings_ms: payload.timings_ms, responseJson: payload }
  } catch (error) {
    if (error instanceof SimulatorApiError) throw error
    throw new SimulatorApiError('uncertain', 'The audio request failed before the server response could be confirmed.')
  } finally {
    globalThis.clearTimeout(timeout)
  }
}

async function post(path: string, body: Record<string, string>): Promise<unknown> {
  const controller = new AbortController()
  const timeout = globalThis.setTimeout(() => controller.abort(), REQUEST_TIMEOUT_MS)

  try {
    const response = await fetch(apiUrl(path), {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
      signal: controller.signal,
    })
    const payload = await readJson(response)

    if (!response.ok) {
      const message = getErrorMessage(payload, response.status)
      if (response.status >= 400 && response.status < 500) {
        throw new SimulatorApiError('validation', message, response.status)
      }
      throw new SimulatorApiError('uncertain', message, response.status)
    }
    return payload
  } catch (error) {
    if (error instanceof SimulatorApiError) throw error
    throw new SimulatorApiError('uncertain', 'The connection was interrupted before the server response could be confirmed.')
  } finally {
    globalThis.clearTimeout(timeout)
  }
}

async function readJson(response: Response): Promise<unknown> {
  try {
    return await response.json()
  } catch {
    throw new SimulatorApiError(
      response.ok ? 'uncertain' : response.status >= 500 ? 'uncertain' : 'validation',
      response.ok ? 'The server returned an invalid response.' : 'The server returned an unreadable error response.',
      response.status,
    )
  }
}

function getErrorMessage(payload: unknown, status: number): string {
  if (isRecord(payload) && 'detail' in payload) {
    const detail = payload.detail
    if (typeof detail === 'string') return detail
    if (Array.isArray(detail)) {
      return detail.map((item) => {
        if (isRecord(item)) {
          const location = Array.isArray(item.loc) ? item.loc.join('.') : ''
          const message = typeof item.msg === 'string' ? item.msg : formatErrorValue(item)
          return location ? `${location}: ${message}` : message
        }
        return formatErrorValue(item)
      }).join('\\n')
    }
    if (isRecord(detail)) {
      return Object.entries(detail).map(([key, value]) => `${key}: ${formatErrorValue(value)}`).join('\\n')
    }
    if (detail !== undefined && detail !== null) return formatErrorValue(detail)
  }
  return status >= 500 ? 'The service could not confirm the request outcome.' : 'The request could not be completed.'
}

function formatErrorValue(value: unknown): string {
  if (typeof value === 'string') return value
  if (value === null || typeof value === 'number' || typeof value === 'boolean') return String(value)
  try { return JSON.stringify(value) } catch { return 'Unrecognized error detail' }
}

function isStartConversationResponse(value: unknown): value is {
  session_id: string
  reply: string
  state: AgentState
} {
  return isRecord(value) && typeof value.session_id === 'string' && value.session_id.length > 0 &&
    typeof value.reply === 'string' && isAgentState(value.state)
}

function isTextTurnResponse(value: unknown): value is {
  reply: string
  state: AgentState
  ended: boolean
  disposition: string | null
  hold_seconds: number
} {
  return isRecord(value) && typeof value.reply === 'string' && isAgentState(value.state) &&
    typeof value.ended === 'boolean' && (typeof value.disposition === 'string' || value.disposition === null) &&
    typeof value.hold_seconds === 'number' && Number.isFinite(value.hold_seconds)
}

function isAudioTurnResponse(value: unknown): value is {
  heard: string
  customer_text: string
  timings_ms: { stt: number; agent: number }
  reply: string
  state: AgentState
  ended: boolean
  disposition: string | null
  hold_seconds: number
} {
  return isRecord(value) &&
    typeof value.heard === 'string' &&
    typeof value.customer_text === 'string' &&
    isRecord(value.timings_ms) && typeof value.timings_ms.stt === 'number' && Number.isFinite(value.timings_ms.stt) &&
    typeof value.timings_ms.agent === 'number' && Number.isFinite(value.timings_ms.agent) &&
    typeof value.reply === 'string' &&
    isAgentState(value.state) &&
    typeof value.ended === 'boolean' &&
    (typeof value.disposition === 'string' || value.disposition === null) &&
    typeof value.hold_seconds === 'number' &&
    Number.isFinite(value.hold_seconds)
}

function mapTurn(payload: {
  reply: string
  state: AgentState
  ended: boolean
  disposition: string | null
  hold_seconds: number
}): TextTurnResponse {
  return { reply: payload.reply, state: payload.state, ended: payload.ended,
    disposition: payload.disposition, holdSeconds: payload.hold_seconds }
}

function isAgentState(value: unknown): value is AgentState {
  return typeof value === 'string' && agentStates.has(value as AgentState)
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null
}
