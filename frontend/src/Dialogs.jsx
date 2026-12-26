import { X } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { api, getToken } from './api.js'
import { toForm, toProfile } from './profile.js'
import { AddressFields, BudgetField, FoodFields } from './ProfileFields.jsx'

export function Dialog({ title, onClose, children }) {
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

// Edits the profile. With addressOnly it asks just for the address, when the first order needs one.
export function ProfileDialog({ profile, addressOnly, onClose, onSaved }) {
  const [value, setValue] = useState(() => toForm(profile))
  const [error, setError] = useState('')

  async function save(event) {
    event.preventDefault()
    try {
      onSaved(await api('PUT', '/profile', toProfile(value)))
    } catch (e) {
      setError(e.message)
    }
  }

  return (
    <Dialog title={addressOnly ? 'Where should we deliver?' : 'Your profile'} onClose={onClose}>
      <form onSubmit={save}>
        {!addressOnly && <label>Name<input name="name" required maxLength={80} autoComplete="name" value={value.name} onChange={(e) => setValue({ ...value, name: e.target.value })} /></label>}
        <AddressFields value={value} onChange={setValue} required={addressOnly} />
        {!addressOnly && <FoodFields value={value} onChange={setValue} />}
        {!addressOnly && <BudgetField value={value} onChange={setValue} />}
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
