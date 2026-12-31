import { useCallback, useEffect, useRef, useState } from 'react'
import { CallApiError, sendRecording, sendText, startCall } from './api/call-api'
import { explainStartError, hideDigits } from './call-text'
import type { AgentState, CallLine, CallPhase, TurnAnswer } from './call-types'
import type { DemoCustomer } from './customers'
import { canRecord, Microphone, type Recording } from './voice/microphone'
import { canSpeak, prepareSpeech, speak, unlockSpeech, type Speech } from './voice/speech'

const NOTHING_HEARD = 'I did not hear anything. Press the button and speak, or type your answer.'
const NO_VOICE = 'Your browser did not play the voice. Please read the answer in the transcript.'
const NO_MICROPHONE = 'The microphone is not available. You can type your answers.'

function line(kind: CallLine['kind'], text: string): CallLine {
  return { id: crypto.randomUUID(), kind, text }
}

export function useCall(onLevel: (level: number) => void) {
  const [phase, setPhase] = useState<CallPhase>('choose')
  const [customer, setCustomer] = useState<DemoCustomer | null>(null)
  const [agentState, setAgentState] = useState<AgentState>('GREETING')
  const [lines, setLines] = useState<CallLine[]>([])
  const [disposition, setDisposition] = useState<string | null>(null)
  const [notice, setNotice] = useState<string | null>(null)
  const [soundOn, setSoundOn] = useState(canSpeak)
  /** The same value for code that waits for the server while somebody presses the button. */
  const sound = useRef(soundOn)
  const [typing, setTyping] = useState(() => !canRecord())
  const [holdUntil, setHoldUntil] = useState<number | null>(null)

  /** Goes up when a call ends or a new one starts. Answers of an older call are ignored. */
  const run = useRef(0)
  const sessionId = useRef('')
  const busy = useRef(false)
  const speech = useRef<Speech | null>(null)
  const interruptAt = useRef(0)
  const microphone = useRef<Microphone | null>(null)
  const recording = useRef<Recording | null>(null)

  const release = useCallback(() => {
    run.current += 1
    busy.current = false
    interruptAt.current = 0
    speech.current?.cancel()
    speech.current = null
    recording.current?.cancel()
    recording.current = null
    microphone.current?.close()
    microphone.current = null
    setHoldUntil(null)
  }, [])

  useEffect(() => {
    prepareSpeech()
    return release
  }, [release])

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
    })
  }

  const start = async (chosen: DemoCustomer) => {
    if (busy.current) return
    release()
    busy.current = true
    const current = run.current
    if (sound.current) unlockSpeech()
    setCustomer(chosen)
    setNotice(null)
    setPhase('starting')
    try {
      const call = await startCall(chosen.accountId)
      if (current !== run.current) return
      sessionId.current = call.sessionId
      setAgentState(call.state)
      setDisposition(null)
      setLines([line('agent', call.reply)])
      say(call.reply, 'your-turn')
    } catch (error) {
      if (current !== run.current) return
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
    const checkIsOver = answer.state === 'NEGOTIATING' || answer.ended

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

  const pressMicrophone = async () => {
    if (phase === 'listening') {
      recording.current?.finish()
      return
    }
    if (busy.current || (phase !== 'your-turn' && phase !== 'speaking')) return
    const current = run.current
    busy.current = true
    if (speech.current) {
      // 0 means that no sound came yet, so the customer answers what is on the screen.
      interruptAt.current = speech.current.spokenCharacters()
      speech.current.cancel()
      speech.current = null
    }
    setNotice(null)
    setHoldUntil(null)
    setPhase('listening')
    try {
      microphone.current ??= new Microphone()
      const opened = microphone.current
      await opened.open()
      if (current !== run.current) {
        opened.close()
        return
      }
      recording.current = opened.record({
        onLevel,
        onEnd: (blob) => {
          recording.current = null
          busy.current = false
          // Windows makes other sounds quieter while a microphone is open. That includes the agent.
          opened.close()
          if (current !== run.current) return
          if (!blob) {
            setNotice(NOTHING_HEARD)
            setPhase('your-turn')
            return
          }
          setLines((before) => before.filter((item) => !item.unconfirmed))
          void turn(() => sendRecording(sessionId.current, blob, interruptAt.current))
        },
      })
    } catch {
      if (current !== run.current) return
      busy.current = false
      setNotice(NO_MICROPHONE)
      setTyping(true)
      setPhase('your-turn')
    }
  }

  const toggleTyping = () => {
    if (phase === 'listening') {
      recording.current?.cancel()
      recording.current = null
      busy.current = false
      onLevel(0)
      setPhase('your-turn')
    }
    setTyping(!typing)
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

  // The agent waits as long as it promised, and then asks once if somebody is still there.
  const holdIsOver = useCallback(() => {
    if (phase !== 'your-turn' || busy.current) return
    void turn(() => sendText(sessionId.current, ''))
    // eslint-disable-next-line react-hooks/exhaustive-deps -- `turn` is new in every render; phase is what matters.
  }, [phase])

  useEffect(() => {
    if (!holdUntil) return
    const timer = window.setTimeout(holdIsOver, Math.max(0, holdUntil - Date.now()))
    return () => window.clearTimeout(timer)
  }, [holdUntil, holdIsOver])

  return {
    phase, customer, agentState, lines, disposition, notice, soundOn, typing, holdUntil,
    start, answerByText, pressMicrophone, toggleTyping, toggleSound, end, reset,
  }
}

function isLastCustomerLine(item: CallLine, index: number, all: CallLine[]): boolean {
  return item.kind === 'customer' && index === all.length - 1
}

function markLast(item: CallLine, index: number, all: CallLine[]): CallLine {
  return isLastCustomerLine(item, index, all) ? { ...item, unconfirmed: true } : item
}
