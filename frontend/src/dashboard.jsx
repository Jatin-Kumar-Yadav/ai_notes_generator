import { useEffect, useState } from 'react'
import { BookOpen, Layers3, Timer } from 'lucide-react'

export default function Dashboard({ request, compact = false }) {
  const [data, setData] = useState(null)
  const [error, setError] = useState('')
  useEffect(() => {
    const controller = new AbortController()
    request('/api/dashboard', { signal: controller.signal })
      .then((response) => response.json()).then(setData)
      .catch((failure) => {
        if (!controller.signal.aborted) setError(failure.message)
      })
    return () => controller.abort()
  }, [request])

  return (
    <section className={compact ? 'workspace-stats' : 'panel dashboard'} aria-label="Learning dashboard">
      {!compact && <h2>Learning dashboard</h2>}
      {error && <p className="error" role="alert">{error}</p>}
      {!data && !error && <p role="status">Loading study activity…</p>}
      {data && <>
        <dl className="dashboard-stats">
          {(compact ? [
            ['Saved lectures', data.lectures, BookOpen], ['Topics', data.topics, Layers3],
            ['Flashcards due', data.flashcards_due, Timer],
          ] : [
            ['Subjects', data.subjects], ['Saved lectures', data.lectures], ['Topics', data.topics],
            ['Quiz attempts', data.quiz_attempts], ['Flashcards due', data.flashcards_due],
            ['Quiz accuracy', data.quiz_accuracy === null ? '—' : `${Math.round(data.quiz_accuracy * 100)}%`],
          ]).map(([label, value, Icon]) => (
            <div key={label}>
              {Icon && <span className="workspace-stat-icon" aria-hidden="true"><Icon size={19} /></span>}
              <dt>{label}</dt><dd>{value}</dd>
            </div>
          ))}
        </dl>
        {!compact && <>
        <h3>Flashcard review</h3>
        {data.review_queue.length ? <ul>{data.review_queue.map((job) => (
          <li key={job.id}><a href={`?lecture=${job.id}&view=flashcards`}>{job.filename}</a><span>{job.count} due</span></li>
        ))}</ul> : <p>No flashcards are due.</p>}
        <h3>Topics to revisit</h3>
        {data.weak_topics.length ? <ul>{data.weak_topics.map((topic) => (
          <li key={topic.id}>
            <div><a href="?workspace=revision">{topic.title}</a> · {topic.lecture}</div>
            <span>{topic.correct} / {topic.assessed} correct</span>
          </li>
        ))}</ul> : <p>No topics below 80% with at least two graded answers.</p>}
        {data.recent_audio.length > 0 && <>
          <h3>Recent audio lessons</h3>
          <ul>{data.recent_audio.map((job) => (
            <li key={job.id}><a href={`?lecture=${job.id}&view=audio`}>{job.filename}</a></li>
          ))}</ul>
        </>}
        {data.timeline.length > 0 && <>
          <h3>Lecture timeline</h3>
          <ul>{data.timeline.map((job) => (
            <li key={job.id}><a href={`?lecture=${job.id}`}>{job.filename}</a>
              <time dateTime={job.lecture_date}>{job.lecture_date}</time></li>
          ))}</ul>
        </>}
        </>}
      </>}
    </section>
  )
}
