export type SpeechStatus = 'waiting' | 'speaking' | 'done' | 'nothing'

const QUIETEST_SPEECH = 0.02
const MIN_SPEECH_MS = 250
/** Slow speakers pause for about a second, see docs/VOICE_RESULTS.md. */
const END_SILENCE_MS = 1200
const START_TIMEOUT_MS = 8000
const MAX_ANSWER_MS = 20_000

/** Decides from the loudness when an answer is finished. Call it again and again with the current time. */
export function createSpeechDetector() {
  let noise = 0.005
  let start: number | null = null
  let previous = 0
  let voiced = 0
  let lastVoice = 0
  let speaking = false

  return (level: number, now: number): SpeechStatus => {
    start ??= now
    const loud = level > Math.max(QUIETEST_SPEECH, noise * 3)
    if (loud) {
      voiced += previous ? now - previous : 0
      lastVoice = now
      if (voiced >= MIN_SPEECH_MS) speaking = true
    } else {
      noise = noise * 0.95 + level * 0.05
      if (!speaking && now - lastVoice > 400) voiced = 0
    }
    previous = now

    if (speaking) return now - lastVoice >= END_SILENCE_MS || now - start >= MAX_ANSWER_MS ? 'done' : 'speaking'
    return now - start >= START_TIMEOUT_MS ? 'nothing' : 'waiting'
  }
}
