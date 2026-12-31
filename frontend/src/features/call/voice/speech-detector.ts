/** starting: loud, but it could still be a cough. */
export type SpeechStatus = 'silent' | 'starting' | 'speaking' | 'done'

const QUIETEST_SPEECH = 0.02
const MIN_SPEECH_MS = 250
/** Slow speakers pause for about a second, see docs/VOICE_RESULTS.md. */
const END_SILENCE_MS = 1200
const MAX_ANSWER_MS = 20_000
const FORGET_NOISE_MS = 400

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

const QUIETEST_INTERRUPTION = 0.03
const SUSPICIOUS_MS = 150
/** At first the microphone only learns how loud the agent comes back from the speakers. */
const LEARN_ECHO_MS = 600
/** The last sound of the agent is still in the room when it stops. */
const GOES_QUIET_MS = 200
const LISTEN_MS = 700
const CONFIRM_MS = 100
const LOUDER_THAN_ECHO = 1.25
const MAX_LOUDER_THAN_ECHO = 3

/**
 * starting: louder than the agent alone, but maybe only a noise.
 * checking: the agent must be quiet now, so that its own sound cannot be taken for the customer.
 */
export type InterruptStatus = 'silent' | 'starting' | 'checking' | 'speaking'

/**
 * Notices a customer who speaks while the agent speaks. Without headphones the agent is in the microphone too,
 * so the detector asks for a short silence before it decides. It lives for the whole call and learns the room.
 */
export function createInterruptDetector() {
  let echo = 0
  let smooth = 0
  let margin = LOUDER_THAN_ECHO
  let learnUntil = 0
  let previous = 0
  let voiced = 0
  let lastVoice = 0
  let loudest = 0
  let checkingSince: number | null = null

  const restart = (now: number) => {
    checkingSince = null
    voiced = 0
    loudest = 0
    smooth = 0
    previous = now
  }

  return {
    /** A new reply begins. */
    restart,
    /** The first sound of the agent. */
    agentStarted(now: number) {
      if (!echo) learnUntil = now + LEARN_ECHO_MS
    },
    check(level: number, now: number): InterruptStatus {
      const passed = now - previous
      previous = now

      if (checkingSince !== null) {
        const quietFor = now - checkingSince
        if (quietFor >= GOES_QUIET_MS && level > QUIETEST_SPEECH) voiced += passed
        if (voiced >= CONFIRM_MS) return 'speaking'
        if (quietFor < GOES_QUIET_MS + LISTEN_MS) return 'checking'
        // It was the agent itself or a noise. Be more careful from now on.
        echo = Math.max(echo, loudest / margin)
        margin = Math.min(margin * 1.2, MAX_LOUDER_THAN_ECHO)
        restart(now)
        return 'silent'
      }

      // One loud word of the agent must not count too much.
      smooth += (level - smooth) * 0.5
      if (now < learnUntil) {
        echo = Math.max(echo, smooth)
        return 'silent'
      }
      if (smooth > Math.max(QUIETEST_INTERRUPTION, echo * margin)) {
        voiced += passed
        lastVoice = now
        loudest = Math.max(loudest, smooth)
      } else {
        // Not at once, or it would learn the voice of the customer as an echo.
        echo = smooth > echo ? echo + (smooth - echo) * 0.2 : echo * 0.99
        if (now - lastVoice > FORGET_NOISE_MS / 2) {
          voiced = 0
          loudest = 0
        }
      }
      if (voiced < SUSPICIOUS_MS) return voiced > 0 ? 'starting' : 'silent'
      checkingSince = now
      voiced = 0
      return 'checking'
    },
  }
}
