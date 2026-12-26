// City centres match backend/app/config.py.
export const CITIES = {
  Bengaluru: { at: [12.9716, 77.5946], pin: '56' },
  Mumbai: { at: [19.076, 72.8777], pin: '40' },
  Delhi: { at: [28.6139, 77.209], pin: '11' },
  Hyderabad: { at: [17.385, 78.4867], pin: '50' },
  Chennai: { at: [13.0827, 80.2707], pin: '60' },
  Pune: { at: [18.5204, 73.8567], pin: '41' },
}
export const DIETS = { veg: 'Vegetarian', jain: 'Jain', eggetarian: 'Eggetarian', nonveg: 'Non-vegetarian' }
export const ALLERGENS = { peanut: 'Peanut', tree_nut: 'Tree nuts', dairy: 'Dairy', gluten: 'Gluten', soy: 'Soy', egg: 'Egg', shellfish: 'Shellfish' }
export const allergenName = (a) => ALLERGENS[a] || a

// ---------- Address ----------
// The form has separate boxes; the server stores one line, as printed on an order:
// "Flat 302, Residency Road, near City Mall, Bengaluru 560025"

export const EMPTY_FORM = { name: '', house: '', area: '', landmark: '', pin: '', city: 'Bengaluru', diet: 'veg', allergens: [], budget: null, lat: null, lng: null }

export function toForm(profile) {
  const parts = profile.address.match(/^([^,]+), (.+?)(?:, near ([^,]+))?, [A-Za-z]+ (\d{6})$/)
  const [, house = '', area = profile.address, landmark = '', pin = ''] = parts || []
  return { ...profile, house, area, landmark, pin }
}

export function toProfile(form) {
  const { name, city, diet, allergens, budget, lat, lng } = form
  if (!form.house && !form.area) return { name, address: '', city, diet, allergens, budget, lat, lng }
  const noCommas = (text) => text.replaceAll(',', ' ').trim() // Commas separate the parts.
  const landmark = noCommas(form.landmark)
  const address = `${noCommas(form.house)}, ${form.area.trim()}${landmark ? `, near ${landmark}` : ''}, ${city} ${form.pin}`
  return { name, address, city, diet, allergens, budget, lat, lng }
}

const cityAt = (lat, lng) => Object.keys(CITIES).find((c) => Math.abs(CITIES[c].at[0] - lat) < 0.5 && Math.abs(CITIES[c].at[1] - lng) < 0.5)

// Asks the browser for the position, then OpenStreetMap for the street there.
export async function findMe() {
  const position = await new Promise((resolve, reject) => {
    if (!navigator.geolocation) reject(new Error('This browser cannot share a location. Please type your address.'))
    else navigator.geolocation.getCurrentPosition(resolve, () => reject(new Error('Location is blocked or unavailable. Please type your address.')), { enableHighAccuracy: true, timeout: 10000 })
  })
  const { latitude: lat, longitude: lng } = position.coords
  const city = cityAt(lat, lng)
  if (!city) throw new Error(`You are outside our delivery area. Twiggy delivers in ${Object.keys(CITIES).join(', ')}. Pick one and type an address there.`)
  const found = { city, lat, lng }
  try {
    const response = await fetch(`https://nominatim.openstreetmap.org/reverse?format=jsonv2&lat=${lat}&lon=${lng}&accept-language=en`)
    const { address = {} } = await response.json()
    const area = [address.road, address.neighbourhood, address.suburb].filter(Boolean).join(', ')
    if (area) found.area = area
    if (address.postcode?.startsWith(CITIES[city].pin)) found.pin = address.postcode.replace(/\s/g, '')
  } catch {
    // The position alone is still useful for distances; the user types the street.
  }
  return found
}
