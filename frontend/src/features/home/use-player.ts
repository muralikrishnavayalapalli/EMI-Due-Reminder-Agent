import { useEffect, useState } from 'react'

const STEP = 0.2

/** Moves a position from 0 to `total` seconds while it plays. */
export function usePlayer(total: number, start = 0) {
  const [position, setPosition] = useState(start)
  const [running, setRunning] = useState(false)
  const playing = running && position < total

  useEffect(() => {
    if (!playing) return
    const timer = window.setInterval(() => setPosition((now) => Math.min(total, now + STEP)), STEP * 1000)
    return () => window.clearInterval(timer)
  }, [playing, total])

  const toggle = () => {
    if (position >= total) setPosition(0)
    setRunning(!playing)
  }

  return { position, playing, toggle, seek: setPosition }
}
