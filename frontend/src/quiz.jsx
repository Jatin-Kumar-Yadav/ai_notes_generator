import { useEffect, useRef, useState } from 'react'
import Markdown from 'react-markdown'
import remarkMath from 'remark-math'
import rehypeKatex from 'rehype-katex'

function QuizText({ children }) {
  return <Markdown remarkPlugins={[remarkMath]} rehypePlugins={[rehypeKatex]} skipHtml
    components={{ img: () => null, a: ({ children }) => <>{children}</> }}>{children}</Markdown>
}

function dateBoundary(day, nextDay = false) {
  if (!day) return null
  const boundary = new Date(`${day}T00:00:00`)
  if (nextDay) boundary.setDate(boundary.getDate() + 1)
  return boundary
}

export default function Quiz({ endpoint, request, subjects }) {
  const countDialog = useRef(null)
  const [jobs, setJobs] = useState([])
  const [subject, setSubject] = useState('')
  const [from, setFrom] = useState('')
  const [to, setTo] = useState('')
  const [selected, setSelected] = useState([])
  const lower = dateBoundary(from)
  const upper = dateBoundary(to, true)
  function eligible(job, folder = subject, start = lower, end = upper) {
    const generated = new Date(job.completed_at)
    return (!folder || String(job.subject_id) === folder) &&
      (!start || generated >= start) && (!end || generated < end)
  }
  const visible = jobs.filter((job) => eligible(job))
  const invalidRange = Boolean(from && to && from > to)

  function keepEligible(folder, start, end) {
    setSelected((ids) => ids.filter((id) => jobs.some((job) => job.id === id && eligible(job, folder, start, end))))
  }
  const isLibrary = Boolean(subjects)
  useEffect(() => {
    if (!isLibrary && !countDialog.current.open) countDialog.current.showModal()
  }, [isLibrary])
  useEffect(() => {
    if (!isLibrary) return
    const controller = new AbortController()
    request('/api/library/search', { signal: controller.signal })
      .then((response) => response.json())
      .then((items) => setJobs(items.filter((item) => item.status === 'complete')))
      .catch((failure) => { if (!controller.signal.aborted) setError(failure.message) })
    return () => controller.abort()
  }, [isLibrary, request])
  const [quiz, setQuiz] = useState(null)
  const [answers, setAnswers] = useState({})
  const [result, setResult] = useState(null)
  const [incorrectOnly, setIncorrectOnly] = useState(false)
  const [attempts, setAttempts] = useState([])
  const [started, setStarted] = useState(0)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  useEffect(() => {
    const controller = new AbortController()
    request(`${endpoint}/quiz-attempts`, { signal: controller.signal })
      .then((response) => response.json()).then(setAttempts)
      .catch((failure) => {
        if (!controller.signal.aborted) setError(failure.message)
      })
    return () => controller.abort()
  }, [endpoint, request])

  useEffect(() => {
    const id = new URLSearchParams(location.search).get('quiz')
    if (!isLibrary || !id || !/^[a-f0-9]{32}$/.test(id)) return
    const controller = new AbortController()
    request(`/api/quizzes/${id}`, { signal: controller.signal })
      .then((response) => response.json())
      .then((saved) => {
        if (!controller.signal.aborted) {
          setQuiz(saved)
          setStarted(Date.now())
        }
      })
      .catch((failure) => { if (!controller.signal.aborted) setError(failure.message) })
    return () => controller.abort()
  }, [isLibrary, request])

  async function post(url, data, onSuccess) {
    setBusy(true)
    setError('')
    try {
      const response = await request(url, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(data),
      })
      onSuccess(await response.json())
    } catch (failure) {
      setError(failure.message)
    } finally {
      setBusy(false)
    }
  }

  function reset() {
    setAnswers({})
    setResult(null)
    setIncorrectOnly(false)
    setStarted(Date.now())
  }

  function reviewAttempt(attempt) {
    setError('')
    setQuiz({ id: attempt.quiz_id, status: 'satisfied', questions: attempt.questions })
    setAnswers(Object.fromEntries(attempt.questions.map((question, index) => [index, question.selected])))
    setResult(attempt)
    setIncorrectOnly(false)
  }

  async function retake(quizId) {
    setBusy(true)
    setError('')
    try {
      const saved = await (await request(`/api/quizzes/${quizId}`)).json()
      setQuiz(saved)
      reset()
    } catch (failure) {
      setError(failure.message)
    } finally {
      setBusy(false)
    }
  }

  const generationForm = (
      <form onSubmit={(event) => {
        event.preventDefault()
        const values = new FormData(event.currentTarget)
        const constraints = { count: Number(values.get('count')) }
        if (subjects) Object.assign(constraints, {
          subject_id: Number(subject) || null,
          generated_after: lower?.toISOString(),
          generated_before: upper?.toISOString(),
          job_ids: selected,
        })
        post(`${endpoint}/quizzes`, constraints,
          (created) => { countDialog.current?.close(); setQuiz(created); reset() })
      }}>
        {subjects && <>
          <div className="library-controls">
            <label>Subject <select value={subject} onChange={(event) => {
              setSubject(event.target.value)
              keepEligible(event.target.value, lower, upper)
            }}>
              <option value="">All subjects</option>
              {subjects.map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}
            </select></label>
            <label>Generated from <input type="date" value={from} max={to || undefined}
              onChange={(event) => { setFrom(event.target.value); keepEligible(subject, dateBoundary(event.target.value), upper) }} /></label>
            <label>Through <input type="date" value={to} min={from || undefined}
              onChange={(event) => { setTo(event.target.value); keepEligible(subject, lower, dateBoundary(event.target.value, true)) }} /></label>
          </div>
          <details>
            <summary>Choose notes ({selected.length || visible.length} of {visible.length} matching)</summary>
            {visible.length === 0 && <p>No notes match these filters.</p>}
            {visible.map((job) => <label className="quiz-choice" key={job.id}>
              <input type="checkbox" checked={selected.includes(job.id)}
                onChange={(event) => setSelected(event.target.checked
                  ? [...selected, job.id] : selected.filter((id) => id !== job.id))} />
              {job.title ?? job.filename}
            </label>)}
          </details>
        </>}
        <label>How many questions?
          <input type="number" name="count" min={1} max={20} defaultValue={10} required />
        </label>
        {invalidRange && <p role="alert">The start date must be on or before the end date.</p>}
        <div className="library-controls">
          {!isLibrary && <button type="button" className="button secondary" disabled={busy}
            onClick={() => countDialog.current.close()}>Cancel</button>}
          <button className="button secondary" disabled={busy || invalidRange || (isLibrary && visible.length === 0)}>Generate quiz</button>
        </div>
      </form>
  )

  return (
    <section className="panel inspector" aria-label="Practice quiz">
      <h2>{subjects ? 'Quiz across lectures' : 'Practice quiz'}</h2>
      {isLibrary ? generationForm : <>
        <button className="button secondary" onClick={() => countDialog.current.showModal()}>New quiz</button>
        <dialog ref={countDialog} className="panel quiz-count-dialog" aria-labelledby="quiz-count-title"
          onCancel={(event) => { if (busy) event.preventDefault() }}>
          <h3 id="quiz-count-title">Generate quiz</h3>
          {generationForm}
          {busy && <p role="status">Working on your quiz…</p>}
          {error && <p className="error" role="alert">{error}</p>}
        </dialog>
      </>}
      {busy && <p role="status">Working on your quiz…</p>}
      {error && <p className="error" role="alert">{error}</p>}
      {quiz?.status === 'infeasible' && (
        <p role="status">{quiz.message} Available by difficulty: {quiz.available.easy} easy,
          {' '}{quiz.available.medium} medium, {quiz.available.hard} hard.
          {quiz.suggestions.length > 0 && <> Suggested adjustments: {quiz.suggestions.join('; ')}.</>}</p>
      )}
      {quiz?.status === 'satisfied' && <>
        {quiz.used_fallback && <p role="status">This quiz includes questions built directly from your notes.</p>}
        {quiz.candidate_count !== undefined && (
          <p role="status">All constraints satisfied from {quiz.candidate_count} eligible questions.</p>
        )}
        {result && <label>
          <input type="checkbox" checked={incorrectOnly} onChange={(event) => setIncorrectOnly(event.target.checked)} />
          Show incorrect answers only
        </label>}
        {incorrectOnly && result?.score === result?.total && <p>No incorrect answers in this attempt.</p>}
        <form onSubmit={(event) => {
          event.preventDefault()
          post(`/api/quizzes/${quiz.id}/attempts`, {
            answers: quiz.questions.map((_, index) => answers[index]),
            elapsed_seconds: Math.floor((Date.now() - started) / 1000),
          }, (graded) => {
            setResult(graded)
            setAttempts((previous) => [graded, ...previous])
          })
        }}>
          {quiz.questions.map((question, index) => incorrectOnly && result?.questions[index].correct ? null : (
            <fieldset className="quiz-question" key={index} disabled={busy || Boolean(result)}>
              <legend>Question {index + 1} · {question.difficulty}</legend>
              <QuizText>{question.prompt}</QuizText>
              {question.kind === 'numerical' && <label>Number or fraction{' '}
                <input type="text" maxLength={80} required value={answers[index] ?? ''}
                  onChange={(event) => setAnswers({ ...answers, [index]: event.target.value })} />
              </label>}
              {question.choices.map((choice, choiceIndex) => (
                <label className="quiz-choice" key={choiceIndex}>
                  <input type="radio" name={`question-${index}`} required
                    checked={answers[index] === choiceIndex}
                    onChange={() => setAnswers({ ...answers, [index]: choiceIndex })} />
                  <span><QuizText>{choice}</QuizText></span>
                </label>
              ))}
              {result && <>
                <strong>{result.questions[index].correct ? 'Correct' : 'Incorrect'}</strong>
                <QuizText>{`Correct answer: ${question.kind === 'numerical'
                  ? result.questions[index].answer
                  : question.choices[result.questions[index].answer]}\n\n${result.questions[index].explanation}`}</QuizText>
                <p>Source section: <a href={`?lecture=${question.source.job_id}`}>{question.source.title}</a> · {question.source.heading}</p>
              </>}
            </fieldset>
          ))}
          {result ? <>
            <p role="status"><strong>{result.score} / {result.total}</strong> · {result.elapsed_seconds} s</p>
            <button className="button secondary" type="button" disabled={busy} onClick={() => retake(quiz.id)}>Retake quiz</button>
          </> : <button className="button" disabled={busy}>Submit answers</button>}
        </form>
      </>}
      {attempts.length > 0 && <details>
        <summary>Previous attempts</summary>
        <ol>{attempts.map((attempt) => (
          <li key={attempt.id} className="library-controls">
            <span>{attempt.score} / {attempt.total} · {attempt.elapsed_seconds} s</span>
            <button className="button secondary" disabled={busy} onClick={() => reviewAttempt(attempt)}>Review answers</button>
            <button className="button secondary" disabled={busy} onClick={() => retake(attempt.quiz_id)}>Retake</button>
          </li>
        ))}</ol>
      </details>}
    </section>
  )
}
