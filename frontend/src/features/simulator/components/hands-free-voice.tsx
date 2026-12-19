import { Mic, MicOff } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'

interface HandsFreeVoiceProps {
  disabled: boolean
  onAudioTurn: (audio: Blob) => Promise<string | null>
}

const SPEECH_THRESHOLD = 0.035
const SPEECH_TRIGGER_MS = 250
const SILENCE_END_MS = 1000
const MIN_RECORDING_MS = 900
const MAX_RECORDING_MS = 10000

export function HandsFreeVoice({ disabled, onAudioTurn }: HandsFreeVoiceProps) {
  const [enabled, setEnabled] = useState(false)
  const [status, setStatus] = useState('Hands-free voice is off')
  const callbackRef = useRef(onAudioTurn)
  const submitLock = useRef(false)

  useEffect(() => { callbackRef.current = onAudioTurn }, [onAudioTurn])

  useEffect(() => {
    if (!enabled || disabled) return

    let stream: MediaStream | null = null
    let context: AudioContext | null = null
    let analyser: AnalyserNode | null = null
    let monitorId: number | null = null
    let recorder: MediaRecorder | null = null
    let chunks: BlobPart[] = []
    let speechSince = 0
    let recordingSince = 0
    let lastVoiceAt = 0
    let processing = false
    let stopped = false

    const rms = () => {
      if (!analyser) return 0
      const samples = new Uint8Array(analyser.fftSize)
      analyser.getByteTimeDomainData(samples)
      let sum = 0
      for (const sample of samples) {
        const value = (sample - 128) / 128
        sum += value * value
      }
      return Math.sqrt(sum / samples.length)
    }

    const speakReply = (text: string) => new Promise<void>((resolve) => {
      if (!('speechSynthesis' in window) || !text.trim()) { resolve(); return }
      const utterance = new SpeechSynthesisUtterance(text)
      utterance.onend = () => resolve()
      utterance.onerror = () => resolve()
      window.speechSynthesis.speak(utterance)
    })

    const beginRecording = () => {
      if (!stream || processing || recorder?.state === 'recording') return
      try {
        const mimeType = MediaRecorder.isTypeSupported('audio/webm;codecs=opus')
          ? 'audio/webm;codecs=opus' : ''
        recorder = new MediaRecorder(stream, mimeType ? { mimeType } : undefined)
        chunks = []
        recordingSince = Date.now()
        lastVoiceAt = recordingSince
        recorder.ondataavailable = (event) => {
          if (event.data?.size) chunks.push(event.data)
        }
        recorder.onerror = () => setStatus('Microphone recording failed')
        recorder.onstop = async () => {
          const blob = new Blob(chunks, { type: recorder?.mimeType || 'audio/webm' })
          if (blob.size < 1000 || stopped || submitLock.current) {
            setStatus('Listening hands-free…')
            return
          }
          processing = true
          submitLock.current = true
          setStatus('Sending speech to the agent…')
          try {
            const reply = await callbackRef.current(blob)
            if (reply && !stopped) {
              setStatus('Agent speaking…')
              await speakReply(reply)
            }
          } catch {
            setStatus('Voice turn failed. Check the dashboard error and try again.')
          } finally {
            submitLock.current = false
            processing = false
            speechSince = 0
            if (!stopped) setStatus('Listening hands-free…')
          }
        }
        recorder.start(200)
        setStatus('Listening hands-free… speak naturally')
      } catch (error) {
        setStatus('Could not start recording: ' + (error instanceof Error ? error.message : String(error)))
      }
    }

    const monitor = () => {
      if (stopped || processing || !analyser) return
      const now = Date.now()
      const level = rms()
      if (recorder?.state === 'recording') {
        if (level >= SPEECH_THRESHOLD) lastVoiceAt = now
        if ((now - recordingSince >= MIN_RECORDING_MS && now - lastVoiceAt >= SILENCE_END_MS) ||
            now - recordingSince >= MAX_RECORDING_MS) {
          recorder.stop()
        }
        return
      }
      if (level >= SPEECH_THRESHOLD) {
        if (!speechSince) speechSince = now
        if (now - speechSince >= SPEECH_TRIGGER_MS) beginRecording()
      } else {
        speechSince = 0
      }
    }

    const setup = async () => {
      try {
        stream = await navigator.mediaDevices.getUserMedia({ audio: true })
        if (stopped) { stream.getTracks().forEach((track) => track.stop()); return }
        context = new AudioContext()
        analyser = context.createAnalyser()
        analyser.fftSize = 1024
        context.createMediaStreamSource(stream).connect(analyser)
        await context.resume()
        monitorId = window.setInterval(monitor, 50)
        setStatus('Listening hands-free… speak naturally')
      } catch (error) {
        setEnabled(false)
        setStatus('Microphone access failed: ' + (error instanceof Error ? error.message : String(error)))
      }
    }

    void setup()
    return () => {
      stopped = true
      if (monitorId !== null) window.clearInterval(monitorId)
      if (recorder?.state === 'recording') recorder.stop()
      stream?.getTracks().forEach((track) => track.stop())
      if (context) void context.close()
      window.speechSynthesis?.cancel()
    }
  }, [enabled, disabled])

  return (
    <div className="hands-free-control">
      <button type="button" disabled={disabled} aria-pressed={enabled} onClick={() => setEnabled((value) => !value)}>
        {enabled ? <MicOff size={16} /> : <Mic size={16} />}
        {enabled ? 'Turn hands-free off' : 'Start hands-free voice'}
      </button>
      <span role="status" aria-live="polite">{status}</span>
      <small>Automatic speech detection · turn-based audio upload. Headphones recommended.</small>
    </div>
  )
}
