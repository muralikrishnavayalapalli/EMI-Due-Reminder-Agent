import { useCallback, useEffect, useRef, useState } from 'react'
import { CallApiError, sendRecording, sendText, startCall } from './api/call-api'
import { saveCall, updateCall } from '@/lib/saved-calls'
import { explainStartError, hideDigits } from './call-text'
import type { AgentState, CallLine, CallPhase, TurnAnswer } from './call-types'
import type { DemoCustomer } from './customers'
import { canRecord, Microphone, type ListeningMode, type MicrophoneEvents } from './voice/microphone'
import { canSpeak, prepareSpeech, speak, unlockSpeech, type Speech } from './voice/speech'

/** Then the agent asks if somebody is still there. After the second time it ends the call. */
const SILENCE_MS = 15_000
const NO_VOICE = 'Your browser did not play the voice. Please read the answer in the transcript.'
const NO_MICROPHONE = 'The microphone is not available. You can type your answers.'

function line(kind: CallLine['kind'], text: string): CallLine {
  return { id: crypto.randomUUID(), kind, text }
}

export function useCall(onLevel: (level: number) => void) {
  const [phase, setPhase] = useState<CallPhase>('choose')
  const [callId, setCallId] = useState('')
  const [customer, setCustomer] = useState<DemoCustomer | null>(null)
  const [agentState, setAgentState] = useState<AgentState>('GREETING')
  const [lines, setLines] = useState<CallLine[]>([])
  const [disposition, setDisposition] = useState<string | null>(null)
  const [notice, setNotice] = useState<string | null>(null)
  const [soundOn, setSoundOn] = useState(canSpeak)
  /** The same value for code that waits for the server while somebody presses the button. */
  const sound = useRef(soundOn)
  const [typing, setTyping] = useState(() => !canRecord())
  const [muted, setMuted] = useState(false)
  const [holdUntil, setHoldUntil] = useState<number | null>(null)

  /** Goes up when a call ends or a new one starts. Answers of an older call are ignored. */
  const run = useRef(0)
  const sessionId = useRef('')
  const busy = useRef(false)
  const speech = useRef<Speech | null>(null)
  const interruptAt = useRef(0)
  const microphone = useRef<Microphone | null>(null)

  const release = useCallback(() => {
    run.current += 1
    busy.current = false
    interruptAt.current = 0
    speech.current?.cancel()
    speech.current = null
    microphone.current?.close()
    microphone.current = null
    setHoldUntil(null)
  }, [])

  useEffect(() => {
    prepareSpeech()
    return release
  }, [release])

  // Keep the list of the call history up to date. It never holds the words.
  useEffect(() => {
    const shape = lines.flatMap(({ kind, text }) => (kind === 'check' ? [] : [kind === 'agent' ? text.length : -text.length]))
    if (shape.length) updateCall(sessionId.current, { shape, disposition })
  }, [lines, disposition])

  useEffect(() => {
    if (phase === 'ended') updateCall(sessionId.current, { endedAt: new Date().toISOString() })
  }, [phase])

  const say = (text: string, next: CallPhase) => {
    if (!sound.current) {
      setPhase(next)
      return
    }
    setPhase(next === 'ended' ? 'ended' : 'speaking')
    speech.current = speak(text, (heard) => {
      speech.current = null
      if (!heard) setNotice(NO_VOICE)
      setPhase(next)
    }, { onSound: () => microphone.current?.agentStarted() })
  }

  const start = async (chosen: DemoCustomer) => {
    if (busy.current) return
    release()
    busy.current = true
    const current = run.current
    if (sound.current) unlockSpeech()
    setCustomer(chosen)
    setNotice(null)
    setMuted(false)
    setPhase('starting')
    // Ask for the microphone now, so the question does not come while the agent speaks.
    const microphoneReady = typing ? Promise.resolve() : openMicrophone(current)
    try {
      const call = await startCall(chosen.accountId)
      await microphoneReady
      if (current !== run.current) return
      sessionId.current = call.sessionId
      setCallId(call.sessionId)
      setAgentState(call.state)
      setDisposition(null)
      saveCall({
        id: call.sessionId,
        accountId: chosen.accountId,
        startedAt: new Date().toISOString(),
        endedAt: null,
        disposition: null,
        shape: [],
      })
      setLines([line('agent', call.reply)])
      say(call.reply, 'your-turn')
    } catch (error) {
      if (current !== run.current) return
      release()
      setNotice(explainStartError((error as CallApiError).status, chosen))
      setPhase('choose')
    } finally {
      if (current === run.current) busy.current = false
    }
  }

  const receive = (answer: TurnAnswer, heard?: string) => {
    const added: CallLine[] = []
    if (heard !== undefined) added.push(line('customer', heard || '(silence)'))
    if (agentState !== 'NEGOTIATING' && answer.state === 'NEGOTIATING') added.push(line('check', 'Identity confirmed'))
    added.push(line('agent', answer.reply))
    // Only the words up to the identity check can hold a secret. Later digits are dates and amounts.
    const checkIsOver = agentState !== 'NEGOTIATING' && (answer.state === 'NEGOTIATING' || answer.ended)

    setLines((before) =>
      [...before, ...added].map((item) =>
        item.kind === 'customer' ? { ...item, unconfirmed: false, text: checkIsOver ? hideDigits(item.text) : item.text } : item,
      ),
    )
    setAgentState(answer.state)
    interruptAt.current = 0
    if (answer.ended) {
      setDisposition(answer.disposition)
      microphone.current?.close()
      microphone.current = null
    }
    setHoldUntil(answer.holdSeconds > 0 ? Date.now() + answer.holdSeconds * 1000 : null)
    say(answer.reply, answer.ended ? 'ended' : 'your-turn')
  }

  /** Runs one turn. Returns false if the answer must be given again. */
  const turn = async (request: () => Promise<TurnAnswer & { heard?: string }>): Promise<boolean> => {
    const current = run.current
    busy.current = true
    speech.current?.cancel()
    speech.current = null
    setHoldUntil(null)
    setNotice(null)
    setPhase('thinking')
    try {
      const answer = await request()
      if (current === run.current) receive(answer, answer.heard)
      return true
    } catch (error) {
      if (current !== run.current) return true
      const { kind, status } = error as CallApiError
      if (kind === 'not-understood') setNotice('The server could not understand the recording. Please speak again, or type.')
      else if (status === 404) setNotice('The server does not know this call any more. Please end it and start a new one.')
      else setNotice('Your answer may not have arrived. Please give it again.')
      setLines((before) =>
        kind === 'uncertain' ? before.map(markLast) : before.filter((item, index) => !isLastCustomerLine(item, index, before)),
      )
      setPhase('your-turn')
      return false
    } finally {
      if (current === run.current) busy.current = false
    }
  }

  const answerByText = async (text: string): Promise<boolean> => {
    const trimmed = text.trim()
    if (!trimmed || busy.current || (phase !== 'your-turn' && phase !== 'speaking')) return false
    // A repeated answer replaces the one that may have been lost.
    setLines((before) => [...before.filter((item) => !item.unconfirmed), line('customer', trimmed)])
    return turn(() => sendText(sessionId.current, trimmed))
  }

  const openMicrophone = async (current: number) => {
    try {
      const opened = await Microphone.open({
        onLevel,
        onSpeech: () => current === run.current && events.current?.onSpeech(),
        onMaybeSpeech: () => speech.current?.pause(),
        onFalseAlarm: () => speech.current?.resume(),
        onAnswer: (recording) => current === run.current && events.current?.onAnswer(recording),
      })
      if (current === run.current) microphone.current = opened
      else opened.close()
    } catch {
      if (current !== run.current) return
      setNotice(NO_MICROPHONE)
      setTyping(true)
    }
  }

  const stopAgent = () => {
    if (!speech.current) return
    // 0 means that no sound came yet, so the customer answers what is on the screen.
    const heard = speech.current.spokenCharacters()
    speech.current.cancel()
    speech.current = null
    interruptAt.current = heard
    if (heard > 0) setLines((before) => cutLastReply(before, heard))
  }

  /** The button for a loud room, where the voice alone does not stop the agent. */
  const interrupt = () => {
    if (phase !== 'speaking') return
    stopAgent()
    setPhase('your-turn')
  }

  const customerSpeaks = () => {
    stopAgent()
    setNotice(null)
    setHoldUntil(null)
    setPhase('listening')
  }

  const customerAnswered = (recording: Blob | null) => {
    if (busy.current) return
    if (!recording) {
      setPhase('your-turn')
      return
    }
    setLines((before) => before.filter((item) => !item.unconfirmed))
    void turn(() => sendRecording(sessionId.current, recording, interruptAt.current))
  }

  /** The microphone lives longer than one render, so it always calls the newest functions. */
  const events = useRef<Pick<MicrophoneEvents, 'onSpeech' | 'onAnswer'> | null>(null)
  useEffect(() => {
    events.current = { onSpeech: customerSpeaks, onAnswer: customerAnswered }
  })

  const deaf = muted || typing
  useEffect(() => {
    const modes: Partial<Record<CallPhase, ListeningMode>> = { 'your-turn': 'answer', listening: 'answer', speaking: 'interrupt' }
    microphone.current?.setMuted(deaf)
    microphone.current?.setMode(deaf ? 'off' : (modes[phase] ?? 'off'))
  }, [phase, deaf])

  const toggleMute = () => {
    if (!muted && phase === 'listening') setPhase('your-turn')
    setMuted(!muted)
  }

  const toggleTyping = async () => {
    if (!typing) {
      if (phase === 'listening') setPhase('your-turn')
      setTyping(true)
      return
    }
    setNotice(null)
    setMuted(false)
    if (!microphone.current) await openMicrophone(run.current)
    if (microphone.current) setTyping(false)
  }

  const toggleSound = () => {
    sound.current = !sound.current
    setSoundOn(sound.current)
    speech.current?.cancel()
    speech.current = null
    if (phase === 'speaking') setPhase('your-turn')
  }

  const end = () => {
    release()
    setNotice(null)
    setPhase('ended')
  }

  const reset = () => {
    release()
    setNotice(null)
    setLines([])
    setAgentState('GREETING')
    setDisposition(null)
    setPhase('choose')
  }

  // After a long silence the agent asks if somebody is still there. If it promised to wait, it waits that long.
  const nobodyAnswers = useCallback(() => {
    if (!busy.current) void turn(() => sendText(sessionId.current, ''))
    // eslint-disable-next-line react-hooks/exhaustive-deps -- `turn` is new in every render; the timer below restarts with the phase.
  }, [phase])

  useEffect(() => {
    if (phase !== 'your-turn' || (deaf && !holdUntil)) return
    const wait = holdUntil ? Math.max(0, holdUntil - Date.now()) : SILENCE_MS
    const timer = window.setTimeout(nobodyAnswers, wait)
    return () => window.clearTimeout(timer)
  }, [phase, deaf, holdUntil, nobodyAnswers])

  return {
    phase, callId, customer, agentState, lines, disposition, notice, soundOn, typing, muted, holdUntil,
    start, answerByText, interrupt, toggleMute, toggleTyping, toggleSound, end, reset,
  }
}

/** Shows only what the customer heard. The server keeps the same words. */
function cutLastReply(all: CallLine[], heard: number): CallLine[] {
  const last = all.findLastIndex((item) => item.kind === 'agent')
  return all.map((item, index) => {
    if (index !== last || heard >= item.text.length) return item
    const part = item.text.slice(0, heard)
    return { ...item, text: (part.replace(/\s+\S*$/, '') || part).trim(), interrupted: true }
  })
}

function isLastCustomerLine(item: CallLine, index: number, all: CallLine[]): boolean {
  return item.kind === 'customer' && index === all.length - 1
}

function markLast(item: CallLine, index: number, all: CallLine[]): CallLine {
  return isLastCustomerLine(item, index, all) ? { ...item, unconfirmed: true } : item
}
