import { Lock } from 'lucide-react'
import { useState } from 'react'
import { api } from './api.js'
import { EMPTY_FORM, toProfile } from './profile.js'
import ProfileFields from './ProfileFields.jsx'

export default function Login({ onToken }) {
  const [mode, setMode] = useState('login')
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [profile, setProfile] = useState(EMPTY_FORM)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  async function submit(request) {
    setBusy(true)
    setError('')
    try {
      const { token } = await request()
      await onToken(token)
    } catch (e) {
      setError(e.message)
      setBusy(false)
    }
  }

  function onSubmit(event) {
    event.preventDefault()
    submit(() => (mode === 'login' ? api('POST', '/auth/login', { email, password }) : api('POST', '/auth/signup', { ...toProfile(profile), email, password })))
  }

  const demo = () => submit(() => api('POST', '/eval/token', { diet: 'veg', allergens: ['peanut'], city: 'Bengaluru', budget: 500 }))

  return (
    <main className="login">
      <form className="card" onSubmit={onSubmit}>
        <h1><img src="/icon.svg" alt="" /> Twiggy Genie</h1>
        <p className="muted center-text">Tell Genie what you feel like eating. Your diet and allergies are always respected.</p>
        <div className="tabs">
          <button type="button" className={mode === 'login' ? 'on' : ''} onClick={() => setMode('login')}>Log in</button>
          <button type="button" className={mode === 'signup' ? 'on' : ''} onClick={() => setMode('signup')}>Sign up</button>
        </div>
        <label>Email<input type="email" required autoComplete="email" value={email} onChange={(e) => setEmail(e.target.value)} /></label>
        <label>Password<input type="password" required minLength={mode === 'signup' ? 8 : 1} autoComplete={mode === 'login' ? 'current-password' : 'new-password'} value={password} onChange={(e) => setPassword(e.target.value)} /></label>
        {mode === 'signup' && <ProfileFields value={profile} onChange={setProfile} />}
        {error && <p className="error" role="alert">{error}</p>}
        <button className="primary" disabled={busy}>{busy ? 'One moment…' : mode === 'login' ? 'Log in' : 'Create account'}</button>
        <button type="button" className="secondary" disabled={busy} onClick={demo}>Try it without an account</button>
        <p className="muted small center-text"><Lock size={13} /> The demo is a vegetarian in Bengaluru with a peanut allergy.</p>
      </form>
    </main>
  )
}
