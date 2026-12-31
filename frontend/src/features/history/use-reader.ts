import { useCallback, useEffect, useRef, useState } from 'react'
import { speak, type Speech } from '@/features/call/voice/speech'
import type { ReportLine } from './call-report-api'

/** Reads the saved words aloud, because no sound of the call is stored. */
export function useReader(lines: ReportLine[]) {
  /** The line that is being read, or was read last. */
  const [position, setPosition] = useState(-1)
  const [reading, setReading] = useState(false)
  const [silent, setSilent] = useState(false)
  const speech = useRef<Speech | null>(null)

  const stop = useCallback(() => {
    speech.current?.cancel()
    speech.current = null
    setReading(false)
  }, [])

  useEffect(() => () => speech.current?.cancel(), [])

  const read = (index: number) => {
    speech.current?.cancel()
    speech.current = null
    const next = lines.findIndex((line, place) => place >= index && line.text)
    if (next < 0) {
      setReading(false)
      return
    }
    setPosition(next)
    setReading(true)
    setSilent(false)
    const onDone = (heard: boolean) => {
      if (heard) read(next + 1)
      else {
        setReading(false)
        setSilent(true)
      }
    }
    speech.current = speak(lines[next].text.replaceAll('••••', 'hidden'), onDone, { speaker: lines[next].speaker })
  }

  const toggle = () => {
    if (reading) stop()
    else read(position >= lines.length - 1 ? 0 : Math.max(0, position))
  }

  return { position, reading, silent, read, toggle }
}
