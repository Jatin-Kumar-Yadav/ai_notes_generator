import { useEffect, useState } from 'react'
import { createRoot } from 'react-dom/client'
import Markdown, { defaultUrlTransform } from 'react-markdown'
import remarkMath from 'remark-math'
import rehypeKatex from 'rehype-katex'
import 'katex/dist/katex.min.css'
import './styles.css'

const inputFormats = '.mp4,.mkv,.avi,.mov'
const imagePath = /^\.\.\/detected_keyframes\/lecture\/(keyframe_\d+_\d+(?:\.\d+)?s\.jpg)$/

async function request(url, options) {
  const response = await fetch(url, options)
  if (!response.ok) {
    const error = await response.json().catch(() => null)
    throw new Error(typeof error?.detail === 'string' ? error.detail : 'The local server could not complete the request.')
  }
  return response
}

function Notes({ endpoint, markdown }) {
  return (
    <article className="notes">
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
          img: ({ src, alt }) => src ? <img src={src} alt={alt} loading="lazy" /> : null,
        }}
      >
        {markdown}
      </Markdown>
    </article>
  )
}

function App() {
  const [file, setFile] = useState(null)
  const [uploading, setUploading] = useState(false)
  const [jobId, setJobId] = useState(() => new URLSearchParams(location.search).get('lecture'))
  const [job, setJob] = useState(null)
  const [markdown, setMarkdown] = useState(null)
  const [error, setError] = useState('')
  const endpoint = jobId ? `/api/jobs/${encodeURIComponent(jobId)}` : null

  useEffect(() => {
    if (!endpoint) return
    const controller = new AbortController()
    const options = { signal: controller.signal }
    let timer

    async function poll() {
      try {
        const status = await (await request(endpoint, options)).json()
        setJob(status)
        setError('')
        if (status.status === 'complete') {
          setMarkdown(await (await request(`${endpoint}/notes`, options)).text())
        } else if (status.status !== 'failed') {
          timer = setTimeout(poll, 1500)
        }
      } catch (failure) {
        if (!controller.signal.aborted) setError(failure.message)
      }
    }

    poll()
    return () => {
      controller.abort()
      clearTimeout(timer)
    }
  }, [endpoint])

  async function upload(event) {
    event.preventDefault()
    if (!file || uploading) return
    setUploading(true)
    setError('')
    try {
      const response = await request(`/api/jobs?filename=${encodeURIComponent(file.name)}`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/octet-stream' },
        body: file,
      })
      const created = await response.json()
      history.replaceState(null, '', `?lecture=${created.id}`)
      setJob(created)
      setJobId(created.id)
    } catch (failure) {
      setError(failure.message)
    } finally {
      setUploading(false)
    }
  }

  return (
    <>
      <header className="top">
        <a className="brand" href="/" aria-label="Lecture Notes home">
          <span className="mark" aria-hidden="true">≡</span> Lecture Notes
        </a>
        <span className="local"><i /> LOCAL WORKSPACE</span>
      </header>
      <main className={markdown ? 'layout reading' : 'layout'}>
        {markdown ? (
          <>
            <div className="toolbar">
              <span className="filename">{job.filename}</span>
              <a className="button secondary" href={`${endpoint}/notes?download=true`}>Download Markdown</a>
            </div>
            <Notes endpoint={endpoint} markdown={markdown} />
          </>
        ) : (
          <div className="intro">
            <p className="eyebrow"><span /> STUDY WORKSPACE</p>
            <h1>{endpoint ? 'Preparing your notes' : 'Turn a lecture into study notes'}</h1>
            <p className="subtitle">
              {endpoint ? job?.filename : 'Upload a math lecture to get a study guide with worked steps, equations, and screenshots from the video.'}
            </p>
            {endpoint ? (
              <section className="panel progress" aria-label="Lecture processing">
                <span className={job?.status === 'failed' || error ? 'step-dot stopped' : 'step-dot'} />
                <div aria-live="polite">
                  <h2>{job?.stage ?? 'Checking processing status'}</h2>
                  <p>{job?.message ?? (error ? 'Open this lecture again to refresh its status.' : 'You can keep this page open while your lecture processes.')}</p>
                </div>
              </section>
            ) : (
              <form className="panel upload" onSubmit={upload}>
                <label className="picker">
                  <span className="upload-icon" aria-hidden="true">↑</span>
                  <strong>{file ? file.name : 'Choose a lecture video'}</strong>
                  <span className="formats">MP4, MKV, AVI, or MOV · Up to 1 GB</span>
                  <input type="file" accept={inputFormats} aria-label="Choose a lecture video"
                    disabled={uploading} onChange={(event) => setFile(event.target.files[0] ?? null)} />
                </label>
                <button className="button" disabled={!file || uploading}>
                  {uploading ? 'Uploading lecture…' : 'Generate notes →'}
                </button>
              </form>
            )}
            {error && <p className="error" role="alert">{error}</p>}
            {endpoint && <a className="back" href="/">← Upload another lecture</a>}
          </div>
        )}
      </main>
    </>
  )
}

createRoot(document.getElementById('root')).render(<App />)
