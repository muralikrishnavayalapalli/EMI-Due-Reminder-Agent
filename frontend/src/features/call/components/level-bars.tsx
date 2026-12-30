import type { CSSProperties } from 'react'

const COUNT = 44

/** Fixed weights give the bars a natural shape. The loudness (--level) stretches them. */
const bars = Array.from({ length: COUNT }, (_, index) => {
  const random = Math.sin(index * 7.13) * 0.5 + 0.5
  const middle = 1 - Math.abs(index - COUNT / 2) / (COUNT / 2)
  return { weight: (0.3 + 0.7 * random) * (0.25 + 0.75 * middle), delay: -index * 0.09, speed: 0.7 + random * 0.8 }
})

export function LevelBars() {
  return (
    <div className="level-bars" aria-hidden="true">
      {bars.map((bar, index) => (
        <span
          key={index}
          style={{ '--weight': bar.weight, animationDelay: `${bar.delay}s`, animationDuration: `${bar.speed}s` } as CSSProperties}
        />
      ))}
    </div>
  )
}
