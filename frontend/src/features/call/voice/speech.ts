const PLEASANT_VOICES = ['neerja', 'swara', 'heera', 'veena', 'priya', 'aria', 'jenny', 'sonia', 'samantha', 'zira']
const RATE = 0.95
const CHARACTERS_PER_SECOND = 14

export interface Speech {
  /** Stop now, without calling onDone. */
  cancel: () => void
  /** How much of the text the person has heard, in characters. */
  spokenCharacters: () => number
}

export function canSpeak(): boolean {
  return typeof window !== 'undefined' && 'speechSynthesis' in window && typeof SpeechSynthesisUtterance !== 'undefined'
}

/** Phones only allow speech that started with a tap, so this runs inside the first click. */
export function unlockSpeech(): void {
  if (canSpeak()) speechSynthesis.speak(new SpeechSynthesisUtterance(''))
}

export function speak(text: string, onDone: () => void): Speech {
  // One piece per sentence: some browsers stop in the middle of a long text.
  const sentences = text.match(/[^.!?]+[.!?]*\s*/g) ?? [text]
  const voice = pickVoice(speechSynthesis.getVoices())
  let finished = false
  let heard = 0
  let sentenceStart = 0
  let startedAt = 0

  const finish = () => {
    if (finished) return
    finished = true
    window.clearTimeout(guard)
    onDone()
  }

  speechSynthesis.cancel()
  let offset = 0
  const utterances = sentences.map((sentence, index) => {
    const utterance = new SpeechSynthesisUtterance(sentence)
    const start = offset
    offset += sentence.length
    if (voice) utterance.voice = voice
    utterance.lang = voice?.lang ?? 'en-IN'
    utterance.rate = RATE
    utterance.onstart = () => {
      sentenceStart = start
      heard = Math.max(heard, start)
      startedAt = performance.now()
    }
    utterance.onboundary = (event) => {
      heard = Math.max(heard, start + event.charIndex)
    }
    utterance.onend = () => {
      heard = start + sentence.length
      if (index === sentences.length - 1) finish()
    }
    utterance.onerror = finish
    return utterance
  })
  utterances.forEach((utterance) => speechSynthesis.speak(utterance))
  // Some browsers never report the end.
  const guard = window.setTimeout(finish, 4000 + text.length * 160)

  return {
    cancel() {
      finished = true
      window.clearTimeout(guard)
      speechSynthesis.cancel()
    },
    spokenCharacters() {
      if (!startedAt) return 0
      if (heard > sentenceStart) return heard
      const estimate = ((performance.now() - startedAt) / 1000) * CHARACTERS_PER_SECOND * RATE
      return Math.min(text.length, Math.round(sentenceStart + estimate))
    },
  }
}

function pickVoice(voices: SpeechSynthesisVoice[]): SpeechSynthesisVoice | undefined {
  const score = (voice: SpeechSynthesisVoice) => {
    const name = voice.name.toLowerCase()
    const language = voice.lang.replace('_', '-').toLowerCase()
    return (
      (language === 'en-in' ? 30 : language.startsWith('en') ? 10 : -50) +
      (/natural|neural|online/.test(name) ? 25 : 0) +
      (PLEASANT_VOICES.some((pleasant) => name.includes(pleasant)) ? 15 : 0)
    )
  }
  return [...voices].sort((a, b) => score(b) - score(a)).find((voice) => voice.lang.toLowerCase().startsWith('en'))
}
