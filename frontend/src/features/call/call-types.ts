import type { Speaker } from '@/lib/sound-picture'

export type AgentState = 'GREETING' | 'VERIFYING' | 'NEGOTIATING' | 'ENDED'

export interface StartedCall {
  sessionId: string
  reply: string
  state: AgentState
}

export interface TurnAnswer {
  reply: string
  state: AgentState
  ended: boolean
  disposition: string | null
  holdSeconds: number
}

export interface VoiceAnswer extends TurnAnswer {
  /** What the server understood. Empty means silence. */
  heard: string
}

export interface CallLine {
  id: string
  /** `check` is something the code decided, not something a person said. */
  kind: Speaker | 'check'
  text: string
  /** The server never confirmed that it got this line. */
  unconfirmed?: boolean
  /** The customer spoke before the agent had finished. `text` is what was heard. */
  interrupted?: boolean
}

export type CallPhase = 'choose' | 'starting' | 'speaking' | 'your-turn' | 'listening' | 'thinking' | 'ended'
