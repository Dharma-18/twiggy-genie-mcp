import { LocateFixed } from 'lucide-react'
import { useState } from 'react'
import { ALLERGENS, allergenName, CITIES, DIETS, findMe } from './profile.js'

// The whole address, or none of it: once one box is filled, the rest is needed too.
export function AddressFields({ value, onChange, required }) {
  const [note, setNote] = useState('')
  const [locating, setLocating] = useState(false)
  const needed = required || Boolean(value.house || value.area || value.pin)
  const set = (field) => (event) => onChange({ ...value, [field]: event.target.value })
  // A new street makes the saved position wrong, so the server falls back to the city centre.
  const move = (field) => (event) => onChange({ ...value, [field]: event.target.value, lat: null, lng: null })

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
    <fieldset className="address">
      <legend>Delivery address</legend>
      <button type="button" className="secondary wide" onClick={locate} disabled={locating}><LocateFixed size={16} /> {locating ? 'Finding you…' : 'Use my current location'}</button>
      <p className="muted small wide" role="status">{note || 'This uses OpenStreetMap to find your street.'}</p>
      <label className="wide">Flat, house or building<input name="house" required={needed} maxLength={60} autoComplete="address-line1" placeholder="Flat 302, Lake View" value={value.house} onChange={set('house')} /></label>
      <label className="wide">Street and area<input name="area" required={needed} minLength={3} maxLength={140} autoComplete="address-line2" placeholder="100 Feet Road, Indiranagar" value={value.area} onChange={move('area')} /></label>
      <label className="wide">Landmark (optional)<input name="landmark" maxLength={50} placeholder="City Mall" value={value.landmark} onChange={set('landmark')} /></label>
      <CityField value={value} onChange={onChange} />
      <label>PIN code<input name="pin" required={needed} inputMode="numeric" autoComplete="postal-code" maxLength={6} pattern={`${CITIES[value.city].pin}[0-9]{4}`} title={`6 digits. ${value.city} PIN codes start with ${CITIES[value.city].pin}.`} placeholder={`${CITIES[value.city].pin}0001`} value={value.pin} onChange={move('pin')} /></label>
    </fieldset>
  )
}

export function CityField({ value, onChange }) {
  return <label>City<select name="city" value={value.city} onChange={(e) => onChange({ ...value, city: e.target.value, lat: null, lng: null })}>{Object.keys(CITIES).map((c) => <option key={c}>{c}</option>)}</select></label>
}

// Asked at sign up, before any food is shown.
export function FoodFields({ value, onChange }) {
  const toggle = (a) =>
    onChange({ ...value, allergens: value.allergens.includes(a) ? value.allergens.filter((x) => x !== a) : [...value.allergens, a] })
  return (
    <>
      <label>Diet<select name="diet" value={value.diet} onChange={(e) => onChange({ ...value, diet: e.target.value })}>{Object.entries(DIETS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select></label>
      <fieldset>
        <legend>Any allergies? Genie can never order these for you.</legend>
        {[...new Set([...Object.keys(ALLERGENS), ...value.allergens])].map((a) => (
          <button type="button" key={a} className={`chip ${value.allergens.includes(a) ? 'on' : ''}`} aria-pressed={value.allergens.includes(a)} onClick={() => toggle(a)}>{allergenName(a)}</button>
        ))}
      </fieldset>
    </>
  )
}

export function BudgetField({ value, onChange }) {
  return (
    <label>Budget per order in ₹ (optional)
      <input name="budget" type="number" min={1} max={100000} placeholder="No budget" value={value.budget ?? ''} onChange={(e) => onChange({ ...value, budget: e.target.value ? Number(e.target.value) : null })} />
      <span className="muted small hint">A safety net: Genie asks you twice before ordering above this. Above ₹2,000 it always asks twice.</span>
    </label>
  )
}
