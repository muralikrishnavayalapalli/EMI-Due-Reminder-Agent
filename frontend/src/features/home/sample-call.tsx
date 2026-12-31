import { Pause, Play } from 'lucide-react'
import { SoundBars } from '@/components/shared/sound-bars'
import { formatTime, soundPicture } from '@/lib/sound-picture'
import { SAMPLE_LENGTH, sampleCall } from './sample-call-data'
import { usePlayer } from './use-player'

const bars = soundPicture(sampleCall, SAMPLE_LENGTH, 120)

export function SampleCall() {
  const { position, playing, toggle, seek } = usePlayer(SAMPLE_LENGTH, 20)
  const line = sampleCall.findLast((item) => item.from <= position) ?? sampleCall[0]

  return (
    <section className="sample-call" aria-label="Sample call">
      <div className="sample-line" aria-live="polite">
        <p className={`speaker ${line.speaker}`}>{line.speaker === 'agent' ? 'Agent' : 'Customer'}</p>
        <p className="sample-text">{line.text}</p>
      </div>
      <SoundBars bars={bars} position={position} />
      <div className="player">
        <button className="play-button" onClick={toggle} aria-label={playing ? 'Pause the sample call' : 'Play the sample call'}>
          {playing ? <Pause size={26} fill="currentColor" /> : <Play size={26} fill="currentColor" />}
        </button>
        <span className="time">{formatTime(position)}</span>
        <input
          type="range"
          aria-label="Position in the sample call"
          aria-valuetext={formatTime(position)}
          min={0}
          max={SAMPLE_LENGTH}
          step={0.5}
          value={position}
          onChange={(event) => seek(Number(event.target.value))}
        />
        <span className="time">{formatTime(SAMPLE_LENGTH)}</span>
      </div>
      <p className="sample-note">This sample has no sound. In the demo call, the agent speaks.</p>
    </section>
  )
}
