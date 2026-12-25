import { LocateFixed } from 'lucide-react'
import { useState } from 'react'
import { ALLERGENS, allergenName, CITIES, DIETS, findMe } from './profile.js'

// Used by both sign up and the profile window.
export default function ProfileFields({ value, onChange }) {
  const [note, setNote] = useState('')
  const [locating, setLocating] = useState(false)
  const set = (field) => (event) => onChange({ ...value, [field]: event.target.value })
  // A new street makes the saved position wrong, so the server falls back to the city centre.
  const move = (field) => (event) => onChange({ ...value, [field]: event.target.value, lat: null, lng: null })
  const toggle = (a) =>
    onChange({ ...value, allergens: value.allergens.includes(a) ? value.allergens.filter((x) => x !== a) : [...value.allergens, a] })

  async function locate() {
    setNote('')
    setLocating(true)
    try {
      const found = await findMe()
      onChange({ ...value, ...found })
      setNote(found.area ? 'Found you. Please check the street and add your flat or house number.' : 'Found your position. Please type the street.')
    } catch (error) {
      setNote(error.message)
    }
    setLocating(false)
  }

  return (
    <>
      <label>Name<input required maxLength={80} autoComplete="name" value={value.name} onChange={set('name')} /></label>
      <fieldset className="address">
        <legend>Delivery address</legend>
        <button type="button" className="secondary wide" onClick={locate} disabled={locating}><LocateFixed size={16} /> {locating ? 'Finding you…' : 'Use my current location'}</button>
        {note && <p className="muted small wide" role="status">{note}</p>}
        <label className="wide">Flat, house or building<input required maxLength={60} autoComplete="address-line1" placeholder="Flat 302, Lake View" value={value.house} onChange={set('house')} /></label>
        <label className="wide">Street and area<input required minLength={3} maxLength={140} autoComplete="address-line2" placeholder="100 Feet Road, Indiranagar" value={value.area} onChange={move('area')} /></label>
        <label className="wide">Landmark (optional)<input maxLength={50} placeholder="City Mall" value={value.landmark} onChange={set('landmark')} /></label>
        <label>City<select value={value.city} onChange={move('city')}>{Object.keys(CITIES).map((c) => <option key={c}>{c}</option>)}</select></label>
        <label>PIN code<input required inputMode="numeric" autoComplete="postal-code" maxLength={6} pattern={`${CITIES[value.city].pin}[0-9]{4}`} title={`6 digits. ${value.city} PIN codes start with ${CITIES[value.city].pin}.`} placeholder={`${CITIES[value.city].pin}0001`} value={value.pin} onChange={move('pin')} /></label>
        <p className="muted small wide">Your location button uses OpenStreetMap to find the street.</p>
      </fieldset>
      <label>Diet<select value={value.diet} onChange={set('diet')}>{Object.entries(DIETS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select></label>
      <fieldset>
        <legend>Allergies. Genie can never order these for you.</legend>
        {[...new Set([...Object.keys(ALLERGENS), ...value.allergens])].map((a) => (
          <button type="button" key={a} className={`chip ${value.allergens.includes(a) ? 'on' : ''}`} aria-pressed={value.allergens.includes(a)} onClick={() => toggle(a)}>{allergenName(a)}</button>
        ))}
      </fieldset>
      <label>Budget per order in ₹ (optional)
        <input type="number" min={1} max={100000} placeholder="No budget" value={value.budget ?? ''} onChange={(e) => onChange({ ...value, budget: e.target.value ? Number(e.target.value) : null })} />
        <span className="muted small hint">A safety net: Genie asks you twice before ordering above this. Above ₹2,000 it always asks twice.</span>
      </label>
    </>
  )
}
