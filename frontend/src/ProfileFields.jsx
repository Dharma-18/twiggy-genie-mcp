import { ALLERGENS, allergenName, CITIES, DIETS } from './profile.js'

// Used by both sign up and the profile window.
export default function ProfileFields({ value, onChange }) {
  const set = (field) => (event) => onChange({ ...value, [field]: event.target.value })
  const toggle = (a) =>
    onChange({ ...value, allergens: value.allergens.includes(a) ? value.allergens.filter((x) => x !== a) : [...value.allergens, a] })

  return (
    <>
      <label>Name<input required maxLength={80} autoComplete="name" value={value.name} onChange={set('name')} /></label>
      <label>Delivery address<input required minLength={3} maxLength={300} autoComplete="street-address" value={value.address} onChange={set('address')} /></label>
      <div className="row">
        <label>City<select value={value.city} onChange={set('city')}>{CITIES.map((c) => <option key={c}>{c}</option>)}</select></label>
        <label>Diet<select value={value.diet} onChange={set('diet')}>{Object.entries(DIETS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select></label>
        <label>Budget ₹<input type="number" min={1} max={100000} placeholder="None" value={value.budget ?? ''} onChange={(e) => onChange({ ...value, budget: e.target.value ? Number(e.target.value) : null })} /></label>
      </div>
      <fieldset>
        <legend>Allergies. Genie can never order these for you.</legend>
        {[...new Set([...Object.keys(ALLERGENS), ...value.allergens])].map((a) => (
          <button type="button" key={a} className={`chip ${value.allergens.includes(a) ? 'on' : ''}`} aria-pressed={value.allergens.includes(a)} onClick={() => toggle(a)}>{allergenName(a)}</button>
        ))}
      </fieldset>
    </>
  )
}
