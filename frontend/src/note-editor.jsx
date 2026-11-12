import { useEffect, useState } from 'react'

export default function NoteEditor({ endpoint, request, onSave, onClose }) {
  const [versions, setVersions] = useState([])
  const [base, setBase] = useState(null)
  const [selected, setSelected] = useState(null)
  const [draft, setDraft] = useState('')
  const [loadedText, setLoadedText] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const historyUrl = `${endpoint}/note-versions`

  useEffect(() => {
    const controller = new AbortController()
    const options = { signal: controller.signal }
    async function load() {
      const history = await (await request(historyUrl, options)).json()
      const latest = history[0].id
      const note = await (await request(`${historyUrl}/${latest}`, options)).json()
      setVersions(history)
      setBase(latest)
      setSelected(latest)
      setDraft(note.markdown)
      setLoadedText(note.markdown)
    }
    load().catch((failure) => {
      if (!controller.signal.aborted) setError(failure.message)
    })
    return () => controller.abort()
  }, [historyUrl, request])

  async function openVersion(id) {
    if (draft !== loadedText && !window.confirm('Discard your unsaved edits?')) return
    setBusy(true)
    setError('')
    try {
      const note = await (await request(`${historyUrl}/${id}`)).json()
      setSelected(id)
      setDraft(note.markdown)
      setLoadedText(note.markdown)
    } catch (failure) {
      setError(failure.message)
    } finally {
      setBusy(false)
    }
  }

  async function save(event) {
    event.preventDefault()
    setBusy(true)
    setError('')
    try {
      const saved = await (await request(historyUrl, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ markdown: draft, base_version: base }),
      })).json()
      onSave(saved.markdown)
    } catch (failure) {
      setError(failure.message)
    } finally {
      setBusy(false)
    }
  }

  return (
    <section className="panel inspector note-editor" aria-label="Edit notes">
      <h2>Edit notes</h2>
      {error && <p className="error" role="alert">{error}</p>}
      {base === null && !error && <p role="status">Loading version history…</p>}
      {base !== null && (
        <form onSubmit={save}>
          <label>Version <select value={selected} disabled={busy}
            onChange={(event) => openVersion(Number(event.target.value))}>
            {versions.map((version) => (
              <option key={version.id} value={version.id}>
                {version.id === 0 ? 'Original generated notes' : new Date(version.created_at).toLocaleString()}
                {version.id === base ? ' · Current' : ''}
              </option>
            ))}
          </select></label>
          <label>Note Markdown <textarea value={draft} maxLength={250000} rows={18}
            disabled={busy} onChange={(event) => setDraft(event.target.value)} required /></label>
          <div className="library-controls">
            <button className="button" disabled={busy || !draft.trim() || (selected === base && draft === loadedText)}>
              {selected !== base && draft === loadedText ? 'Restore as new version' : 'Save new version'}
            </button>
            <button className="button secondary" type="button" disabled={busy} onClick={() => {
              if (draft === loadedText || window.confirm('Discard your unsaved edits?')) onClose()
            }}>Close editor</button>
          </div>
        </form>
      )}
      {base === null && error && <button className="button secondary" onClick={onClose}>Close editor</button>}
    </section>
  )
}
