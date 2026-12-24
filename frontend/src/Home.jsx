import { LogOut, MessageSquarePlus, Plug, ShoppingCart } from 'lucide-react'
import { useCallback, useEffect, useRef, useState } from 'react'
import { api, stream } from './api.js'
import Chat from './Chat.jsx'
import { ConnectDialog, ProfileDialog } from './Dialogs.jsx'
import { allergenName, DIETS } from './profile.js'
import SidePanel from './SidePanel.jsx'

const STATUS_NEWS = {
  ACCEPTED: 'accepted your order',
  PREPARING: 'is preparing your food',
  OUT_FOR_DELIVERY: 'has sent your order out for delivery',
  DELIVERED: 'order delivered. Enjoy your meal!',
}
const ACTIVE = ['PLACED', 'ACCEPTED', 'PREPARING', 'OUT_FOR_DELIVERY']

export default function Home({ profile, onProfile, onLogOut }) {
  const [messages, setMessages] = useState([])
  const [cart, setCart] = useState(null)
  const [orders, setOrders] = useState([])
  const [tracked, setTracked] = useState(null)
  const [tab, setTab] = useState('cart')
  const [busy, setBusy] = useState(false)
  const [dialog, setDialog] = useState(null)
  const [panelOpen, setPanelOpen] = useState(false) // Only matters on phones.
  const [notice, setNotice] = useState('')
  const tracking = useRef(null)

  const updateLast = (change) => setMessages((all) => [...all.slice(0, -1), change(all.at(-1))])

  // Live order status, pushed by the server into the panel and the chat.
  const track = useCallback((order) => {
    tracking.current?.abort()
    const controller = new AbortController()
    tracking.current = controller
    setTracked(order)
    let last = order.status
    stream('GET', `/orders/${order.order_id}/events`, null, (event) => {
      if (controller.signal.aborted) return
      setTracked(event.order)
      setOrders((all) => all.map((o) => (o.order_id === event.order.order_id ? event.order : o)))
      if (event.order.status !== last && STATUS_NEWS[event.order.status]) {
        setMessages((all) => [...all, { role: 'news', content: `${event.order.restaurant_name} ${STATUS_NEWS[event.order.status]}` }])
      }
      last = event.order.status
    }, controller.signal).catch(() => {}) // A dropped stream is fine: the panel keeps the last status.
  }, [])

  useEffect(() => {
    api('GET', '/chat').then(setMessages).catch(() => {})
    api('GET', '/cart').then(setCart).catch(() => {})
    api('GET', '/orders').then((all) => {
      setOrders(all)
      if (all[0] && ACTIVE.includes(all[0].status)) track(all[0])
    }).catch(() => {})
    return () => tracking.current?.abort()
  }, [track])

  function onToolEnd({ name, ok, data }) {
    if (!ok) return
    if (name === 'add_to_cart' || name === 'view_cart') setCart(data)
    if (name === 'place_order' && data.order) {
      setCart((c) => ({ ...c, items: [], total: 0, restaurant_id: null, restaurant_name: null, eta_minutes: null }))
      setOrders((all) => [data.order, ...all])
      setTab('track')
      track(data.order)
    }
    if (name === 'cancel_order') {
      tracking.current?.abort()
      setTracked(data)
      setOrders((all) => all.map((o) => (o.order_id === data.order_id ? data : o)))
    }
  }

  async function say(text) {
    if (busy || !text.trim()) return
    setBusy(true)
    setMessages((all) => [...all, { role: 'user', content: text }, { role: 'assistant', content: '', tools: [], live: true }])
    let reply = ''
    try {
      await stream('POST', '/chat', { message: text }, (event) => {
        if (event.type === 'text') {
          reply += event.delta
          // The preview card already shows this text's content.
          if (event.covered_by !== 'preview') updateLast((m) => ({ ...m, content: m.content + event.delta }))
        } else if (event.type === 'tool_start') {
          updateLast((m) => ({ ...m, tools: [...m.tools, event] }))
        } else if (event.type === 'tool_end') {
          onToolEnd(event)
          updateLast((m) => ({ ...m, tools: m.tools.map((t) => (t.id === event.id ? { ...t, ...event } : t)) }))
        } else if (event.type === 'ask') {
          updateLast((m) => ({ ...m, options: event.options }))
        } else if (event.type === 'done') {
          updateLast((m) => ({ ...m, live: false, awaiting: event.awaiting_confirmation }))
        }
      })
    } catch (error) {
      updateLast((m) => ({ ...m, live: false, content: m.content || error.message || 'Connection lost. Please try again.' }))
    }
    updateLast((m) => ({ ...m, live: false }))
    setBusy(false)
    return reply
  }

  // Buttons in the cart and on dish cards skip the chat and call the API.
  async function changeCart(body) {
    setNotice('')
    try {
      setCart(await api('POST', '/cart/items', body))
    } catch (error) {
      if (error.code === 'DIFFERENT_RESTAURANT' && window.confirm(`Your cart has items from ${cart?.restaurant_name}. Replace them?`)) {
        return changeCart({ ...body, replace_cart: true })
      }
      setNotice(error.message)
    }
  }

  async function cancelOrder(id) {
    setNotice('')
    try {
      onToolEnd({ name: 'cancel_order', ok: true, data: await api('POST', `/orders/${id}/cancel`) })
    } catch (error) {
      setNotice(error.message)
    }
  }

  async function newChat() {
    await api('DELETE', '/chat').catch(() => {})
    setMessages([])
  }

  const count = cart?.items.reduce((n, i) => n + i.quantity, 0) || 0

  return (
    <div className="app">
      <header>
        <h1><img src="/icon.svg" alt="" /> <span>Twiggy Genie</span></h1>
        <button className="profile-pills" onClick={() => setDialog('profile')} aria-label="Edit your profile">
          <span>{profile.city}</span>
          <span className="green">{DIETS[profile.diet]}</span>
          {profile.allergens.map((a) => <span key={a} className="green">No {allergenName(a).toLowerCase()}</span>)}
          <span>{profile.budget ? `₹${profile.budget} budget` : 'No budget'}</span>
        </button>
        <nav>
          <button onClick={() => setDialog('connect')}><Plug size={16} /> <span>Connect</span></button>
          <button onClick={newChat} disabled={busy}><MessageSquarePlus size={16} /> <span>New chat</span></button>
          <button onClick={onLogOut} aria-label="Log out"><LogOut size={16} /></button>
          <button className="phone-only" onClick={() => setPanelOpen(!panelOpen)} aria-label="Cart and orders"><ShoppingCart size={16} /> {count}</button>
        </nav>
      </header>
      <Chat messages={messages} busy={busy} say={say} onAdd={(dish_id) => changeCart({ dish_id })} hasOrders={orders.length > 0} />
      <SidePanel
        open={panelOpen} onClose={() => setPanelOpen(false)} tab={tab} setTab={setTab} count={count} notice={notice} busy={busy}
        cart={cart} changeCart={changeCart} orders={orders} tracked={tracked} track={track} cancelOrder={cancelOrder}
        say={(text) => { setPanelOpen(false); say(text) }}
      />
      {dialog === 'profile' && <ProfileDialog profile={profile} onClose={() => setDialog(null)} onSaved={(p) => { onProfile(p); setDialog(null); api('GET', '/cart').then(setCart) }} />}
      {dialog === 'connect' && <ConnectDialog onClose={() => setDialog(null)} />}
    </div>
  )
}
