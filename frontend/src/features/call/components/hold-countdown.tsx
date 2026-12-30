import { useEffect, useState } from 'react'
import { formatTime } from '@/lib/sound-picture'

const secondsUntil = (time: number) => Math.max(0, Math.ceil((time - Date.now()) / 1000))

export function HoldCountdown({ until }: { until: number }) {
  const [left, setLeft] = useState(() => secondsUntil(until))

  useEffect(() => {
    const timer = window.setInterval(() => setLeft(secondsUntil(until)), 500)
    return () => window.clearInterval(timer)
  }, [until])

  return (
    <>
      Take your time. The agent waits <span aria-live="off">{formatTime(left)}</span>
    </>
  )
}
