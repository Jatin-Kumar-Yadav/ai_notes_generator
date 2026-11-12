import { createRoot } from 'react-dom/client'

const params = new URLSearchParams(location.search)
const page = params.get('workspace')
const showWorkspace = params.has('lecture') || params.has('revision') ||
  (page && !['entry', 'about'].includes(page))
function render({ default: Page }) {
  createRoot(document.getElementById('root')).render(<Page />)
}

if (showWorkspace) {
  import('./main.jsx').then(render)
} else {
  import('./landing.tsx').then(render)
}
