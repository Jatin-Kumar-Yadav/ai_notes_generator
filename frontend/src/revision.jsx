import { useEffect, useState } from 'react'
import Markdown from 'react-markdown'
import remarkMath from 'remark-math'
import rehypeKatex from 'rehype-katex'

export default function Revision({ request }) {
  const [jobs, setJobs] = useState([])
  const [plans, setPlans] = useState([])
  const [selected, setSelected] = useState([])
  const [planId, setPlanId] = useState('')
  const [busy, setBusy] = useState(false)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const plan = plans.find((item) => item.id === planId)

  useEffect(() => {
    const controller = new AbortController()
    Promise.all(['/api/library/search', '/api/revision-plans'].map((url) =>
      request(url, { signal: controller.signal }).then((response) => response.json())
    )).then(([notes, saved]) => {
      if (controller.signal.aborted) return
      setJobs(notes.filter((note) => note.status === 'complete'))
      setPlans(saved)
      setPlanId(saved[0]?.id ?? '')
    }).catch((failure) => {
      if (!controller.signal.aborted) setError(failure.message)
    }).finally(() => {
      if (!controller.signal.aborted) setLoading(false)
    })
    return () => controller.abort()
  }, [request])

  async function save(url, method, payload) {
    setBusy(true)
    setError('')
    try {
      const response = await request(url, {
        method, headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(payload),
      })
      const updated = await response.json()
      setPlans((current) => method === 'POST' ? [updated, ...current]
        : current.map((item) => item.id === updated.id ? updated : item))
      setPlanId(updated.id)
    } catch (failure) {
      setError(failure.message)
    } finally {
      setBusy(false)
    }
  }

  return <section className="panel inspector" id="revision-planner">
    <h2>Revision plan</h2>
    <p>Choose the notes you want to revise and build a checklist from them.</p>
    {loading && <p role="status">Loading notes and revision plans…</p>}
    {error && <p className="error" role="alert">{error}</p>}
    {!loading && jobs.length === 0 && <p>Generate lecture notes to start a revision plan.</p>}
    {jobs.length > 0 && <form onSubmit={(event) => {
      event.preventDefault()
      save('/api/revision-plans', 'POST', { job_ids: selected })
    }}>
      <details open={!plan}>
        <summary>Choose notes ({selected.length} selected)</summary>
        {jobs.map((job) => <label key={job.id} className="quiz-choice">
          <input type="checkbox" checked={selected.includes(job.id)}
            onChange={(event) => setSelected(event.target.checked
              ? [...selected, job.id] : selected.filter((id) => id !== job.id))} />
          {job.title ?? job.filename}
        </label>)}
        <button className="button" disabled={busy || selected.length === 0}>Create revision plan</button>
      </details>
    </form>}
    {plans.length > 0 && <label>Saved plans <select value={planId} disabled={busy}
      onChange={(event) => setPlanId(event.target.value)}>
      {plans.map((item) => <option value={item.id} key={item.id}>
        {new Date(item.created_at).toLocaleString()} · {item.job_ids.length} notes
      </option>)}
    </select></label>}
    {plan && <>
      <p role="status">{plan.topics.filter((topic) => topic.complete).length} of {plan.topics.length} topics reviewed</p>
      <ol>{plan.topics.map((topic) => <li key={topic.id}>
        <label className="quiz-choice">
          <input type="checkbox" checked={topic.complete} disabled={busy}
            onChange={(event) => save('/api/revision-plans/' + plan.id + '/topics/' + topic.id,
              'PATCH', { complete: event.target.checked })} />
          {topic.title}
        </label>
        <details>
          <summary>What to review and source notes</summary>
          {topic.review && <Markdown remarkPlugins={[remarkMath]} rehypePlugins={[rehypeKatex]} skipHtml
            components={{ img: () => null }}>{topic.review}</Markdown>}
          <ul>{topic.sources.map((source) => <li key={source.job_id + source.heading}>
            <a href={'?lecture=' + source.job_id}>{source.title}</a> · {source.heading}
          </li>)}</ul>
        </details>
      </li>)}</ol>
    </>}
  </section>
}
