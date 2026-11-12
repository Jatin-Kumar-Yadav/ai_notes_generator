import { useEffect, useRef, useState } from 'react'
import Markdown from 'react-markdown'
import remarkMath from 'remark-math'
import rehypeKatex from 'rehype-katex'

export default function StudyChat({ request }) {
  const [turns, setTurns] = useState([])
  const [threads, setThreads] = useState([])
  const [threadId, setThreadId] = useState('')
  const picker = useRef(null)
  const [subjects, setSubjects] = useState([])
  const [jobs, setJobs] = useState([])
  const [attached, setAttached] = useState([])
  const [prompt, setPrompt] = useState('')
  const [search, setSearch] = useState('')
  const [busy, setBusy] = useState(false)
  const [loadingHistory, setLoadingHistory] = useState(true)
  const [error, setError] = useState('')
  const thread = threads.find((item) => String(item.id) === threadId)

  useEffect(() => {
    const controller = new AbortController()
    Promise.all(['/api/subjects', '/api/library/search'].map((url) =>
      request(url, { signal: controller.signal }).then((response) => response.json())
    )).then(([folders, notes]) => {
      setSubjects(folders)
      setJobs(notes.filter((note) => note.status === 'complete'))
    }).catch((failure) => { if (!controller.signal.aborted) setError(failure.message) })
    request('/api/study-conversations', { signal: controller.signal })
      .then((response) => response.json())
      .then(setThreads)
      .catch((failure) => {
        if (!controller.signal.aborted) setError(failure.message)
      })
    return () => controller.abort()
  }, [request])

  useEffect(() => {
    const controller = new AbortController()
    setLoadingHistory(true)
    setTurns([])
    setAttached([])
    const url = threadId ? `/api/study-chat?conversation_id=${threadId}` : '/api/study-chat'
    request(url, { signal: controller.signal })
      .then((response) => response.json())
      .then((history) => {
        if (!controller.signal.aborted) {
          setTurns(history)
          setAttached(history[0]?.job_ids ?? [])
        }
      })
      .catch((failure) => {
        if (!controller.signal.aborted) setError(failure.message)
      })
      .finally(() => {
        if (!controller.signal.aborted) setLoadingHistory(false)
      })
    return () => controller.abort()
  }, [request, threadId])

  async function changeThread(method) {
    const title = method === 'DELETE' ? '' : window.prompt(
      method === 'POST' ? 'Conversation name' : 'Rename conversation', thread?.title ?? '',
    )?.trim()
    if (method === 'DELETE' ? !window.confirm('Delete this conversation and its messages?') : !title) return
    setBusy(true)
    setError('')
    try {
      const route = method === 'POST' ? '/api/study-conversations' : `/api/study-conversations/${threadId}`
      const response = await request(route, {
        method,
        headers: { 'Content-Type': 'application/json' },
        body: method === 'DELETE' ? undefined : JSON.stringify({ title }),
      })
      if (method === 'POST') {
        const created = await response.json()
        setThreads((previous) => [created, ...previous])
        setThreadId(String(created.id))
      } else if (method === 'PATCH') {
        setThreads((previous) => previous.map((item) => item.id === thread.id ? { ...item, title } : item))
      } else {
        setThreads((previous) => previous.filter((item) => item.id !== thread.id))
        setThreadId('')
      }
    } catch (failure) {
      setError(failure.message)
    } finally {
      setBusy(false)
    }
  }

  async function ask(event) {
    event.preventDefault()
    const fields = new FormData(event.currentTarget)
    const summary = event.nativeEvent.submitter?.value === 'summary'
    const question = fields.get('question').trim() || (summary ? 'Summarize the selected lectures.' : '')
    if (!question || busy || loadingHistory) return
    setBusy(true)
    setError('')
    try {
      const response = await request('/api/study-chat', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          question, summary,
          job_ids: attached,
          conversation_id: Number(threadId) || null,
          from_date: fields.get('from') || null,
          to_date: fields.get('to') || null,
        }),
      })
      const result = await response.json()
      setTurns((previous) => [{ ...result, question }, ...previous])
      setPrompt('')
    } catch (failure) {
      setError(failure.message)
    } finally {
      setBusy(false)
    }
  }

  return (
    <section className="panel study-chat">
      <h2>Study chat</h2>
      <div className="library-controls">
        <input aria-label="Search conversation names" placeholder="Search conversations" value={search}
          onChange={(event) => setSearch(event.target.value)} />
        <select aria-label="Conversation" disabled={busy} value={threadId}
          onChange={(event) => setThreadId(event.target.value)}>
          <option value="">General history</option>
          {threads.filter((item) => item === thread || item.title.toLowerCase().includes(search.trim().toLowerCase()))
            .map((item) => <option key={item.id} value={item.id}>{item.title}</option>)}
        </select>
        <button className="button secondary" disabled={busy} onClick={() => changeThread('POST')}>New conversation</button>
        {thread && <>
          <button className="button secondary" disabled={busy} onClick={() => changeThread('PATCH')}>Rename</button>
          <button className="button secondary" disabled={busy} onClick={() => changeThread('DELETE')}>Delete</button>
        </>}
      </div>
      <dialog ref={picker} className="panel study-note-picker" aria-label="Attach saved notes">
        <h3>Attach saved notes</h3>
        {!jobs.length && <p>Generate notes to attach them here.</p>}
        {[...subjects, { id: null, name: 'Unfiled' }].map((folder) => {
          const notes = jobs.filter((job) => (job.subject_id ?? null) === folder.id)
          return <fieldset key={folder.id ?? 'unfiled'}>
            <legend>{folder.name}</legend>
            {notes.length === 0 && <p>No saved notes</p>}
            {notes.length > 0 && <button type="button" className="button secondary"
              onClick={() => setAttached((current) => [...new Set([...current, ...notes.map((note) => note.id)])])}>
              Select folder
            </button>}
            {notes.map((job) => <label key={job.id} className="quiz-choice">
              <input type="checkbox" checked={attached.includes(job.id)}
                onChange={(event) => setAttached(event.target.checked
                  ? [...attached, job.id] : attached.filter((id) => id !== job.id))} />
              {job.title ?? job.filename}
            </label>)}
          </fieldset>
        })}
        <form method="dialog"><button className="button">Done</button></form>
      </dialog>
      {busy && <p role="status">Reading matching notes…</p>}
      {error && <p className="error" role="alert">{error}</p>}
      {[...turns].reverse().map((turn, index) => (
        <article key={index}>
          <h3>{turn.question}</h3>
          <Markdown remarkPlugins={[remarkMath]} rehypePlugins={[rehypeKatex]} skipHtml
            components={{ img: () => null, a: ({ children }) => <>{children}</> }}>
            {turn.answer}
          </Markdown>
          {turn.quiz_id && <a className="button secondary" href={`?workspace=study&quiz=${turn.quiz_id}`}>
            Take practice quiz
          </a>}
          {turn.sources.length > 0 && <details>
            <summary>Lecture excerpts used</summary>
            <ol>{turn.sources.map((source) => (
              <li key={source.id}>
                <a href={`?lecture=${source.job_id}`}>{source.title}</a>
                <div>{source.heading}</div>
                {(source.subject || source.lecture_date) && <small>
                  {[source.subject, source.lecture_date].filter(Boolean).join(' · ')}
                </small>}
              </li>
            ))}</ol>
          </details>}
        </article>
      ))}
      <form className="study-composer" key={threadId} onSubmit={ask}>
        <div className="library-controls">
          <button className="button secondary" type="button" aria-label="Attach saved notes"
            onClick={() => picker.current.showModal()} disabled={busy}>+</button>
          <span>{attached.length ? `${attached.length} notes attached` : 'All saved notes'}</span>
          {attached.length > 0 && <button type="button" onClick={() => setAttached([])}>Clear attachments</button>}
        </div>
        <details>
          <summary>Filter by lecture date</summary>
          <label>Lecture date from <input type="date" name="from" /></label>
          <label>Through <input type="date" name="to" /></label>
        </details>
        <label>Question <textarea name="question" rows={3} maxLength={2000}
          value={prompt} onChange={(event) => setPrompt(event.target.value)}
          placeholder="How do I choose the right piece of a function?" /></label>
        <div className="library-controls">
          <button className="button" disabled={busy || loadingHistory} value="ask">Ask saved notes</button>
          <button className="button secondary" disabled={busy || loadingHistory} value="summary">Summarize selected lectures</button>
        </div>
      </form>
    </section>
  )
}
