export type Speaker = 'agent' | 'customer'

export interface Segment {
  speaker: Speaker
  from: number
  to: number
}

export interface Bar {
  speaker: Speaker | null
  /** 0 for a pause, up to 1 for a loud moment. */
  height: number
  time: number
}

/** Looks random but is always the same, so a call keeps its shape. */
function pseudoRandom(index: number): number {
  const value = Math.sin(index * 12.9898 + 4.1) * 43758.5453
  return value - Math.floor(value)
}

export function soundPicture(segments: Segment[], total: number, count: number): Bar[] {
  return Array.from({ length: count }, (_, index) => {
    const time = ((index + 0.5) * total) / count
    const segment = segments.find((item) => time >= item.from && time < item.to)
    if (!segment) return { speaker: null, height: 0, time }
    const edge = Math.min(1, 0.35 + Math.min(time - segment.from, segment.to - time) * 0.8)
    return { speaker: segment.speaker, height: (0.28 + 0.72 * pseudoRandom(index + segments.length)) * edge, time }
  })
}

export function formatTime(seconds: number): string {
  return `${Math.floor(seconds / 60)}:${String(Math.floor(seconds % 60)).padStart(2, '0')}`
}
