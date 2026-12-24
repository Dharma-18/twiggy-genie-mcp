import { useEffect, useState } from 'react'
import { api, getToken, setToken } from './api.js'
import Login from './Login.jsx'
import Home from './Home.jsx'

export default function App() {
  const [profile, setProfile] = useState(null)
  const [loading, setLoading] = useState(Boolean(getToken()))

  async function loadProfile() {
    try {
      setProfile(await api('GET', '/profile'))
    } catch (error) {
      if (error.status === 401) setToken(null)
    }
    setLoading(false)
  }

  useEffect(() => {
    if (getToken()) loadProfile()
  }, [])

  function logIn(token) {
    setToken(token)
    return loadProfile()
  }

  function logOut() {
    setToken(null)
    setProfile(null)
  }

  if (loading) return <p className="center muted">Loading…</p>
  if (!profile) return <Login onToken={logIn} />
  return <Home key={profile.id} profile={profile} onProfile={setProfile} onLogOut={logOut} />
}
