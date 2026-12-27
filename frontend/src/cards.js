// Finds the dishes a reply talks about, so they can be shown as cards.

const BULLET = /^\s*(?:[-*•]|\d+[.)])\s+/
const plain = (text) => text.toLowerCase().replaceAll('*', '').replaceAll(',', '').replace(/\s+/g, ' ')
const baseName = (dish) => plain(dish.name.replace(/ \(.*/, '')) // Without "(Large)".
const shortName = (restaurant) => plain(restaurant.replace(/ \d+$/, '')) // Genie says "Masala Junction", not "Masala Junction 18".

// Every dish the tools have returned in this chat, newest first.
export function dishesSeen(messages) {
  const seen = []
  for (const m of messages.toReversed()) {
    for (const t of (m.tools || []).filter((x) => x.ok && x.data)) {
      const restaurants = t.name === 'search_restaurants' ? t.data.restaurants : t.name === 'get_menu' ? [{ ...t.data.restaurant, matching_dishes: t.data.dishes }] : []
      for (const r of restaurants) for (const dish of r.matching_dishes) if (dish.can_order) seen.push({ dish, restaurant: r.name })
    }
    seen.push(...(m.dishes || []))
  }
  return seen
}

export function dishesIn(text, seen, limit = 6) {
  let rest = plain(text)
  const whole = rest
  const cards = new Map()
  // Longest first, so "Mysore Masala Dosa" is not also taken for "Masala Dosa".
  const names = [...new Set(seen.map((s) => baseName(s.dish)))].sort((a, b) => b.length - a.length)
  for (const name of names) {
    if (!rest.includes(name)) continue
    rest = rest.replaceAll(name, '|')
    const options = seen.filter((s) => baseName(s.dish) === name).map((s) => ({
      ...s, score: 2 * whole.includes(shortName(s.restaurant)) + 2 * new RegExp(`₹ ?${s.dish.price}(?!\\d)`).test(whole) + whole.includes(plain(s.dish.name)),
    }))
    const best = Math.max(...options.map((o) => o.score))
    // The same dish from two restaurants gets two cards only if the reply names both.
    const named = options.filter((o) => o.score >= 4).sort((x, y) => y.score - x.score)
    const chosen = best >= 4 ? named.filter((o, i) => named.findIndex((x) => x.restaurant === o.restaurant) === i) : [options.find((o) => o.score === best)]
    for (const o of chosen) cards.set(o.dish.dish_id, { ...o, at: whole.indexOf(name) })
  }
  return [...cards.values()].sort((a, b) => a.at - b.at).slice(0, limit)
}

// Drops list lines that a card already shows.
export function withoutCarded(text, cards) {
  return text.split('\n').filter((line) => !(BULLET.test(line) && cards.some((c) => plain(line).includes(baseName(c.dish))))).join('\n')
}
