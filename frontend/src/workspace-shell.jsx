import { useEffect, useState } from 'react'
import { ArrowLeft, BarChart3, Brain, ClipboardList, ChevronRight, House, KeyRound, Library, MessageSquare, PanelLeftClose, PanelLeftOpen, Plus, Search, Settings, Sparkles, User } from 'lucide-react'
import './workspace-theme.css'

const navigation = [
  ['home', 'Home', House], ['new', 'New Notes', Plus], ['notes', 'My Notes', Library],
  ['study', 'Study tools', Brain], ['chat', 'Study Chat', MessageSquare], ['revision', 'Revision plan', ClipboardList], ['evaluation', 'Evaluation', BarChart3], ['settings', 'Settings', Settings],
]

export function workspacePreferences() {
  try {
    return JSON.parse(localStorage.getItem('notesense.preferences') ?? '{}') || {}
  } catch {
    return {}
  }
}

function GeminiSettings({ request }) {
  const [configured, setConfigured] = useState(null)
  const [busy, setBusy] = useState(false)
  const [message, setMessage] = useState('')
  const [error, setError] = useState('')

  useEffect(() => {
    const controller = new AbortController()
    request('/api/settings/gemini', { signal: controller.signal })
      .then((response) => response.json())
      .then((status) => { if (!controller.signal.aborted) setConfigured(status.configured) })
      .catch((failure) => { if (!controller.signal.aborted) setError(failure.message) })
    return () => controller.abort()
  }, [request])

  async function save(event) {
    event.preventDefault()
    const form = event.currentTarget
    const key = new FormData(form).get('api_key').trim()
    setBusy(true)
    setMessage('')
    setError('')
    try {
      await request('/api/settings/gemini', {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ api_key: key }),
      })
      form.reset()
      setConfigured(true)
      setMessage('Gemini API key saved.')
    } catch (failure) {
      setError(failure.message)
    } finally {
      setBusy(false)
    }
  }

  return (
    <form className="panel settings-panel" onSubmit={save}>
      <h3>Gemini API key</h3>
      {configured !== null && <p>{configured ? 'A key is configured.' : 'Add a key to enable Gemini features.'}</p>}
      <label>New API key <input name="api_key" type="password" autoComplete="off" spellCheck={false}
        autoCapitalize="none" maxLength={256} required disabled={busy} /></label>
      <button className="button" disabled={busy}>{busy ? 'Saving…' : 'Save API key'}</button>
      {message && <p role="status">{message}</p>}
      {error && <p className="error" role="alert">{error}</p>}
    </form>
  )
}

export function WorkspaceSettings({ preferences, onSave, request }) {
  const [saved, setSaved] = useState(false)
  const [tab, setTab] = useState('profile')
  return (
    <div className="settings-view">
      <div className="workspace-heading"><div><h2>Settings</h2><p>Shape NoteSense around the way you study.</p></div></div>
      <div className="workspace-settings-grid">
        <nav className="workspace-settings-nav" aria-label="Settings sections">
          {[['profile', 'Profile', User], ['preferences', 'Preferences', Settings],
            ['gemini', 'Gemini API key', KeyRound]].map(([id, label, Icon]) => (
            <button key={id} type="button" aria-pressed={tab === id} onClick={() => { setTab(id); setSaved(false) }}>
              <Icon size={16} /> {label} <ChevronRight size={15} />
            </button>
          ))}
        </nav>
        {tab === 'gemini' ? <GeminiSettings request={request} /> :
          <form className="panel settings-panel" onChange={() => setSaved(false)} onSubmit={(event) => {
          event.preventDefault()
          const fields = new FormData(event.currentTarget)
          const updated = {
            name: String(fields.get('name')).trim(),
            source: fields.get('source'),
            collapsed: fields.has('collapsed'),
          }
          localStorage.setItem('notesense.preferences', JSON.stringify(updated))
          onSave(updated)
          setSaved(true)
        }}>
          <h3>{tab === 'profile' ? 'Profile details' : 'Workspace preferences'}</h3>
          <label hidden={tab !== 'profile'}>Display name <input name="name" maxLength={80} defaultValue={preferences.name ?? ''} /></label>
          <label hidden={tab !== 'preferences'}>Default lecture source <select name="source" defaultValue={preferences.source ?? 'youtube'}>
            <option value="upload">Upload video</option>
            <option value="youtube">YouTube video URL</option>
            <option value="transcript">YouTube URL with transcript</option>
          </select></label>
          <label hidden={tab !== 'preferences'}><input type="checkbox" name="collapsed" defaultChecked={preferences.collapsed} /> Start with the sidebar collapsed</label>
          <button className="button">Save changes</button>
          {saved && <p role="status">Preferences saved.</p>}
          </form>}
      </div>
    </div>
  )
}

export default function WorkspaceShell({ page, title, preferences, children }) {
  const [collapsed, setCollapsed] = useState(Boolean(preferences.collapsed))
  const name = preferences.name || 'Local workspace'
  const initials = preferences.name ? name.split(/\s+/).slice(0, 2).map((word) => word[0]).join('').toUpperCase() : 'NS'
  return (
    <div className={`workspace-shell${collapsed ? ' workspace-collapsed' : ''}`}>
      <aside className="workspace-sidebar">
        <div className="workspace-sidebar-head">
          <a className="workspace-brand" href="/" aria-label="NoteSense landing page">
            <span className="workspace-mark"><Sparkles size={17} /></span><strong>NoteSense</strong>
          </a>
          <button type="button" className="workspace-collapse" aria-label={collapsed ? 'Expand sidebar' : 'Collapse sidebar'}
            aria-expanded={!collapsed} onClick={() => setCollapsed(!collapsed)}>
            {collapsed ? <PanelLeftOpen size={18} /> : <PanelLeftClose size={18} />}
          </button>
        </div>
        <nav className="workspace-nav" aria-label="Workspace">
          {navigation.map(([id, label, Icon]) => (
            <a key={id} href={`/?workspace=${id}`} title={label} aria-label={label}
              aria-current={page === id ? 'page' : undefined}>
              <Icon size={20} aria-hidden="true" /><span>{label}</span>
            </a>
          ))}
        </nav>
        <div className="workspace-profile">
          <span className="workspace-mark">{initials}</span>
          <span className="workspace-profile-name">{name}</span>
          <a href="/" aria-label="Back to landing page" title="Back to landing page"><ArrowLeft size={17} /></a>
        </div>
      </aside>
      <div className="workspace-content">
        <header className="workspace-topbar">
          <div><span>Workspace</span><h1>{title}</h1></div>
          <div className="workspace-top-actions">
            <a href="/?workspace=notes#library-search" aria-label="Search notes" title="Search notes"><Search size={20} /></a>
            <a href="/?workspace=settings" className="workspace-avatar" aria-label="Workspace settings">{initials}</a>
          </div>
        </header>
        {children}
      </div>
    </div>
  )
}
