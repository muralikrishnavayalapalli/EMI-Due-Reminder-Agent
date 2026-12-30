import { createSpeechDetector } from './speech-detector'

const CHECK_EVERY_MS = 50
/** Smaller files hold no words. */
const MIN_BYTES = 1500
const MAX_WITHOUT_METER_MS = 20_000

export interface Recording {
  /** The person is finished: send what was said. */
  finish: () => void
  /** Throw the recording away. */
  cancel: () => void
}

interface RecordingOptions {
  onLevel: (level: number) => void
  /** null: there was nothing to send. */
  onEnd: (recording: Blob | null) => void
}

export function canRecord(): boolean {
  return typeof MediaRecorder !== 'undefined' && Boolean(navigator.mediaDevices?.getUserMedia)
}

/** One microphone for one call, so the browser asks for permission only once. */
export class Microphone {
  private stream: MediaStream | null = null
  private context: AudioContext | null = null

  async open(): Promise<void> {
    if (!this.stream?.active) {
      this.stream = await navigator.mediaDevices.getUserMedia({
        audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true },
      })
    }
    if (typeof AudioContext !== 'undefined') {
      this.context ??= new AudioContext()
      if (this.context.state === 'suspended') await this.context.resume()
    }
  }

  record({ onLevel, onEnd }: RecordingOptions): Recording {
    if (!this.stream) throw new Error('Open the microphone first')
    const recorder = new MediaRecorder(this.stream)
    const chunks: Blob[] = []
    const detect = createSpeechDetector()
    const meter = this.context ? createMeter(this.context, this.stream) : null
    let keep = true
    let stopped = false

    const stop = (keepIt: boolean) => {
      if (stopped) return
      stopped = true
      keep = keepIt
      window.clearInterval(timer)
      window.clearTimeout(limit)
      meter?.disconnect()
      onLevel(0)
      if (recorder.state !== 'inactive') recorder.stop()
    }

    recorder.ondataavailable = (event) => {
      if (event.data.size) chunks.push(event.data)
    }
    recorder.onstop = () => {
      const blob = new Blob(chunks, { type: recorder.mimeType || 'audio/webm' })
      onEnd(keep && blob.size >= MIN_BYTES ? blob : null)
    }

    const timer = window.setInterval(() => {
      if (!meter) return
      const level = meter.read()
      onLevel(level)
      const status = detect(level, performance.now())
      if (status === 'done') stop(true)
      if (status === 'nothing') stop(false)
    }, CHECK_EVERY_MS)
    // Without a loudness meter the person ends the answer, or this limit does.
    const limit = window.setTimeout(() => stop(true), meter ? MAX_WITHOUT_METER_MS * 2 : MAX_WITHOUT_METER_MS)

    recorder.start()
    return {
      finish: () => stop(true),
      cancel: () => {
        recorder.onstop = null
        stop(false)
      },
    }
  }

  close(): void {
    this.stream?.getTracks().forEach((track) => track.stop())
    this.stream = null
    void this.context?.close()
    this.context = null
  }
}

function createMeter(context: AudioContext, stream: MediaStream) {
  const source = context.createMediaStreamSource(stream)
  const analyser = context.createAnalyser()
  analyser.fftSize = 1024
  source.connect(analyser)
  const samples = new Float32Array(analyser.fftSize)

  return {
    read() {
      analyser.getFloatTimeDomainData(samples)
      return Math.sqrt(samples.reduce((sum, value) => sum + value * value, 0) / samples.length)
    },
    disconnect() {
      source.disconnect()
    },
  }
}
