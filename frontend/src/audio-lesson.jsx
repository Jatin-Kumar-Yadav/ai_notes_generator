import { useEffect, useRef, useState } from 'react'

export default function AudioLesson({ endpoint, request }) {
  const player = useRef(null)
  const [lesson, setLesson] = useState(null)
  const [loading, setLoading] = useState(true)
  const [generating, setGenerating] = useState(false)
  const [error, setError] = useState('')
  const [speed, setSpeed] = useState(1)
  const artifact = lesson ? `${endpoint}/audio-lesson/${lesson.version}` : null

  useEffect(() => {
    const controller = new AbortController()
    request(`${endpoint}/audio-lesson`, { signal: controller.signal })
      .then((response) => response.json())
      .then((saved) => { setLesson(saved); setLoading(false) })
      .catch((failure) => {
        if (!controller.signal.aborted) {
          setError(failure.message)
          setLoading(false)
        }
      })
    return () => controller.abort()
  }, [endpoint, request])

  async function generate() {
    setGenerating(true)
    setError('')
    try {
      const response = await request(`${endpoint}/audio-lesson?regenerate=${Boolean(lesson)}`, { method: 'POST' })
      setLesson(await response.json())
    } catch (failure) {
      setError(failure.message)
    } finally {
      setGenerating(false)
    }
  }

  return (
    <section className="panel inspector audio-lesson" aria-label="Audio lesson">
      <h2>Audio lesson</h2>
      {loading && <p role="status">Checking for a saved audio lesson…</p>}
      {error && <p className="error" role="alert">{error}</p>}
      {lesson && <>
        <audio ref={player} controls preload="metadata" src={`${artifact}/lesson.wav`}
          aria-label="Play audio lesson" onLoadedMetadata={() => { player.current.playbackRate = speed }} />
        <p>Duration {Math.floor(lesson.duration_seconds / 60)}:{String(Math.floor(lesson.duration_seconds % 60)).padStart(2, '0')}</p>
        <div className="library-controls">
          <label>Speed <select value={speed} onChange={(event) => {
            const rate = Number(event.target.value)
            player.current.playbackRate = rate
            setSpeed(rate)
          }}>
            {[0.75, 1, 1.25, 1.5, 2].map((rate) => <option value={rate} key={rate}>{rate}×</option>)}
          </select></label>
          <a className="button secondary" href={`${artifact}/lesson.wav?download=true`}>Download audio</a>
          <a className="button secondary" href={`${artifact}/script.txt`} target="_blank" rel="noreferrer">Read script</a>
        </div>
      </>}
      <button className="button secondary" disabled={loading || generating} onClick={generate}>
        {generating ? 'Generating audio lesson…' : lesson ? 'Regenerate audio' : 'Generate audio'}
      </button>
    </section>
  )
}
