import type { Speaker } from '@/lib/sound-picture'

const PLEASANT_VOICES = ['neerja', 'swara', 'heera', 'veena', 'priya', 'aria', 'jenny', 'sonia', 'samantha', 'zira']
/** 1 is the normal speed of the voice, which sounds slow in a call. */
const RATE = 1.2
/** Lower, so the two speakers differ even if the computer has only one voice. */
const CUSTOMER_PITCH = 0.8
const CHARACTERS_PER_SECOND = 14
/** Some online voices stop in the middle of a long text, so a long reply is cut between sentences. */
const MAX_PIECE = 180
/** Right after a cancel, some browsers throw the next text away too. */
const PAUSE_AFTER_CANCEL_MS = 250
const START_TIMEOUT_MS = 3000
const CHECK_EVERY_MS = 250
/** The browser says that it is silent this many times in a row: the end was not reported. */
const SILENT_CHECKS = 4

/** Voices that failed on this visit. */
const brokenVoices = new Set<string>()

export interface Speech {
  /** Stop now, without calling onDone. */
  cancel: () => void
  /** How much of the text the person has heard, in characters. */
  spokenCharacters: () => number
}

export function canSpeak(): boolean {
  return typeof window !== 'undefined' && 'speechSynthesis' in window && typeof SpeechSynthesisUtterance !== 'undefined'
}

/** Browsers load their voices on the first request, so ask early. */
export function prepareSpeech(): void {
  if (canSpeak()) speechSynthesis.getVoices()
}

/** Phones only allow speech that started with a tap, so this runs inside the first click. */
export function unlockSpeech(): void {
  if (canSpeak() && navigator.maxTouchPoints > 0) speechSynthesis.speak(new SpeechSynthesisUtterance(''))
}

/** Calls onDone(true) after the last word, or onDone(false) if no voice made a sound. */
export function speak(
  text: string,
  onDone: (heard: boolean) => void,
  { onSound, speaker = 'agent' }: { onSound?: () => void; speaker?: Speaker } = {},
): Speech {
  const pieces = cut(text)
  let finished = false
  let index = 0
  let pieceStart = 0
  let heard = 0
  let startedAt = 0
  let timer: number | undefined
  // The browser forgets an utterance, and its events, when nothing else holds it.
  let current: SpeechSynthesisUtterance | null = null

  const finish = (success: boolean) => {
    if (finished) return
    finished = true
    current = null
    window.clearTimeout(timer)
    onDone(success)
  }

  const play = () => {
    const piece = pieces[index]
    const voice = pickVoice(speechSynthesis.getVoices(), speaker)
    const utterance = new SpeechSynthesisUtterance(piece)
    current = utterance
    if (voice) utterance.voice = voice
    utterance.lang = voice?.lang ?? 'en-IN'
    utterance.rate = RATE
    if (speaker === 'customer') utterance.pitch = CUSTOMER_PITCH
    startedAt = 0
    const isCurrent = () => !finished && current === utterance

    const next = () => {
      if (!isCurrent()) return
      window.clearTimeout(timer)
      pieceStart += piece.length
      heard = pieceStart
      index += 1
      if (index < pieces.length) play()
      else finish(true)
    }

    const tryAnotherVoice = () => {
      if (!isCurrent()) return
      window.clearTimeout(timer)
      if (voice) brokenVoices.add(voice.name)
      const other = pickVoice(speechSynthesis.getVoices(), speaker)
      if (!voice || !other) {
        speechSynthesis.cancel()
        finish(false)
        return
      }
      current = null
      afterSilence(play)
    }

    const checkForEnd = (silentChecks: number) => {
      const silent = speechSynthesis.speaking ? 0 : silentChecks + 1
      if (silent >= SILENT_CHECKS) next()
      else timer = window.setTimeout(checkForEnd, CHECK_EVERY_MS, silent)
    }

    utterance.onstart = () => {
      if (!isCurrent()) return
      startedAt = performance.now()
      if (index === 0) onSound?.()
      window.clearTimeout(timer)
      timer = window.setTimeout(checkForEnd, CHECK_EVERY_MS, 0)
    }
    utterance.onboundary = (event) => {
      if (isCurrent()) heard = Math.max(heard, pieceStart + event.charIndex)
    }
    utterance.onend = next
    utterance.onerror = () => {
      // A voice that already spoke is not broken, so do not say the piece twice.
      if (startedAt) next()
      else tryAnotherVoice()
    }
    timer = window.setTimeout(tryAnotherVoice, START_TIMEOUT_MS)
    speechSynthesis.speak(utterance)
  }

  /** Cancels only if there is something to cancel. */
  const afterSilence = (action: () => void) => {
    if (!speechSynthesis.speaking && !speechSynthesis.pending) {
      action()
      return
    }
    speechSynthesis.cancel()
    timer = window.setTimeout(action, PAUSE_AFTER_CANCEL_MS)
  }

  afterSilence(play)

  return {
    cancel() {
      finished = true
      current = null
      window.clearTimeout(timer)
      speechSynthesis.cancel()
    },
    spokenCharacters() {
      if (!startedAt || heard > pieceStart) return heard
      const estimate = ((performance.now() - startedAt) / 1000) * CHARACTERS_PER_SECOND * RATE
      return Math.min(text.length, Math.round(pieceStart + estimate))
    },
  }
}

function cut(text: string): string[] {
  const sentences = text.match(/.+?(?:[.!?]+\s+|$)/gs) ?? [text]
  return sentences.reduce<string[]>((pieces, sentence) => {
    const last = pieces.length - 1
    if (last >= 0 && pieces[last].length + sentence.length <= MAX_PIECE) pieces[last] += sentence
    else pieces.push(sentence)
    return pieces
  }, [])
}

/** The agent gets the best voice, the customer in a replay gets the next one. */
function pickVoice(voices: SpeechSynthesisVoice[], speaker: Speaker): SpeechSynthesisVoice | undefined {
  const score = (voice: SpeechSynthesisVoice) => {
    const name = voice.name.toLowerCase()
    const language = voice.lang.replace('_', '-').toLowerCase()
    return (
      (language === 'en-in' ? 30 : language.startsWith('en') ? 10 : -50) +
      (/natural|neural|online/.test(name) ? 25 : 0) +
      (PLEASANT_VOICES.some((pleasant) => name.includes(pleasant)) ? 15 : 0)
    )
  }
  const [best, second] = voices
    .filter((voice) => voice.lang.toLowerCase().startsWith('en') && !brokenVoices.has(voice.name))
    .sort((a, b) => score(b) - score(a))
  return speaker === 'customer' ? (second ?? best) : best
}
