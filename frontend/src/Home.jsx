import { CircleHelp, LogOut, MapPin, MessageSquarePlus, Plug, ShoppingCart } from 'lucide-react'
import { useCallback, useEffect, useRef, useState } from 'react'
import { api, stream } from './api.js'
import Browse from './Browse.jsx'
import Chat from './Chat.jsx'
import { ConnectDialog, ProfileDialog } from './Dialogs.jsx'
import Guide, { guideSeen } from './Guide.jsx'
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
  // Remembered per account, so someone who orders by hand is not greeted again.
  const manualKey = `twiggy-order-myself:${profile.id}`
  const [manualAtStart] = useState(() => localStorage.getItem(manualKey) === 'yes')
  const [messages, setMessages] = useState([])
  const [cart, setCart] = useState(null)
  const [orders, setOrders] = useState([])
  const [trackedId, setTrackedId] = useState(null)
  const [view, setView] = useState('browse')
  const [tab, setTab] = useState('cart')
  const [busy, setBusy] = useState(false)
  const [welcome, setWelcome] = useState(null) // Genie's greeting, until the visitor answers it.
  const [dialog, setDialog] = useState(() => (guideSeen(profile.id) || !manualAtStart ? null : 'guide')) // guide, profile, address or connect
  const [panelOpen, setPanelOpen] = useState(false) // Only matters on phones.
  const [notice, setNotice] = useState('')
  const streams = useRef(new Map()) // Order id -> live status stream

  // By id, not "the last message": order news can arrive in the middle of a reply.
  const updateReply = (id, change) => setMessages((all) => all.map((m) => (m.id === id ? change(m) : m)))

  // Live order status, pushed by the server into the panel and the chat.
  const track = useCallback((order) => {
    setTrackedId(order.order_id)
    if (streams.current.has(order.order_id) || !ACTIVE.includes(order.status)) return
    const controller = new AbortController()
    streams.current.set(order.order_id, controller)
    let last = order.status
    stream('GET', `/orders/${order.order_id}/events`, null, (event) => {
      if (controller.signal.aborted) return
      setOrders((all) => all.map((o) => (o.order_id === event.order.order_id ? event.order : o)))
      if (event.order.status !== last && STATUS_NEWS[event.order.status]) {
        setMessages((all) => [...all, { role: 'news', content: `${event.order.restaurant_name} ${STATUS_NEWS[event.order.status]}` }])
      }
      last = event.order.status
    }, controller.signal).catch(() => {}).finally(() => streams.current.delete(order.order_id)) // A dropped stream is fine: the panel keeps the last status.
  }, [])

  useEffect(() => {
    api('GET', '/chat').then(async (history) => {
      setMessages(history)
      if (manualAtStart) return
      const hello = await api('POST', '/chat/welcome')
      const old = /^Good (morning|afternoon|evening)/.test(history.at(-1)?.content) ? history.slice(0, -1) : history
      setMessages([...old, { role: 'assistant', content: hello.text, dishes: hello.dishes }])
      setWelcome(hello)
    }).catch(() => {})
    api('GET', '/cart').then(setCart).catch(() => {})
    api('GET', '/orders').then((all) => {
      setOrders(all)
      all.filter((o) => ACTIVE.includes(o.status)).reverse().forEach(track)
    }).catch(() => {})
    const open = streams.current
    return () => {
      open.forEach((controller) => controller.abort())
      open.clear()
    }
  }, [track, manualAtStart])

  function onToolEnd({ name, ok, data }) {
    if (!ok) return
    if (name === 'add_to_cart' || name === 'view_cart') setCart(data)
    if (name === 'place_order' && data.order) {
      setCart((c) => ({ ...c, items: [], total: 0, restaurant_id: null, restaurant_name: null, eta_minutes: null }))
      setOrders((all) => [...data.orders, ...all])
      setTab('track')
      data.orders.toReversed().forEach(track)
    }
    if (name === 'cancel_order') {
      streams.current.get(data.order_id)?.abort()
      setOrders((all) => all.map((o) => (o.order_id === data.order_id ? data : o)))
    }
  }

  async function say(text, spoken = false, heard_as = '') {
    if (busy || !text.trim()) return
    setBusy(true)
    const id = crypto.randomUUID()
    setMessages((all) => [...all, { role: 'user', content: text }, { id, role: 'assistant', content: '', tools: [], live: true }])
    let reply = ''
    let preview
    try {
      await stream('POST', '/chat', { message: text, spoken, heard_as }, (event) => {
        if (event.type === 'text') {
          reply += event.delta
          // The preview card already shows this text's content.
          if (event.covered_by !== 'preview') updateReply(id, (m) => ({ ...m, content: m.content + event.delta }))
        } else if (event.type === 'tool_start') {
          updateReply(id, (m) => ({ ...m, tools: [...m.tools, event] }))
        } else if (event.type === 'tool_end') {
          onToolEnd(event)
          if (event.name === 'preview_order' && event.ok) preview = event.data
          updateReply(id, (m) => ({ ...m, tools: m.tools.map((t) => (t.id === event.id ? { ...t, ...event } : t)) }))
        } else if (event.type === 'ask') {
          updateReply(id, (m) => ({ ...m, options: event.options }))
        } else if (event.type === 'limit_warnings') {
          updateReply(id, (m) => ({ ...m, limitWarnings: event.warnings }))
        } else if (event.type === 'need_address') {
          setDialog('address')
        } else if (event.type === 'done') {
          updateReply(id, (m) => ({ ...m, live: false, awaiting: event.awaiting_confirmation }))
        }
      })
    } catch (error) {
      updateReply(id, (m) => ({ ...m, live: false, content: m.content || error.message || 'Connection lost. Please try again.' }))
    }
    updateReply(id, (m) => ({ ...m, live: false }))
    setBusy(false)
    return { reply, preview }
  }

  // Buttons in the cart and on dish cards skip the chat and call the API.
  async function changeCart(body) {
    setNotice('')
    try {
      setCart(await api('POST', '/cart/items', body))
    } catch (error) {
      setNotice(error.message)
    }
  }

  function saved(next) {
    onProfile(next)
    if (dialog === 'address') say('Preview my order') // Carry on with the order that needed it.
    setDialog(null)
    api('GET', '/cart').then(setCart)
  }

  async function cancelOrder(id) {
    setNotice('')
    try {
      onToolEnd({ name: 'cancel_order', ok: true, data: await api('POST', `/orders/${id}/cancel`) })
    } catch (error) {
      setNotice(error.message)
    }
  }

  function orderMyself() {
    localStorage.setItem(manualKey, 'yes')
    setWelcome(null)
    if (welcome) setView('browse')
    if (!guideSeen(profile.id)) setDialog('guide')
  }

  async function newChat() {
    await api('DELETE', '/chat').catch(() => {})
    setMessages([])
    setView('chat')
  }

  const count = cart?.items.reduce((n, i) => n + i.quantity, 0) || 0

  return (
    <div className="app">
      <header>
        <h1><img src="/icon.svg" alt="" /> <span>Twiggy Genie</span></h1>
        <button className="profile-pills" onClick={() => setDialog('profile')} title="Edit your profile">
          <span><MapPin size={12} /> {profile.city}</span>
          <span className="green">{DIETS[profile.diet]}</span>
          {profile.allergens.map((a) => <span key={a} className="green">No {allergenName(a).toLowerCase()}</span>)}
          {profile.budget && <span>₹{profile.budget} budget</span>}
        </button>
        <nav>
          <button onClick={() => setDialog('guide')} aria-label="Help"><CircleHelp size={16} /> <span>Help</span></button>
          <button className="not-phone" onClick={() => setDialog('connect')}><Plug size={16} /> <span>Connect</span></button>
          <button onClick={newChat} disabled={busy}><MessageSquarePlus size={16} /> <span>New chat</span></button>
          <button onClick={onLogOut} aria-label="Log out"><LogOut size={16} /></button>
          <button className="phone-only" onClick={() => setPanelOpen(!panelOpen)} aria-label="Cart and orders"><ShoppingCart size={16} /> {count}</button>
        </nav>
      </header>
      <Chat messages={messages} busy={busy} say={say} cart={cart} changeCart={changeCart} hasOrders={orders.length > 0} view={view} setView={setView} notice={notice} welcome={welcome} onManual={orderMyself} onWelcomed={() => { localStorage.removeItem(manualKey); setWelcome(null) }}>
        <Browse profile={profile} cart={cart} changeCart={changeCart} onEditProfile={() => setDialog('profile')} />
      </Chat>
      <SidePanel
        open={panelOpen} onClose={() => setPanelOpen(false)} tab={tab} setTab={setTab} count={count} notice={notice} busy={busy}
        cart={cart} changeCart={changeCart} orders={orders} tracked={orders.find((o) => o.order_id === trackedId)} track={track} cancelOrder={cancelOrder}
        say={(text) => { setPanelOpen(false); setView('chat'); say(text) }} address={profile.address} onEditProfile={() => setDialog('profile')}
      />
      {dialog === 'guide' && <Guide userId={profile.id} onClose={() => setDialog(null)} />}
      {(dialog === 'profile' || dialog === 'address') && <ProfileDialog profile={profile} addressOnly={dialog === 'address'} onClose={() => setDialog(null)} onSaved={saved} />}
      {dialog === 'connect' && <ConnectDialog onClose={() => setDialog(null)} />}
    </div>
  )
}
