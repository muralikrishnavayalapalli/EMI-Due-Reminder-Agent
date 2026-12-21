import { Mic } from 'lucide-react'
import { useEffect, useRef } from 'react'
import type { AgentState, TranscriptMessage } from '../types/simulator-types'
import { HandsFreeVoice } from './hands-free-voice'
import { MessageBubble } from './message-bubble'
import { MessageComposer } from './message-composer'
import { SessionStatus } from './session-status'

interface ConversationPanelProps {
  messages: TranscriptMessage[]
  state: AgentState | null
  completed: boolean
  sending: boolean
  holdSeconds: number
  disposition: string | null
  onSend: (text: string) => Promise<boolean>
  onAudioTurn: (audio: Blob) => Promise<string | null>
  lastAudioResponseJson: Record<string, unknown> | null
}

export function ConversationPanel({
  messages,
  state,
  completed,
  sending,
  holdSeconds,
  disposition,
  onSend,
  onAudioTurn,
  lastAudioResponseJson,
}: ConversationPanelProps) {
  const endRef = useRef<HTMLDivElement>(null)

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [messages, sending])

  const disabled = !state || completed || sending

  return (
    <section className="workspace-card transcript-card">
      <div className="card-heading">
        <div>
          <p className="eyebrow">Conversation</p>
          <h2>Transcript workspace</h2>
        </div>
        <SessionStatus state={state} />
      </div>

      {holdSeconds > 0 && (
        <div className="hold-notice">
          The agent requested a {holdSeconds}-second hold. No silence was sent automatically.
        </div>
      )}

      {completed && (
        <div className="completion-notice">
          Conversation completed{disposition ? ` · ${disposition}` : ''}
        </div>
      )}

      <div className="transcript">
        {messages.length ? (
          messages.map((item) => <MessageBubble key={item.id} message={item} />)
        ) : (
          <div className="empty-transcript">
            <strong>No active conversation</strong>
            <p>Start a real backend session to view its transcript.</p>
          </div>
        )}
        {sending && <p className="processing">Agent is processing the message…</p>}
        <div ref={endRef} />
      </div>

      {lastAudioResponseJson && <details className="audio-response-debug"><summary>Last voice request — exact response JSON</summary><pre>{JSON.stringify(lastAudioResponseJson, null, 2)}</pre></details>}

      <MessageComposer disabled={disabled} onSend={onSend} />

      <div className="mode-row">
        <span><Mic size={15} /> Push-to-talk (type or send a turn)</span>
        <HandsFreeVoice disabled={disabled} onAudioTurn={onAudioTurn} />
      </div>
    </section>
  )
}
