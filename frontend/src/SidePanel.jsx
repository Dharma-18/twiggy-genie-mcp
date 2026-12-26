import { Check, Minus, Plus, Trash2, X } from 'lucide-react'

const STEPS = ['PLACED', 'ACCEPTED', 'PREPARING', 'OUT_FOR_DELIVERY', 'DELIVERED']
const label = (status) => status.replaceAll('_', ' ').toLowerCase()
const time = (iso) => new Date(iso).toLocaleTimeString('en-IN', { hour: 'numeric', minute: '2-digit' })

export default function SidePanel({ open, onClose, tab, setTab, count, notice, ...rest }) {
  return (
    <aside className={open ? 'open' : ''}>
      <button className="phone-only icon" onClick={onClose} aria-label="Close"><X size={18} /></button>
      <div className="tabs">
        <button className={tab === 'cart' ? 'on' : ''} onClick={() => setTab('cart')}>Live cart ({count})</button>
        <button className={tab === 'track' ? 'on' : ''} onClick={() => setTab('track')}>Orders</button>
      </div>
      {notice && <p className="error" role="alert">{notice}</p>}
      {tab === 'cart' ? <Cart {...rest} /> : <Orders {...rest} />}
    </aside>
  )
}

function Cart({ cart, changeCart, say, busy, address, onEditProfile }) {
  if (!cart?.items.length) return <p className="muted center-text empty">Your cart is empty. Pick something, or ask Genie.</p>
  const set = (item, quantity) => changeCart({ dish_id: item.dish_id, quantity, mode: 'set' })
  return (
    <>
      <div className="card tinted">
        <strong>Arrives in about {cart.eta_minutes} minutes</strong>
        <p className="muted small">{address ? `To ${address}` : 'No address yet'} <button className="link" onClick={onEditProfile}>{address ? 'Change' : 'Add address'}</button></p>
      </div>
      {cart.items.map((i) => (
        <div key={i.dish_id} className="cart-item">
          <div className="line"><strong>{i.name}</strong><strong>₹{i.line_total}</strong></div>
          <div className="line">
            <span className="muted small">{i.restaurant_name}<br />₹{i.unit_price} each</span>
            <span className="stepper">
              <button onClick={() => set(i, i.quantity - 1)} aria-label={`One less ${i.name}`}><Minus size={14} /></button>
              {i.quantity}
              <button onClick={() => set(i, i.quantity + 1)} aria-label={`One more ${i.name}`}><Plus size={14} /></button>
              <button onClick={() => set(i, 0)} aria-label={`Remove ${i.name}`}><Trash2 size={14} /></button>
            </span>
          </div>
        </div>
      ))}
      <p className="line total"><span>Total</span><span>₹{cart.total}</span></p>
      <p className="muted small">No extra fees. Payment is simulated.</p>
      {cart.problems.map((p) => <p key={p} className="error">{p.split(': ').at(-1)}</p>)}
      <button className="primary wide" disabled={busy || cart.problems.length > 0} onClick={() => say('Preview my order')}>Preview order</button>
    </>
  )
}

function Orders({ orders, tracked, track, cancelOrder, say, busy }) {
  if (!orders.length) return <p className="muted center-text empty">No orders yet.</p>
  const shown = tracked || orders[0]
  return (
    <>
      <Tracker order={shown} cancelOrder={cancelOrder} />
      <h3>Your orders</h3>
      {orders.map((o) => (
        <div key={o.order_id} className="card past">
          <button className="plain" onClick={() => track(o)}>
            <strong>{o.restaurant_name}</strong>
            <span className="muted small">{o.items.map((i) => `${i.quantity} × ${i.name}`).join(', ')}</span>
            <span className="muted small">₹{o.total} · {label(o.status)}</span>
          </button>
          <button className="chip on" disabled={busy} onClick={() => say(`Order this again: ${o.items.map((i) => `${i.quantity} ${i.name}`).join(', ')} from ${o.restaurant_name}`)}>Reorder</button>
        </div>
      ))}
    </>
  )
}

function Tracker({ order, cancelOrder }) {
  const at = Object.fromEntries(order.history.map((e) => [e.status, e.at]))
  const cancelled = order.status === 'CANCELLED'
  const steps = cancelled ? order.history.map((e) => e.status) : STEPS
  return (
    <section className="card tinted">
      <strong>{order.restaurant_name}</strong>
      <p className="muted small">₹{order.total}, to {order.delivery_address}</p>
      <ol className="timeline">
        {steps.map((s) => (
          <li key={s} className={`${at[s] ? 'done' : ''} ${s === order.status ? 'now' : ''} ${s === 'CANCELLED' ? 'cancelled' : ''}`}>
            <i>{at[s] && (s === 'CANCELLED' ? <X size={12} /> : <Check size={12} />)}</i>
            <span>{label(s)}</span>
            <time className="muted small">{at[s] ? time(at[s]) : ''}</time>
          </li>
        ))}
      </ol>
      {order.can_cancel && <button className="danger wide" onClick={() => cancelOrder(order.order_id)}>Cancel order</button>}
    </section>
  )
}
