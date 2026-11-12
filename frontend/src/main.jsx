import { useEffect, useRef, useState } from 'react'
import Markdown, { defaultUrlTransform } from 'react-markdown'
import remarkMath from 'remark-math'
import rehypeKatex from 'rehype-katex'
import 'katex/dist/katex.min.css'
import './styles.css'
import Revision from './revision.jsx'
import StudyChat from './study-chat.jsx'
import LectureLibrary, { RecentNotes, StudyTools } from './library.jsx'
import Dashboard from './dashboard.jsx'
import WorkspaceShell, { WorkspaceSettings, workspacePreferences } from './workspace-shell.jsx'
import WorkspaceEvaluation from './evaluation.jsx'
import { ArrowRight, Library, Sparkles } from 'lucide-react'
import Quiz from './quiz.jsx'
import AudioLesson from './audio-lesson.jsx'
import NoteEditor from './note-editor.jsx'

const inputFormats = '.mp4,.mkv,.avi,.mov'
const imagePath = /^\.\.\/detected_keyframes\/lecture\/(keyframe_\d+_\d+(?:\.\d+)?s\.jpg)$/

async function request(url, options) {
  const response = await fetch(url, options)
  if (!response.ok) {
    const error = await response.json().catch(() => null)
    const failure = new Error(typeof error?.detail === 'string' ? error.detail : 'The local server could not complete the request.')
    failure.status = response.status
    throw failure
  }
  return response
}
async function printNotes() {
  const images = Array.from(document.querySelectorAll('.notes img'))
  for (const image of images) image.loading = 'eager'
  await Promise.allSettled([document.fonts.ready, ...images.map((image) => image.decode())])
  window.print()
}

function lectureSeconds(timestamp) {
  return timestamp.includes(':')
    ? timestamp.split(':').reduce((minutes, value) => minutes * 60 + Number(value), 0)
    : Number.parseFloat(timestamp)
}

const timeRange = /\[(\d+:[0-5]\d(?:\.\d+)?|\d+(?:\.\d+)?s)\s*[-–—]\s*(\d+:[0-5]\d(?:\.\d+)?|\d+(?:\.\d+)?s)\]/

function LecturePlayer({ endpoint, player, notes, onError, videoError }) {
  const [section, setSection] = useState(null)
  const [follow, setFollow] = useState(false)
  const previous = useRef(null)

  function trackPlayback() {
    if (!player.current || !notes.current) return
    const time = player.current.currentTime
    const match = Array.from(notes.current.querySelectorAll('[data-lecture-start]')).reduce((best, heading) => {
      const { lectureStart, lectureEnd } = heading.dataset
      if (time < Number(lectureStart) || time > Number(lectureEnd)) return best
      return !best || Number(lectureStart) >= Number(best.dataset.lectureStart) ? heading : best
    }, null)
    if (match === previous.current) return
    previous.current?.classList.remove('active-lecture-section')
    previous.current = match
    match?.classList.add('active-lecture-section')
    setSection(match)
    if (follow) match?.scrollIntoView({ block: 'nearest' })
  }

  return (
    <aside className="lecture-player" aria-label="Lecture playback">
      <video ref={player} controls preload="metadata" src={`${endpoint}/video`}
        aria-label="Original lecture video" onError={onError} onTimeUpdate={trackPlayback} onSeeked={trackPlayback} />
      {videoError ? <p>This browser could not play the original lecture video.</p> : <>
        <label><input type="checkbox" checked={follow} onChange={(event) => {
          setFollow(event.target.checked)
          if (event.target.checked) section?.scrollIntoView({ block: 'nearest' })
        }} /> Follow playback in notes</label>
        {section && <p>
          <button type="button" className="button secondary" onClick={() => section.scrollIntoView({ block: 'nearest' })}>
            Current section
          </button>
          {' '}{section.dataset.lectureHeading}
        </p>}
      </>}
    </aside>
  )
}

function seekLecture(player, sourceUrl, seconds, scroll) {
  if (sourceUrl) {
    window.open(`${sourceUrl}&t=${Math.floor(seconds)}s`, '_blank', 'noopener,noreferrer')
    return
  }
  const video = player.current
  if (!video || video.error) return
  video.currentTime = seconds
  if (scroll || !window.matchMedia('(min-width: 900px)').matches) {
    video.scrollIntoView({ block: 'center' })
  }
}

function Notes({ endpoint, markdown, sourceUrl, player }) {
  const notes = useRef(null)
  const [videoError, setVideoError] = useState(false)

  function jump(seconds) {
    seekLecture(player, sourceUrl, seconds, false)
  }

  function heading(Tag) {
    return ({ node, children }) => {
      const source = node.children.at(-1)?.value ?? ''
      const range = timeRange.exec(source)
      const start = range ? lectureSeconds(range[1]) : null
      const end = range ? lectureSeconds(range[2]) : null
      const valid = range && end >= start
      return (
        <Tag data-lecture-start={valid ? start : undefined} data-lecture-end={valid ? end : undefined}
          data-lecture-heading={valid ? node.children.map((child) => child.value ?? child.children?.[0]?.value ?? '')
            .join('').replace(timeRange, '').trim() : undefined}>
          {children}
          {valid && !videoError && (
            <button type="button" className="timestamp" onClick={() => jump(start)}>
              Jump to {range[1]}
            </button>
          )}
        </Tag>
      )
    }
  }

  return (
    <article className={`notes${sourceUrl ? '' : ' with-player'}`}>
      {sourceUrl ? <p><a href={sourceUrl} target="_blank" rel="noreferrer">Watch on YouTube</a></p> : (
        <LecturePlayer endpoint={endpoint} player={player} notes={notes} videoError={videoError}
          onError={() => setVideoError(true)} />
      )}
      <div className="note-content" ref={notes}>
      <Markdown
        remarkPlugins={[remarkMath]}
        rehypePlugins={[rehypeKatex]}
        skipHtml
        urlTransform={(url, key) => {
          if (key !== 'src') return defaultUrlTransform(url)
          const match = imagePath.exec(url)
          return match ? `${endpoint}/frames/${match[1]}` : ''
        }}
        components={{
          h2: heading('h2'),
          h3: heading('h3'),
          h4: heading('h4'),
          img: ({ src, alt }) => {
            if (!src) return null
            const timestamp = /_(\d+(?:\.\d+)?)s\.jpg$/.exec(src)?.[1]
            const image = <img src={src} alt={alt} loading="lazy" />
            return timestamp && !videoError ? (
              <button type="button" className="screenshot-jump"
                aria-label={`Jump to screenshot at ${timestamp} seconds`}
                onClick={() => jump(Number(timestamp))}>
                {image}
              </button>
            ) : image
          },
        }}
      >
        {markdown}
      </Markdown>
      </div>
    </article>
  )
}

function useJobData(url) {
  const [data, setData] = useState(null)
  const [error, setError] = useState('')
  useEffect(() => {
    const controller = new AbortController()
    setData(null)
    setError('')
    request(url, { signal: controller.signal })
      .then((response) => response.json())
      .then((result) => {
        if (!controller.signal.aborted) setData(result)
      })
      .catch((failure) => {
        if (!controller.signal.aborted) setError(failure.message)
      })
    return () => controller.abort()
  }, [url])
  return { data, error }
}

function Flashcards({ endpoint }) {
  const { data: cards, error } = useJobData(`${endpoint}/flashcards`)
  const [scheduled, setScheduled] = useState({})
  const [revealed, setRevealed] = useState(false)
  const [saving, setSaving] = useState(false)
  const [reviewError, setReviewError] = useState('')
  const dueDate = (card) => scheduled[card.id] ?? card.due_at
  const due = cards?.filter((card) => !dueDate(card) || Date.parse(dueDate(card)) <= Date.now())
  const card = due?.[0]
  const next = cards?.map(dueDate).filter(Boolean).sort()[0]

  async function grade(value) {
    setSaving(true)
    setReviewError('')
    try {
      const response = await request(`${endpoint}/flashcards/${card.id}/review`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ grade: value }),
      })
      const result = await response.json()
      setScheduled((previous) => ({ ...previous, [card.id]: result.due_at }))
      setRevealed(false)
    } catch (failure) {
      setReviewError(failure.message)
    } finally {
      setSaving(false)
    }
  }

  return (
    <section className="panel inspector" aria-label="Flashcard review">
      <h2>Flashcard review</h2>
      {(error || reviewError) && <p className="error" role="alert">{error || reviewError}</p>}
      {!error && !cards && <p>Loading flashcards…</p>}
      {cards?.length === 0 && <p>No formulas or definitions were found for flashcards.</p>}
      {cards?.length > 0 && !card && <p>All caught up. Next review {new Date(next).toLocaleString()}.</p>}
      {card && (
        <>
          <p>{due.length} due</p>
          <h3>
            <Markdown remarkPlugins={[remarkMath]} rehypePlugins={[rehypeKatex]} skipHtml
              components={{ p: ({ children }) => <>{children}</>, img: () => null, a: ({ children }) => <>{children}</> }}>
              {card.question}
            </Markdown>
          </h3>
          {revealed ? (
            <>
              <Markdown remarkPlugins={[remarkMath]} rehypePlugins={[rehypeKatex]} skipHtml
                components={{ img: () => null }}>
                {card.answer}
              </Markdown>
              <div className="library-controls">
                {['again', 'hard', 'good'].map((value) => (
                  <button className="button secondary" disabled={saving} key={value} onClick={() => grade(value)}>
                    {value[0].toUpperCase() + value.slice(1)}
                  </button>
                ))}
              </div>
            </>
          ) : <button className="button secondary" onClick={() => setRevealed(true)}>Show answer</button>}
        </>
      )}
    </section>
  )
}

function TranscriptInspector({ endpoint, onSeek }) {
  const { data, error } = useJobData(`${endpoint}/transcript`)
  const [query, setQuery] = useState('')
  const [page, setPage] = useState(0)
  const search = query.trim().toLowerCase()
  const matches = data?.segments.filter((segment) => segment.text.toLowerCase().includes(search)) ?? []
  const pageSize = 40
  const pages = Math.ceil(matches.length / pageSize)
  return (
    <div className="transcript-inspector">
      <label>Search transcript <input type="search" value={query} onChange={(event) => {
        setQuery(event.target.value)
        setPage(0)
      }} /></label>
      {error && <p className="error" role="alert">{error}</p>}
      {!data && !error && <p role="status">Loading transcript…</p>}
      {data && !matches.length && <p>{search ? 'No matching transcript lines.' : 'The saved transcript is empty.'}</p>}
      {matches.length > 0 && <>
        <p>{matches.length} {search ? 'matching lines' : 'transcript lines'}</p>
        <ol start={page * pageSize + 1}>{matches.slice(page * pageSize, (page + 1) * pageSize).map((segment, index) => (
          <li key={page * pageSize + index}>
            {typeof segment.start === 'number' && <button type="button" className="timestamp"
              onClick={() => onSeek(segment.start)} aria-label={`Jump to ${segment.start.toFixed(2)} seconds`}>
              {segment.start.toFixed(2)} s
            </button>}
            {' '}{segment.text}
          </li>
        ))}</ol>
        {pages > 1 && <div className="library-controls">
          <button className="button secondary" disabled={page === 0} onClick={() => setPage(page - 1)}>Previous</button>
          <span>Page {page + 1} of {pages}</span>
          <button className="button secondary" disabled={page + 1 === pages} onClick={() => setPage(page + 1)}>Next</button>
        </div>}
      </>}
    </div>
  )
}

function SampledFramesInspector({ endpoint, onSeek }) {
  const [page, setPage] = useState(1)
  const { data, error } = useJobData(`${endpoint}/sampled-frames?page=${page}`)
  const pages = data ? Math.ceil(data.total / data.page_size) : 0
  return (
    <div>
      {error && <p className="error" role="alert">{error}</p>}
      {!data && !error && <p role="status">Loading sampled frames…</p>}
      {data?.total === 0 && <p>No frames were sampled for this lecture.</p>}
      {data?.total > 0 && <>
        <p>{data.total} sampled frames</p>
        <div className="sampled-frames">
          {data.frames.map((frame) => (
            <button key={frame.filename} type="button" className="screenshot-jump" onClick={() => onSeek(frame.timestamp)}>
              <img loading="lazy" src={`${endpoint}/inspection-images/sampled/${encodeURIComponent(frame.filename)}`}
                alt={`Sampled frame at ${frame.timestamp.toFixed(2)} seconds`} />
              <span>{frame.timestamp.toFixed(2)} s</span>
            </button>
          ))}
        </div>
      </>}
      {(page > 1 || pages > 1) && <div className="library-controls">
        <button className="button secondary" disabled={page === 1} onClick={() => setPage(page - 1)}>Previous</button>
        <span>Page {page}{pages > 0 && ` of ${pages}`}</span>
        <button className="button secondary" disabled={!data || page >= pages} onClick={() => setPage(page + 1)}>Next</button>
      </div>}
    </div>
  )
}

function CropEvidence({ endpoint, frame }) {
  const byCrop = new Map()
  for (const prediction of frame.ocr_predictions) {
    if (!byCrop.has(prediction.image)) byCrop.set(prediction.image, [])
    byCrop.get(prediction.image).push(prediction)
  }
  const filenames = [...new Set([...frame.crops, ...byCrop.keys()])]
  if (!filenames.length) return <p>No equation crops or predictions were saved for this frame.</p>
  return (
    <div className="crop-evidence">
      {filenames.map((filename, index) => (
        <details key={filename}>
          <summary>Equation region {index + 1}</summary>
          {frame.crops.includes(filename) && <img loading="lazy"
            src={`${endpoint}/inspection-images/crop/${encodeURIComponent(filename)}`}
            alt={`Equation crop ${index + 1}`} />}
          {byCrop.has(filename) ? (
            <ul>{byCrop.get(filename).map((prediction, predictionIndex) => (
              <li key={predictionIndex}><span>{prediction.variant}</span> <code>{prediction.latex}</code></li>
            ))}</ul>
          ) : <p>No OCR prediction was saved for this crop.</p>}
        </details>
      ))}
    </div>
  )
}

function KeyframeInspector({ endpoint }) {
  const { data: frames, error } = useJobData(`${endpoint}/evidence`)
  const [selected, setSelected] = useState(0)
  const frame = frames?.[selected]
  return (
    <div>
      {error && <p className="error" role="alert">{error}</p>}
      {!error && !frames && <p>Loading keyframe evidence…</p>}
      {frames?.length === 0 && <p>No keyframes were selected for this lecture.</p>}
      {frame && (
        <>
          <label>
            Lecture keyframe
            <select value={selected} onChange={(event) => setSelected(Number(event.target.value))}>
              {frames.map((item, index) => (
                <option key={item.filename} value={index}>
                  {index + 1}. {item.timestamp.toFixed(2)} s
                </option>
              ))}
            </select>
          </label>
          <img src={`${endpoint}/frames/${encodeURIComponent(frame.filename)}`}
            alt={`Lecture screenshot at ${frame.timestamp.toFixed(2)} seconds`} />
          <h3>Nearby transcript</h3>
          {frame.transcript.length ? (
            <ul>{frame.transcript.map((segment, index) => (
              <li key={index}><strong>{segment.start.toFixed(2)} s</strong> {segment.text}</li>
            ))}</ul>
          ) : <p>No speech was matched to this frame.</p>}
          <h3>Equation crops and OCR predictions</h3>
          <CropEvidence endpoint={endpoint} frame={frame} />
        </>
      )}
    </div>
  )
}

function ProcessingTimeline({ timeline = [] }) {
  if (!timeline.length) return <p>No stage timeline was recorded for this run.</p>
  const labels = { running: 'Running', complete: 'Completed', failed: 'Failed', interrupted: 'Interrupted' }
  return (
    <ol className="processing-timeline">
      {timeline.map((event, index) => (
        <li key={index}>
          <strong>{event.stage}</strong>
          <div>
            {event.status === 'complete' && event.warnings?.length ? 'Completed with a warning' : labels[event.status]}
            {typeof event.duration_seconds === 'number' && ` · ${event.duration_seconds.toFixed(2)} s`}
          </div>
          {event.warnings?.map((message) => <p key={message}>{message}</p>)}
        </li>
      ))}
    </ol>
  )
}

function ProcessingInspector({ endpoint, onSeek, timeline }) {
  const [view, setView] = useState('keyframes')
  return (
    <section className="panel inspector" aria-label="Processing inspector">
      <h2>Processing inspector</h2>
      <div className="library-controls">
        <button className="button secondary" aria-pressed={view === 'keyframes'}
          onClick={() => setView('keyframes')}>Keyframe evidence</button>
        <button className="button secondary" aria-pressed={view === 'transcript'}
          onClick={() => setView('transcript')}>Full transcript</button>
        <button className="button secondary" aria-pressed={view === 'sampled'}
          onClick={() => setView('sampled')}>Sampled frames</button>
        <button className="button secondary" aria-pressed={view === 'timeline'}
          onClick={() => setView('timeline')}>Processing timeline</button>
      </div>
      {view === 'transcript' && <TranscriptInspector endpoint={endpoint} onSeek={onSeek} />}
      {view === 'sampled' && <SampledFramesInspector endpoint={endpoint} onSeek={onSeek} />}
      {view === 'keyframes' && <KeyframeInspector endpoint={endpoint} />}
      {view === 'timeline' && <ProcessingTimeline timeline={timeline} />}
    </section>
  )
}

export default function App() {
  const player = useRef(null)
  const params = new URLSearchParams(location.search)
  const page = params.get('workspace') || (params.has('revision') ? 'revision' : 'home')
  const [preferences, setPreferences] = useState(workspacePreferences)
  const { data: subjects, error: subjectError } = useJobData('/api/subjects')
  const [addedSubjects, setAddedSubjects] = useState([])
  const [selectedSubject, setSelectedSubject] = useState('')
  const [folderStatus, setFolderStatus] = useState('')
  const [moving, setMoving] = useState(false)
  const folders = [...(subjects ?? []), ...addedSubjects]
  const [file, setFile] = useState(null)
  const [uploading, setUploading] = useState(false)
  const [source, setSource] = useState(() => params.has('url') ? 'youtube' : preferences.source ?? 'youtube')
  const [sourceUrl, setSourceUrl] = useState(() => params.get('url') ?? '')
  const [step, setStep] = useState(1)
  const [jobId, setJobId] = useState(() => new URLSearchParams(location.search).get('lecture'))
  const [job, setJob] = useState(null)
  const [markdown, setMarkdown] = useState(null)
  const [editing, setEditing] = useState(false)
  const [error, setError] = useState('')
  const [showInspector, setShowInspector] = useState(() => params.get('view') === 'inspector')
  const [showFlashcards, setShowFlashcards] = useState(() =>
    new URLSearchParams(location.search).get('view') === 'flashcards')
  const [showQuiz, setShowQuiz] = useState(() => new URLSearchParams(location.search).get('view') === 'quiz')
  const [showAudio, setShowAudio] = useState(() => new URLSearchParams(location.search).get('view') === 'audio')
  const endpoint = jobId ? `/api/jobs/${encodeURIComponent(jobId)}` : null

  useEffect(() => {
    if (!endpoint) return
    const controller = new AbortController()
    const options = { signal: controller.signal }
    let timer
    let failures = 0

    async function poll() {
      try {
        const status = await (await request(endpoint, options)).json()
        if (controller.signal.aborted) return
        setJob(status)
        if (status.status === 'complete') {
          const notes = await (await request(`${endpoint}/notes`, options)).text()
          if (controller.signal.aborted) return
          setMarkdown(notes)
        } else if (status.status !== 'failed') {
          timer = setTimeout(poll, 1500)
        }
        failures = 0
        setError('')
      } catch (failure) {
        if (controller.signal.aborted) return
        failures += 1
        if ((failure instanceof TypeError || failure.status >= 500) && failures <= 5) {
          setError('Connection interrupted. Retrying…')
          timer = setTimeout(poll, 2000)
        } else {
          setError(failure.message)
        }
      }
    }

    poll()
    return () => {
      controller.abort()
      clearTimeout(timer)
    }
  }, [endpoint])

  function openRun(created) {
    history.replaceState(null, '', `?lecture=${created.id}`)
    setJob(created)
    setJobId(created.id)
  }

  async function retry() {
    setUploading(true)
    setError('')
    try {
      const response = await request(`${endpoint}/retry`, { method: 'POST' })
      openRun(await response.json())
    } catch (failure) {
      setError(failure.message)
    } finally {
      setUploading(false)
    }
  }

  async function updateSubject(value, move = false) {
    setMoving(true)
    setFolderStatus('')
    try {
      let id = Number(value) || null
      if (value === 'new') {
        const name = window.prompt('New subject name')?.trim()
        if (!name) return
        const response = await request('/api/subjects', {
          method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ name }),
        })
        const created = await response.json()
        setAddedSubjects((items) => [...items, created])
        id = created.id
      }
      if (move) {
        await request(endpoint + '/subject', {
          method: 'PATCH', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ subject_id: id }),
        })
        setJob((current) => ({ ...current, subject_id: id }))
        setFolderStatus('Subject folder updated.')
      } else {
        setSelectedSubject(id ?? '')
      }
    } catch (failure) {
      setFolderStatus(failure.message)
    } finally {
      setMoving(false)
    }
  }

  async function upload(event) {
    event.preventDefault()
    if (page === 'new' && step < 3) {
      const fields = event.currentTarget.querySelectorAll(`[data-step="${step}"] input, [data-step="${step}"] textarea`)
      if (Array.from(fields).every((field) => field.reportValidity())) setStep(step + 1)
      return
    }
    if ((source === 'upload' && !file) || uploading) return
    const fields = new FormData(event.currentTarget)
    const subjectId = Number(fields.get('subject')) || null
    setUploading(true)
    setError('')
    try {
      const response = source === 'upload' ? await request(`/api/jobs?filename=${encodeURIComponent(file.name)}${subjectId ? `&subject_id=${subjectId}` : ''}`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/octet-stream' },
        body: file,
      }) : await request('/api/jobs/youtube', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          url: fields.get('url'),
          authorized: fields.has('authorized'),
          subject_id: subjectId,
          transcript: source === 'transcript' ? fields.get('transcript') : null,
        }),
      })
      openRun(await response.json())
    } catch (failure) {
      setError(failure.message)
    } finally {
      setUploading(false)
    }
  }

  const title = endpoint ? markdown ? 'Notes viewer' : 'Processing lecture' : ({
    new: 'New Notes', notes: 'My Notes', study: 'Study tools', chat: 'Study Chat', revision: 'Revision plan', evaluation: 'Evaluation', settings: 'Settings',
  })[page] || 'Home'
  const specialized = !endpoint && ['notes', 'study', 'chat', 'revision', 'evaluation', 'settings'].includes(page)
  const home = !endpoint && !specialized && page !== 'new'
  const firstName = preferences.name?.trim().split(/\s+/)[0]

  return (
    <WorkspaceShell page={endpoint ? 'notes' : page} title={title} preferences={preferences}>
      <main className={markdown ? 'layout reading' : 'layout workspace-main'}>
        {markdown ? (
          <>
            <div className="toolbar">
              <span className="filename">{job.filename}</span>
              {!editing && <button className="button secondary" onClick={() => setEditing(true)}>Edit notes</button>}
              <button className="button secondary" aria-expanded={showAudio}
                onClick={() => setShowAudio(!showAudio)}>
                {showAudio ? 'Hide audio lesson' : 'Audio lesson'}
              </button>
              <button className="button secondary" aria-expanded={showQuiz}
                onClick={() => setShowQuiz(!showQuiz)}>
                {showQuiz ? 'Hide quiz' : 'Practice quiz'}
              </button>
              <button className="button secondary" aria-expanded={showFlashcards}
                onClick={() => setShowFlashcards(!showFlashcards)}>
                {showFlashcards ? 'Hide flashcards' : 'Review flashcards'}
              </button>
              <button className="button secondary" aria-expanded={showInspector}
                onClick={() => setShowInspector(!showInspector)}>
                {showInspector ? 'Hide processing inspector' : 'Processing inspector'}
              </button>
              <a className="button secondary" href={`${endpoint}/notes?download=true`}>Download Markdown</a>
              <a className="button secondary" href={`${endpoint}/notes-bundle`}>Download ZIP</a>
              <button className="button secondary" type="button" onClick={printNotes}>Print / Save PDF</button>
            </div>
            <div className="library-controls">
              <label>Move to subject <select value={job.subject_id ?? ''} disabled={moving || !subjects}
                onChange={(event) => updateSubject(event.target.value, true)}>
                <option value="">Unfiled</option>
                {folders.map((item) => <option value={item.id} key={item.id}>{item.name}</option>)}
                <option value="new">Create new subject</option>
              </select></label>
              {(folderStatus || subjectError) && <span role="status">{folderStatus || subjectError}</span>}
            </div>
            {showInspector && <ProcessingInspector endpoint={endpoint}
              timeline={job.timeline} onSeek={(seconds) => seekLecture(player, job.source_url, seconds, true)} />}
            {showFlashcards && <Flashcards endpoint={endpoint} />}
            {showQuiz && <Quiz endpoint={endpoint} request={request} />}
            {showAudio && <AudioLesson endpoint={endpoint} request={request} />}
            {editing && <NoteEditor endpoint={endpoint} request={request}
              onClose={() => setEditing(false)} onSave={(saved) => {
                setMarkdown(saved)
                setEditing(false)
                setShowFlashcards(false)
                setShowQuiz(false)
              }} />}
            {job.source_mode && <p>{job.source_mode === 'youtube_transcript'
              ? 'YouTube · Transcript only' : 'YouTube · Video and audio'}</p>}
            <Notes endpoint={endpoint} markdown={markdown} sourceUrl={job.source_url} player={player} />
          </>
        ) : specialized ? (
          <>
            {page === 'notes' && <LectureLibrary request={request} />}
            {page === 'study' && <StudyTools request={request} />}
            {page === 'chat' && <StudyChat request={request} />}
            {page === 'revision' && <Revision request={request} />}
            {page === 'evaluation' && <WorkspaceEvaluation request={request} />}
            {page === 'settings' && <WorkspaceSettings preferences={preferences} onSave={setPreferences} request={request} />}
          </>
        ) : (
          <div className={home ? 'workspace-home' : 'intro workspace-narrow'}>
            {home && <div className="workspace-heading">
              <div><h2>{firstName ? `Welcome back, ${firstName}` : 'Welcome to NoteSense'}</h2>
                <p>Ready to turn another lecture into something you’ll remember?</p></div>
              <a className="button secondary" href="/?workspace=notes">View library <Library size={16} /></a>
            </div>}
            {endpoint && <div className="workspace-heading">
              <div><h2>{job?.status === 'failed' ? 'Lecture processing stopped' : 'Preparing your notes'}</h2>
                <p>{job?.filename}</p></div>
            </div>}
            {endpoint ? (
              <section className="panel progress" aria-label="Lecture processing">
                <span className={job?.status === 'failed' || error ? 'step-dot stopped' : 'step-dot'} />
                <div aria-live="polite">
                  <h2>{job?.stage ?? 'Checking processing status'}</h2>
                  {job?.status === 'running' && <>
                    <progress aria-label="Lecture processing progress" max={100} value={job.progress?.percent} />
                    {job.progress?.percent !== undefined && <p>{job.progress.percent}% of pipeline stages</p>}
                    {job.progress?.frames && <p>{job.progress.frames.label} · {job.progress.frames.completed} of {job.progress.frames.total}</p>}
                    <p>{job.progress?.eta_seconds
                      ? 'About ' + Math.max(1, Math.ceil(job.progress.eta_seconds / 60)) + ' min remaining'
                      : 'Estimating remaining time from completed lectures…'}</p>
                  </>}
                  <p>{job?.message ?? (error ? 'Open this lecture again to refresh its status.' : 'You can keep this page open while your lecture processes.')}</p>
                </div>
              </section>
            ) : <>
              {!home && <ol className="workspace-steps" aria-label="Create notes progress">
                {['Choose source', 'Options', 'Review'].map((label, index) => (
                  <li key={label} aria-current={index + 1 === step ? 'step' : undefined}
                    className={index + 1 <= step ? 'reached' : ''}>
                    <span>{index + 1}</span>{label}
                  </li>
                ))}
              </ol>}
              <form className={`panel upload ${home ? 'workspace-create-hero' : 'workspace-create-form'}`} onSubmit={upload}>
                <div className="workspace-create-heading">
                  {home && <span className="workspace-session"><Sparkles size={14} /> New study session</span>}
                  {!home && <span className="workspace-step-label">Step {step} of 3</span>}
                  <h2>{home ? 'Create new notes' : ['Choose your lecture source', 'Choose processing options', 'Review your lecture'][step - 1]}</h2>
                  <p>{home || step === 1 ? 'Upload a lecture or paste a YouTube link to create notes.'
                    : step === 2 ? 'Review how NoteSense will process your lecture.' : 'Confirm the source and start generating notes.'}</p>
                </div>
                <label className="workspace-source" data-step="2" hidden={!home && step !== 2}>Subject folder
                  <select name="subject" value={selectedSubject} disabled={uploading || moving || !subjects}
                    onChange={(event) => updateSubject(event.target.value)}>
                    <option value="">Unfiled</option>
                    {folders.map((item) => <option value={item.id} key={item.id}>{item.name}</option>)}
                    <option value="new">Create new subject</option>
                  </select>
                  {(folderStatus || subjectError) && <span role="status">{folderStatus || subjectError}</span>}
                </label>
                <label className="workspace-source" data-step="1" hidden={!home && step !== 1}>Lecture source <select disabled={uploading} value={source}
                  onChange={(event) => setSource(event.target.value)}>
                  <option value="upload">Upload video</option>
                  <option value="youtube">YouTube video URL</option>
                  <option value="transcript">YouTube URL with transcript</option>
                </select></label>
                {source === 'upload' ? <label className="picker" data-step="1" hidden={!home && step !== 1}>
                  <span className="upload-icon" aria-hidden="true">↑</span>
                  <strong>{file ? file.name : 'Choose a lecture video'}</strong>
                  <span className="formats">MP4, MKV, AVI, or MOV · Up to 1 GB</span>
                  <input type="file" accept={inputFormats} aria-label="Choose a lecture video"
                    required={!file} disabled={uploading} onChange={(event) => setFile(event.target.files[0] ?? null)} />
                </label> : <>
                  <label className="workspace-url" data-step="1" hidden={!home && step !== 1}>YouTube URL <input name="url" type="url" required maxLength={2048}
                    value={sourceUrl} onChange={(event) => setSourceUrl(event.target.value)} placeholder="Paste a YouTube link…" /></label>
                  {source === 'transcript' && <label data-step="2" hidden={!home && step !== 2}>Lecture transcript
                    <textarea name="transcript" rows={8} maxLength={150000} required />
                  </label>}
                  <label data-step="2" hidden={!home && step !== 2}><input type="checkbox" name="authorized" required /> I have permission to process this source.</label>
                </>}
                {!home && step === 2 && source === 'upload' && <p>NoteSense will process both the audio and video from your upload.</p>}
                {!home && step === 3 && <dl className="workspace-review">
                  <dt>Source</dt><dd>{source === 'upload' ? file?.name : sourceUrl}</dd>
                  <dt>Processing</dt><dd>{source === 'transcript' ? 'Transcript only' : 'Video and audio'}</dd>
                </dl>}
                <div className="workspace-create-actions">
                  {!home && step > 1 && <button type="button" className="button secondary" disabled={uploading}
                    onClick={() => setStep(step - 1)}>Back</button>}
                  <button className="button" disabled={(source === 'upload' && !file) || uploading}
                    formNoValidate={!home && step < 3}>
                    {uploading ? 'Submitting lecture…' : <>{home || step === 3 ? 'Generate notes' : 'Continue'} <ArrowRight size={16} /></>}
                  </button>
                </div>
              </form>
            </>}
            {error && <p className="error" role="alert">{error}</p>}
            {job?.status === 'failed' && job.can_retry && (
              <button className="button secondary" type="button" disabled={uploading} onClick={retry}>
                {uploading ? 'Starting retry…' : 'Retry processing'}
              </button>
            )}
            {endpoint && job?.timeline?.length > 0 && <details className="panel processing-details">
              <summary>Processing timeline</summary>
              <ProcessingTimeline timeline={job.timeline} />
            </details>}
            {endpoint && <a className="back" href="/?workspace=new">← Upload another lecture</a>}
            {home && <><Dashboard request={request} compact /><RecentNotes request={request} /></>}
          </div>
        )}
      </main>
    </WorkspaceShell>
  )
}
