/** starting: loud, but it could still be a cough. */
export type SpeechStatus = 'silent' | 'starting' | 'speaking' | 'done'

const QUIETEST_SPEECH = 0.02
const MIN_SPEECH_MS = 250
/** Slow speakers pause for about a second, see docs/VOICE_RESULTS.md. */
const END_SILENCE_MS = 1200
const MAX_ANSWER_MS = 20_000
const FORGET_NOISE_MS = 400

const QUIETEST_INTERRUPTION = 0.05
const MIN_INTERRUPTION_MS = 350
/** At first the microphone only learns how loud the agent comes back from the speakers. */
const LEARN_ECHO_MS = 700
const LOUDER_THAN_ECHO = 1.6

/** Decides from the loudness when an answer begins and ends. Call it again and again with the current time. */
export function createAnswerDetector(alreadySpeaking = false) {
  let noise = 0.005
  let previous: number | null = null
  let voiced = 0
  let firstVoice = 0
  let lastVoice = 0
  let speaking = false

  return (level: number, now: number): SpeechStatus => {
    if (previous === null && alreadySpeaking) {
      speaking = true
      firstVoice = lastVoice = now
    }
    if (level > Math.max(QUIETEST_SPEECH, noise * 3)) {
      if (!voiced && !speaking) firstVoice = now
      voiced += now - (previous ?? now)
      lastVoice = now
      if (voiced >= MIN_SPEECH_MS) speaking = true
    } else {
      noise = noise * 0.95 + level * 0.05
      if (!speaking && now - lastVoice > FORGET_NOISE_MS) voiced = 0
    }
    previous = now

    if (!speaking) return voiced > 0 ? 'starting' : 'silent'
    return now - lastVoice >= END_SILENCE_MS || now - firstVoice >= MAX_ANSWER_MS ? 'done' : 'speaking'
  }
}

/** Notices a customer who speaks while the agent speaks. Without headphones, the agent is in the microphone too. */
export function createInterruptDetector() {
  let echo = 0
  let start: number | null = null
  let previous = 0
  let voiced = 0
  let lastVoice = 0

  return (level: number, now: number): SpeechStatus => {
    start ??= now
    const learning = now - start < LEARN_ECHO_MS
    if (!learning && level > Math.max(QUIETEST_INTERRUPTION, echo * LOUDER_THAN_ECHO)) {
      voiced += now - previous
      lastVoice = now
    } else {
      echo = Math.max(echo * 0.99, level)
      if (now - lastVoice > FORGET_NOISE_MS / 2) voiced = 0
    }
    previous = now
    if (voiced >= MIN_INTERRUPTION_MS) return 'speaking'
    return voiced > 0 ? 'starting' : 'silent'
  }
}
