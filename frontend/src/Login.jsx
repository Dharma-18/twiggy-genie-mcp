import { Lock } from 'lucide-react'
import { useState } from 'react'
import { api } from './api.js'
import { EMPTY_FORM, toProfile } from './profile.js'
import { CityField, FoodFields } from './ProfileFields.jsx'

export default function Login({ onToken }) {
  const [mode, setMode] = useState('login')
  const [step, setStep] = useState(1) // Sign up only: 1 is the account, 2 is food.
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
      setStep(1) // Most problems, like a used email, are fixed there.
      setBusy(false)
    }
  }

  function onSubmit(event) {
    event.preventDefault()
    if (mode === 'signup' && step === 1) {
      setError('')
      return setStep(2)
    }
    submit(() => (mode === 'login' ? api('POST', '/auth/login', { email, password }) : api('POST', '/auth/signup', { ...toProfile(profile), email, password })))
  }

  const demo = () => submit(() => api('POST', '/eval/token', { diet: 'veg', allergens: ['peanut'], city: 'Bengaluru', budget: 500 }))

  const signup = mode === 'signup'
  const choose = (next) => { setMode(next); setStep(1); setError('') }

  return (
    <main className="login">
      <form className="card" onSubmit={onSubmit}>
        <h1><img src="/icon.svg" alt="" /> Twiggy Genie</h1>
        {signup && step === 2 ? (
          <>
            <p className="muted center-text">Last step. This keeps unsafe food off your screen. You can change it any time.</p>
            <CityField value={profile} onChange={setProfile} />
            <FoodFields value={profile} onChange={setProfile} />
            <button className="primary" disabled={busy}>{busy ? 'One moment…' : 'Show me food'}</button>
            <button type="button" className="secondary" onClick={() => setStep(1)}>Back</button>
          </>
        ) : (
          <>
            <p className="muted center-text">Tell Genie what you feel like eating. Your diet and allergies are always respected.</p>
            <div className="tabs">
              <button type="button" className={signup ? '' : 'on'} onClick={() => choose('login')}>Log in</button>
              <button type="button" className={signup ? 'on' : ''} onClick={() => choose('signup')}>Sign up</button>
            </div>
            {signup && <label>Name<input name="name" required maxLength={80} autoComplete="name" value={profile.name} onChange={(e) => setProfile({ ...profile, name: e.target.value })} /></label>}
            <label>Email<input name="email" type="email" required autoComplete="email" value={email} onChange={(e) => setEmail(e.target.value)} /></label>
            <label>Password<input name="password" type="password" required minLength={signup ? 8 : 1} placeholder={signup ? 'At least 8 characters' : ''} autoComplete={signup ? 'new-password' : 'current-password'} value={password} onChange={(e) => setPassword(e.target.value)} /></label>
            {error && <p className="error" role="alert">{error}</p>}
            <button className="primary" disabled={busy}>{busy ? 'One moment…' : signup ? 'Next' : 'Log in'}</button>
            <button type="button" className="secondary" disabled={busy} onClick={demo}>Try it without an account</button>
            <p className="muted small center-text"><Lock size={13} /> The demo is a vegetarian in Bengaluru with a peanut allergy.</p>
          </>
        )}
      </form>
    </main>
  )
}
