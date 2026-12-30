import { Keyboard, Mic, PhoneOff, Square, Volume2, VolumeX } from 'lucide-react'
import { ResultChip } from '@/components/shared/result-chip'
import { describeResult, suggestAnswer } from '../call-text'
import type { DemoCustomer } from '../customers'
import type { useCall } from '../use-call'
import { canSpeak } from '../voice/speech'
import { AnswerForm } from './answer-form'
import { HoldCountdown } from './hold-countdown'
import { LevelBars } from './level-bars'

interface CallStageProps {
  call: ReturnType<typeof useCall>
  customer: DemoCustomer
}

export function CallStage({ call, customer }: CallStageProps) {
  const { phase, typing } = call
  const lastReply = call.lines.findLast((line) => line.kind === 'agent')?.text ?? ''

  if (phase === 'ended') {
    const { result, text } = describeResult(call.disposition)
    return (
      <section className="stage stage-ended" aria-label="Voice">
        <p className="stage-title">Call ended</p>
        <ResultChip result={result} />
        <p>{text}</p>
        <button className="button button-main" onClick={call.reset} autoFocus>
          New call
        </button>
      </section>
    )
  }

  const titles = {
    'your-turn': ['Your turn', typing ? 'Type your answer' : 'Press the button and speak'],
    listening: ['Listening', 'Stop speaking when you are finished'],
    thinking: ['One moment', 'The agent is thinking'],
    speaking: ['The agent is speaking', typing ? 'You can already answer' : 'Press the button to interrupt'],
    starting: ['', ''],
    choose: ['', ''],
  }
  const [title, subtitle] = titles[phase]
  const listening = phase === 'listening'

  return (
    <section className={`stage stage-${phase}`} aria-label="Voice">
      <div className="stage-top">
        <span className="live">Demo</span>
        {canSpeak() && (
          <button className="stage-icon" onClick={call.toggleSound} aria-pressed={call.soundOn} aria-label="Voice of the agent">
            {call.soundOn ? <Volume2 size={22} /> : <VolumeX size={22} />}
          </button>
        )}
      </div>
      <div className="stage-status" aria-live="polite">
        <p className="stage-title">{title}</p>
        <p className="stage-subtitle">
          {call.holdUntil && phase === 'your-turn' ? <HoldCountdown until={call.holdUntil} /> : subtitle}
        </p>
      </div>
      <LevelBars />
      <p className="caption">{lastReply}</p>
      <div className="stage-hint">
        {call.notice ? (
          <p role="alert">{call.notice}</p>
        ) : (
          phase === 'your-turn' && (
            <p>
              <span>{typing ? 'You could write' : 'You could say'}</span>
              <strong>“{suggestAnswer(call.agentState, lastReply, customer)}”</strong>
            </p>
          )
        )}
      </div>
      {typing ? (
        <AnswerForm waiting={phase === 'thinking'} onSend={call.answerByText} />
      ) : (
        <button
          className="mic"
          onClick={() => void call.pressMicrophone()}
          aria-label={listening ? 'Send my answer' : 'Speak'}
          aria-disabled={phase === 'thinking'}
        >
          {listening ? <Square size={38} fill="currentColor" /> : <Mic size={46} strokeWidth={1.8} />}
        </button>
      )}
      <div className="stage-actions">
        <button onClick={call.toggleTyping}>
          {typing ? <Mic size={20} /> : <Keyboard size={20} />}
          {typing ? 'Use voice' : 'Type instead'}
        </button>
        <button onClick={call.end}>
          <PhoneOff size={20} />
          End call
        </button>
      </div>
    </section>
  )
}
