import { useEffect, useState } from 'react'
import Dashboard from './dashboard.jsx'
import Quiz from './quiz.jsx'
import { ArrowRight, FileText, Folder, Plus } from 'lucide-react'

function NoteCard({ job, subjects = [], children }) {
  const subject = subjects.find((item) => item.id === job.subject_id)
  const date = new Date(job.created_at)
  return (
    <li className="workspace-note-card" draggable={job.status === 'complete'}
      onDragStart={(event) => {
        if (job.status !== 'complete') return
        event.dataTransfer.setData('application/x-notesense-note', job.id)
        event.dataTransfer.effectAllowed = 'move'
      }}>
      <a className="workspace-note-preview" href={`?lecture=${job.id}`} aria-label={`Open ${job.title}`}>
        {job.preview_frame ? <img loading="lazy" alt="" src={`/api/jobs/${job.id}/frames/${job.preview_frame}`} />
          : <FileText size={30} aria-hidden="true" />}
      </a>
      <div className="workspace-note-details">
        <span className="workspace-chip">{subject?.name ?? (job.status === 'complete' ? 'Lecture notes' : job.stage)}</span>
        <h3><a href={`?lecture=${job.id}`}>{job.title}</a></h3>
        {job.excerpt && <p className="search-excerpt">{job.excerpt}</p>}
        <time dateTime={job.created_at}>{date.toLocaleDateString()}</time>
        {children}
      </div>
    </li>
  )
}

export function RecentNotes({ request }) {
  const [jobs, setJobs] = useState(null)
  const [error, setError] = useState('')
  useEffect(() => {
    const controller = new AbortController()
    request('/api/library/search?sort=newest', { signal: controller.signal })
      .then((response) => response.json()).then((results) => {
        if (!controller.signal.aborted) setJobs(results.filter((job) => job.status === 'complete').slice(0, 3))
      })
      .catch((failure) => { if (!controller.signal.aborted) setError(failure.message) })
    return () => controller.abort()
  }, [request])
  return (
    <section className="library workspace-recent">
      <div className="workspace-heading"><div><h2>Recent notes</h2><p>Pick up where you left off.</p></div>
        <a href="/?workspace=notes">View all <ArrowRight size={15} /></a>
      </div>
      {error && <p className="error" role="alert">{error}</p>}
      {!jobs && !error && <p>Loading notes…</p>}
      {jobs?.length === 0 && <p>Completed lectures will appear here.</p>}
      <ul className="workspace-note-grid">{jobs?.map((job) => <NoteCard key={job.id} job={job} />)}</ul>
    </section>
  )
}

export function StudyTools({ request }) {
  const [subjects, setSubjects] = useState(null)
  const [error, setError] = useState('')
  useEffect(() => {
    const controller = new AbortController()
    request('/api/subjects', { signal: controller.signal }).then((response) => response.json()).then(setSubjects)
      .catch((failure) => { if (!controller.signal.aborted) setError(failure.message) })
    return () => controller.abort()
  }, [request])
  return (
    <div className="library study-tools">
      <div className="workspace-heading"><div><h2>Study tools</h2><p>Practice with quizzes from your lectures.</p></div></div>
      {error && <p className="error" role="alert">{error}</p>}
      {!subjects && !error && <p>Loading study tools…</p>}
      {subjects && <>
        <Dashboard request={request} />
        <Quiz request={request} endpoint="/api/library" subjects={subjects} />
      </>}
    </div>
  )
}

export default function LectureLibrary({ request }) {
  const [subjects, setSubjects] = useState(null)
  const [jobs, setJobs] = useState(null)
  const [subject, setSubject] = useState('')
  const [query, setQuery] = useState('')
  const [sort, setSort] = useState('relevance')
  const [refresh, setRefresh] = useState(0)
  const [searchError, setSearchError] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [dropTarget, setDropTarget] = useState(null)

  async function load() {
    setSubjects(await (await request('/api/subjects')).json())
  }

  useEffect(() => {
    load().catch((failure) => setError(failure.message))
  }, [])

  useEffect(() => {
    if (subjects && location.hash === '#library-search') {
      document.querySelector('#library-search input[type="search"]')?.focus()
    }
  }, [subjects])

  useEffect(() => {
    const controller = new AbortController()
    setSearchError('')
    const timer = setTimeout(async () => {
      const params = new URLSearchParams({ q: query.trim(), sort })
      if (subject && subject !== 'unfiled') params.set('subject_id', subject)
      try {
        const response = await request(`/api/library/search?${params}`, { signal: controller.signal })
        const results = await response.json()
        if (!controller.signal.aborted) {
          setJobs(subject === 'unfiled' ? results.filter((job) => job.subject_id == null) : results)
        }
      } catch (failure) {
        if (!controller.signal.aborted) setSearchError(failure.message)
      }
    }, 200)
    return () => {
      clearTimeout(timer)
      controller.abort()
    }
  }, [query, sort, subject, refresh, request])

  async function change(url, method, payload) {
    setBusy(true)
    setError('')
    try {
      await request(url, {
        method,
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      })
      if (method === 'DELETE') setSubject('')
      await load()
      setRefresh((current) => current + 1)
      return true
    } catch (failure) {
      setError(failure.message)
      return false
    } finally {
      setBusy(false)
    }
  }

  const selected = subjects?.find((item) => String(item.id) === subject)

  return (
    <section className="library">
      <div className="workspace-heading"><div><h2>My Notes</h2><p>Your lecture library, organised and ready to revisit.</p></div>
        <a href="/?workspace=new" className="button"><Plus size={16} /> New notes</a>
      </div>
      {error && <p className="error" role="alert">{error}</p>}
      {!subjects && !error && <p>Loading lecture library…</p>}
      {subjects && (
        <>
          <form className="library-controls" onSubmit={async (event) => {
            event.preventDefault()
            const form = event.currentTarget
            if (await change('/api/subjects', 'POST', { name: form.elements.name.value })) form.reset()
          }}>
            <input name="name" aria-label="New subject name" placeholder="New subject name" maxLength={80} required />
            <button className="button secondary" disabled={busy}>Create subject</button>
          </form>
          <nav className="library-controls" aria-label="Subject folders">
            {[{ id: null, name: 'Unfiled' }, ...subjects].map((folder) => (
              <button key={folder.id ?? 'unfiled'} type="button"
                className={`button secondary${dropTarget === (folder.id ?? 'unfiled') ? ' folder-drop-target' : ''}`}
                aria-pressed={subject === String(folder.id ?? 'unfiled')}
                onClick={() => setSubject(String(folder.id ?? 'unfiled'))}
                onDragOver={(event) => {
                  if (!busy && event.dataTransfer.types.includes('application/x-notesense-note')) {
                    event.preventDefault()
                    event.dataTransfer.dropEffect = 'move'
                    setDropTarget(folder.id ?? 'unfiled')
                  }
                }}
                onDragLeave={() => setDropTarget(null)}
                onDrop={(event) => {
                  event.preventDefault()
                  setDropTarget(null)
                  const id = event.dataTransfer.getData('application/x-notesense-note')
                  if (!busy && /^[a-f0-9]{32}$/.test(id)) {
                    change(`/api/jobs/${id}/subject`, 'PATCH', { subject_id: folder.id })
                  }
                }}>
                <Folder size={16} aria-hidden="true" /> {folder.name}
              </button>
            ))}
          </nav>
          <div className="library-controls workspace-filters" id="library-search">
            <select aria-label="Filter by subject" value={subject} onChange={(event) => setSubject(event.target.value)}>
              <option value="">All subjects</option>
              <option value="unfiled">Unfiled</option>
              {subjects.map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}
            </select>
            <input type="search" aria-label="Search lecture titles and notes" placeholder="Search notes" value={query} maxLength={300}
              onChange={(event) => setQuery(event.target.value)} />
            <select aria-label="Sort lectures" value={sort} onChange={(event) => setSort(event.target.value)}>
              <option value="relevance">Best match</option>
              <option value="newest">Newest upload</option>
              <option value="lecture_date">Lecture date</option>
              <option value="title">Title A–Z</option>
            </select>
            {selected && <>
              <button className="button secondary" disabled={busy} onClick={() => {
                const name = window.prompt('Rename subject', selected.name)
                if (name?.trim()) change(`/api/subjects/${selected.id}`, 'PUT', { name })
              }}>Rename</button>
              <button className="button secondary" disabled={busy} onClick={() => {
                if (window.confirm(`Delete “${selected.name}”? Its lectures will stay in the library.`)) {
                  change(`/api/subjects/${selected.id}`, 'DELETE')
                }
              }}>Delete</button>
            </>}
          </div>
          {searchError && <p className="error" role="alert">{searchError}</p>}
          {!jobs && !searchError && <p>Loading lectures…</p>}
          {jobs?.length === 0 && <p>No matching lectures.</p>}
          <ul className="workspace-note-grid">
            {jobs?.map((job) => (
              <NoteCard key={job.id} job={job} subjects={subjects}>
                <details className="workspace-card-options">
                  <summary>Lecture details</summary>
                  <p>{job.filename} · {job.status === 'failed' ? 'Failed' : job.stage}</p>
                <form className="library-controls" onSubmit={(event) => {
                  event.preventDefault()
                  const values = new FormData(event.currentTarget)
                  change(`/api/jobs/${job.id}/metadata`, 'PUT', {
                    subject_id: Number(values.get('subject')) || null,
                    lecture_date: values.get('date') || null,
                  })
                }}>
                  <select name="subject" aria-label={`Subject for ${job.filename}`}
                    defaultValue={job.subject_id ?? ''} key={job.subject_id ?? ''}>
                    <option value="">Unfiled</option>
                    {subjects.map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}
                  </select>
                  <label>Lecture date <input type="date" name="date" defaultValue={job.lecture_date ?? ''} /></label>
                  <button className="button secondary" disabled={busy}>Save</button>
                </form>
                </details>
              </NoteCard>
            ))}
          </ul>
        </>
      )}
    </section>
  )
}
