import { createAnswerDetector, createInterruptDetector } from './speech-detector'

const CHECK_EVERY_MS = 50
/** Smaller files hold no words. */
const MIN_BYTES = 1500
/** While nobody speaks, the recording starts again and again, so an answer has no long silence in front. */
const RESTART_WHEN_SILENT_MS = 3000
/** The last sound of the agent is still in the room. */
const ROOM_ECHO_MS = 300

/**
 * answer: wait for the customer and record the answer.
 * interrupt: the agent speaks, and only a clear voice counts.
 * off: ignore everything.
 */
export type ListeningMode = 'answer' | 'interrupt' | 'off'

export interface MicrophoneEvents {
  onLevel: (level: number) => void
  onSpeech: () => unknown
  /** Somebody may be interrupting. The agent must be quiet until onSpeech or onFalseAlarm. */
  onMaybeSpeech: () => unknown
  onFalseAlarm: () => unknown
  /** null: it was only a noise. */
  onAnswer: (recording: Blob | null) => unknown
}

export function canRecord(): boolean {
  return (
    typeof MediaRecorder !== 'undefined' &&
    typeof AudioContext !== 'undefined' &&
    Boolean(navigator.mediaDevices?.getUserMedia)
  )
}

/** Stays open for the whole call, like a phone. */
export class Microphone {
  private mode: ListeningMode = 'off'
  private recorder: MediaRecorder | null = null
  private recordingSince = 0
  private deafUntil = 0
  private speaking = false
  private checking = false
  private detect = createAnswerDetector()
  /** One for the whole call, because it learns how loud the agent is in this room. */
  private readonly interruption = createInterruptDetector()
  private readonly samples: Float32Array<ArrayBuffer>
  private readonly timer: number
  private readonly stream: MediaStream
  private readonly context: AudioContext
  private readonly analyser: AnalyserNode
  private readonly events: MicrophoneEvents

  static async open(events: MicrophoneEvents): Promise<Microphone> {
    const stream = await navigator.mediaDevices.getUserMedia({
      // "all" also removes the voice of the agent, which does not come from a web call. Older browsers read it as true.
      audio: { echoCancellation: { ideal: 'all' }, noiseSuppression: true, autoGainControl: true } as MediaTrackConstraints,
    })
    const context = new AudioContext()
    if (context.state === 'suspended') await context.resume()
    return new Microphone(stream, context, events)
  }

  private constructor(stream: MediaStream, context: AudioContext, events: MicrophoneEvents) {
    this.stream = stream
    this.context = context
    this.events = events
    this.analyser = context.createAnalyser()
    this.analyser.fftSize = 1024
    this.samples = new Float32Array(this.analyser.fftSize)
    context.createMediaStreamSource(stream).connect(this.analyser)
    this.timer = window.setInterval(() => this.check(), CHECK_EVERY_MS)
  }

  setMode(mode: ListeningMode): void {
    if (mode === this.mode) return
    if (this.mode === 'interrupt') this.deafUntil = performance.now() + ROOM_ECHO_MS
    this.mode = mode
    this.speaking = false
    this.discard()
    this.detect = createAnswerDetector()
    this.interruption.restart(performance.now())
    if (mode === 'off') this.events.onLevel(0)
    this.stopChecking()
  }

  agentStarted(): void {
    this.interruption.agentStarted(performance.now())
  }

  /** A muted microphone sends silence, also to this page. */
  setMuted(muted: boolean): void {
    this.stream.getAudioTracks().forEach((track) => {
      track.enabled = !muted
    })
  }

  close(): void {
    window.clearInterval(this.timer)
    this.discard()
    this.mode = 'off'
    this.events.onLevel(0)
    this.stream.getTracks().forEach((track) => track.stop())
    void this.context.close()
  }

  private check(): void {
    const now = performance.now()
    if (this.mode === 'off' || now < this.deafUntil) return
    const level = this.readLevel()
    this.events.onLevel(level)
    if (this.mode === 'interrupt') {
      this.checkInterruption(level, now)
      return
    }

    const status = this.detect(level, now)
    if (!this.recorder || (status === 'silent' && now - this.recordingSince > RESTART_WHEN_SILENT_MS)) this.record(now)
    if (status === 'speaking' && !this.speaking) {
      this.speaking = true
      this.events.onSpeech()
    }
    if (status === 'done') this.finish()
  }

  private checkInterruption(level: number, now: number): void {
    const status = this.interruption.check(level, now)
    if (status === 'silent') {
      this.discard()
      this.stopChecking()
      return
    }
    // Record from the first sound, so that no word is lost.
    if (!this.recorder) this.record(now)
    if (status === 'checking' && !this.checking) {
      this.checking = true
      this.events.onMaybeSpeech()
    }
    if (status !== 'speaking') return
    this.checking = false
    this.mode = 'answer'
    this.detect = createAnswerDetector(true)
    this.speaking = true
    this.events.onSpeech()
  }

  /** The agent may go on. */
  private stopChecking(): void {
    if (!this.checking) return
    this.checking = false
    this.events.onFalseAlarm()
  }

  private record(now: number): void {
    this.discard()
    this.recorder = new MediaRecorder(this.stream)
    this.recordingSince = now
    this.recorder.start()
  }

  private discard(): void {
    if (this.recorder && this.recorder.state !== 'inactive') this.recorder.stop()
    this.recorder = null
  }

  private finish(): void {
    const recorder = this.recorder
    this.recorder = null
    this.speaking = false
    this.mode = 'off'
    this.events.onLevel(0)
    if (!recorder) return
    recorder.ondataavailable = ({ data }) => {
      const recording = new Blob([data], { type: recorder.mimeType || 'audio/webm' })
      this.events.onAnswer(recording.size >= MIN_BYTES ? recording : null)
    }
    recorder.stop()
  }

  private readLevel(): number {
    this.analyser.getFloatTimeDomainData(this.samples)
    return Math.sqrt(this.samples.reduce((sum, value) => sum + value * value, 0) / this.samples.length)
  }
}
