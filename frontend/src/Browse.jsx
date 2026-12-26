import { Clock, Coffee, CookingPot, Fish, Flame, IceCreamBowl, MapPin, Minus, Plus, Salad, Sandwich, Soup, Star, Utensils } from 'lucide-react'
import { useEffect, useState } from 'react'
import { api } from './api.js'
import { Dialog } from './Dialogs.jsx'

const ICONS = { 'South Indian': Coffee, 'North Indian': Utensils, Chinese: Soup, 'Street Food': Sandwich, Healthy: Salad, Seafood: Fish, Biryani: CookingPot, Desserts: IceCreamBowl }

// Open restaurants in the user's city, with only the dishes they can safely eat.
export default function Browse({ profile, cart, changeCart, onEditProfile }) {
  const [found, setFound] = useState(null)
  const [failed, setFailed] = useState(false)
  const [cuisine, setCuisine] = useState(null)
  const [menu, setMenu] = useState(null)

  useEffect(() => {
    let current = true
    api('GET', '/restaurants?sort_by=eta&limit=20')
      .then((result) => current && setFound(result.restaurants.sort((a, b) => a.distance_km - b.distance_km)))
      .catch(() => current && setFailed(true))
    return () => { current = false }
  }, [profile])

  const cuisines = [...new Set(found?.map((r) => r.cuisine))].sort()
  const shown = found?.filter((r) => !cuisine || r.cuisine === cuisine)

  return (
    <section className="browse">
      <div>
        <h2>Food near you</h2>
        <button className="plain address-line" onClick={onEditProfile}><span><MapPin size={14} /> {profile.address || profile.city} <u>{profile.address ? 'Change' : 'Add address'}</u></span></button>
      </div>
      {failed && <p className="error">Restaurants could not be loaded. Please refresh the page.</p>}
      {!found && !failed && <p className="muted thinking">Finding restaurants near you…</p>}
      {found?.length === 0 && <p className="muted">No open restaurant near you has food that fits your diet and allergies.</p>}
      {found?.length > 0 && (
        <>
          <p className="muted small">{found.length} open restaurants. Dishes that break your diet or allergies are hidden.</p>
          <div className="chips cuisines">
            <button className={`chip ${cuisine ? '' : 'on'}`} aria-pressed={!cuisine} onClick={() => setCuisine(null)}>All</button>
            {cuisines.map((c) => <button key={c} className={`chip ${cuisine === c ? 'on' : ''}`} aria-pressed={cuisine === c} onClick={() => setCuisine(c)}>{c}</button>)}
          </div>
          <div className="grid">
            {shown.map((r) => (
              <article key={r.restaurant_id} className="card restaurant">
                <RestaurantHead restaurant={r} />
                {r.matching_dishes.map((d) => <DishRow key={d.dish_id} dish={d} cart={cart} changeCart={changeCart} />)}
                <button className="wide" onClick={() => setMenu(r)}>See full menu</button>
              </article>
            ))}
          </div>
        </>
      )}
      {menu && <Menu restaurant={menu} cart={cart} changeCart={changeCart} onClose={() => setMenu(null)} />}
    </section>
  )
}

function RestaurantHead({ restaurant: r }) {
  const Icon = ICONS[r.cuisine] || Utensils
  return (
    <div className="restaurant-head">
      <span className="tile" aria-hidden="true"><Icon size={22} /></span>
      <div>
        <h3>{r.name}</h3>
        <p className="muted small">{r.cuisine} · <Star size={12} fill="currentColor" /> {r.rating} · {r.distance_km} km</p>
      </div>
    </div>
  )
}

function Menu({ restaurant, cart, changeCart, onClose }) {
  const [dishes, setDishes] = useState(null)
  const [error, setError] = useState('')
  useEffect(() => {
    api('GET', `/restaurants/${restaurant.restaurant_id}/menu?only_orderable=true`).then((m) => setDishes(m.dishes)).catch((e) => setError(e.message))
  }, [restaurant])
  return (
    <Dialog title={restaurant.name} onClose={onClose}>
      <p className="muted small">{restaurant.cuisine} · open {restaurant.open_hours}. Only dishes that are safe for you.</p>
      {error && <p className="error">{error}</p>}
      {!dishes && !error && <p className="muted">Loading the menu…</p>}
      {dishes?.map((d) => <DishRow key={d.dish_id} dish={d} cart={cart} changeCart={changeCart} />)}
    </Dialog>
  )
}

export function DishRow({ dish: d, place, cart, changeCart }) {
  return (
    <div className="dish">
      <div>
        <h4><VegMark type={d.veg_type} /> {d.name}</h4>
        {place && <p className="muted small">{place} · {d.rating}★</p>}
        <p className="muted small"><strong>₹{d.price}</strong> · <Clock size={12} /> {d.eta_minutes} min · <Flame size={12} /> spice {d.spice_level}/5{d.allergens.length > 0 && ` · contains ${d.allergens.join(', ').replaceAll('_', ' ')}`}</p>
      </div>
      <AddButton dish={d} cart={cart} changeCart={changeCart} />
    </div>
  )
}

function AddButton({ dish, cart, changeCart }) {
  const quantity = cart?.items.find((i) => i.dish_id === dish.dish_id)?.quantity
  const set = (n) => changeCart({ dish_id: dish.dish_id, quantity: n, mode: 'set' })
  if (!quantity) return <button className="chip on" onClick={() => set(1)} aria-label={`Add ${dish.name}`}><Plus size={14} /> Add</button>
  return (
    <span className="stepper">
      <button onClick={() => set(quantity - 1)} aria-label={`One less ${dish.name}`}><Minus size={14} /></button>
      {quantity}
      <button onClick={() => set(quantity + 1)} aria-label={`One more ${dish.name}`}><Plus size={14} /></button>
    </span>
  )
}

export function VegMark({ type }) {
  return <span className={`mark ${type}`} role="img" aria-label={{ veg: 'Vegetarian', egg: 'Contains egg', nonveg: 'Non-vegetarian' }[type]} />
}
