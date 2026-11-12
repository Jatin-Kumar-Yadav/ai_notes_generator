import { useEffect, useState } from 'react'

export default function WorkspaceEvaluation({ request }) {
  const [lectures, setLectures] = useState(null)
  const [lecture, setLecture] = useState('')
  const [evidence, setEvidence] = useState(null)
  const [error, setError] = useState('')

  useEffect(() => {
    const controller = new AbortController()
    request('/api/library/search?sort=newest', { signal: controller.signal })
      .then((response) => response.json())
      .then((jobs) => {
        if (controller.signal.aborted) return
        const completed = jobs.filter((job) => job.status === 'complete')
        setLectures(completed)
        setLecture(completed[0]?.id ?? '')
      })
      .catch((failure) => { if (!controller.signal.aborted) setError(failure.message) })
    return () => controller.abort()
  }, [request])

  useEffect(() => {
    if (!lecture) return
    const controller = new AbortController()
    setEvidence(null)
    setError('')
    request(`/api/jobs/${lecture}/evaluation`, { signal: controller.signal })
      .then((response) => response.json())
      .then((result) => { if (!controller.signal.aborted) setEvidence(result) })
      .catch((failure) => { if (!controller.signal.aborted) setError(failure.message) })
    return () => controller.abort()
  }, [lecture, request])

  return <>
    <div className="workspace-heading">
      <div><h2>Model evaluation</h2><p>Inspect the evidence produced by a completed lecture run.</p></div>
      {lecture && <a href={`?lecture=${lecture}&view=inspector`} className="button secondary">Open processing inspector</a>}
    </div>
    {error && <p className="error" role="alert">{error}</p>}
    {lectures?.length === 0 && <p>Complete a lecture to see its processing evidence.</p>}
    {lectures?.length > 0 && (
      <label className="library-controls">Lecture
        <select value={lecture} onChange={(event) => setLecture(event.target.value)}>
          {lectures.map((job) => (
            <option key={job.id} value={job.id}>{job.title} · {new Date(job.created_at).toLocaleString()}</option>
          ))}
        </select>
      </label>
    )}
    {!error && (!lectures || (lecture && !evidence)) && <p role="status">Loading evaluation evidence…</p>}
    {evidence && <>
      <dl className="evaluation-stats">
        {[
          ['Transcript segments', evidence.transcript_segments],
          ['Sampled frames', evidence.sampled_frames],
          ['Selected keyframes', evidence.keyframes],
          ['OCR predictions', evidence.ocr_predictions],
        ].map(([label, value]) => (
          <div className="panel" key={label}><dt>{label}</dt><dd>{value ?? 'Unavailable'}</dd></div>
        ))}
      </dl>
      <section className="panel evaluation-evidence">
        <h3>Processing coverage</h3>
        <p>{evidence.source_mode === 'youtube_transcript' ? 'Transcript-only run' : 'Video and audio run'}</p>
        <ul>
          <li>{evidence.timestamped_segments} timestamped transcript segments</li>
          <li>{evidence.keyframes_with_speech} keyframes matched to nearby speech</li>
          <li>{evidence.equation_crops} saved equation crops</li>
        </ul>
        {evidence.timeline.length > 0 && <>
          <h3>Stage timings</h3>
          <ul>{evidence.timeline.map((event, index) => (
            <li key={index}>{event.stage}{typeof event.duration_seconds === 'number'
              ? ` · ${event.duration_seconds.toFixed(2)} s` : ''}</li>
          ))}</ul>
        </>}
      </section>
      <section className="panel evaluation-evidence">
        <h3>Benchmark scores</h3>
        <p>Accuracy, precision, recall, and F1 require labeled examples. No benchmark scores have been recorded.</p>
      </section>
    </>}
  </>
}
