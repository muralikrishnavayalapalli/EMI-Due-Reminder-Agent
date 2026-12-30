import type { Bar } from '@/lib/sound-picture'

interface SoundBarsProps {
  bars: Bar[]
  /** Bars after this moment are pale. */
  position: number
}

export function SoundBars({ bars, position }: SoundBarsProps) {
  return (
    <div className="sound-bars" aria-hidden="true">
      {bars.map((bar) => (
        <span
          key={bar.time}
          className={`${bar.speaker ?? 'pause'} ${bar.time <= position ? 'heard' : ''}`}
          style={bar.speaker ? { height: `${Math.max(3, bar.height * 50)}%` } : undefined}
        />
      ))}
    </div>
  )
}
