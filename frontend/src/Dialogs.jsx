import { X } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { api, getToken } from './api.js'
import ProfileFields from './ProfileFields.jsx'

function Dialog({ title, onClose, children }) {
  const ref = useRef(null)
  useEffect(() => {
    ref.current.showModal()
  }, []) // The browser handles focus and Escape.
  return (
    <dialog ref={ref} onClose={onClose}>
      <button className="icon close" onClick={onClose} aria-label="Close"><X size={18} /></button>
      <h2>{title}</h2>
      {children}
    </dialog>
  )
}

export function ProfileDialog({ profile, onClose, onSaved }) {
  const [value, setValue] = useState(profile)
  const [error, setError] = useState('')

  async function save(event) {
    event.preventDefault()
    // A new city needs a new location, so let the server use that city's centre.
    const moved = value.city !== profile.city
    try {
      onSaved(await api('PUT', '/profile', moved ? { ...value, lat: null, lng: null } : value))
    } catch (e) {
      setError(e.message)
    }
  }

  return (
    <Dialog title="Your profile" onClose={onClose}>
      <form onSubmit={save}>
        <ProfileFields value={value} onChange={setValue} />
        {error && <p className="error" role="alert">{error}</p>}
        <button className="primary">Save</button>
      </form>
    </Dialog>
  )
}

export function ConnectDialog({ onClose }) {
  const [copied, setCopied] = useState('')
  const url = `${window.location.origin}/mcp`
  const config = JSON.stringify({ mcpServers: { twiggy: { url, headers: { Authorization: `Bearer ${getToken()}` } } } }, null, 2)

  async function copy(name, text) {
    await navigator.clipboard.writeText(text)
    setCopied(name)
  }

  return (
    <Dialog title="Use Twiggy from another assistant" onClose={onClose}>
      <p>Twiggy is an MCP server. Add it to Cursor, MCP Inspector or any client that supports Streamable HTTP and a Bearer token. Your cart and orders are shared with this page.</p>
      <p><code>{url}</code></p>
      <div className="chips">
        <button className="secondary" onClick={() => copy('url', url)}>{copied === 'url' ? 'Copied' : 'Copy URL'}</button>
        <button className="secondary" onClick={() => copy('token', getToken())}>{copied === 'token' ? 'Copied' : 'Copy token'}</button>
        <button className="primary" onClick={() => copy('config', config)}>{copied === 'config' ? 'Copied' : 'Copy Cursor config'}</button>
      </div>
      <p className="muted small">Keep the token private. Anyone who has it can order as you.</p>
    </Dialog>
  )
}
