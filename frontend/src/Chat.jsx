import { ArrowUp, Bell, ChevronRight, Clock, Flame, Mic, Plus, ShieldAlert, Terminal, Volume2, VolumeX } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'

// Bonus: suggestions change with the time of day.
function suggestions(hasOrders) {
  const hour = new Date().getHours()
  const byTime =
    hour < 11 ? ['South Indian breakfast under ₹250', 'Something light, not spicy']
    : hour < 16 ? ['A filling lunch under ₹300', 'Healthy lunch in 30 minutes']
    : hour < 19 ? ['Street food for a snack', 'Something sweet under ₹200']
    : ['A spicy dinner under ₹300', 'A comforting dinner, not spicy']
  return [...(hasOrders ? ['Order my usual'] : []), ...byTime, 'Kuch spicy, ₹300 ke andar']
}

export default function Chat({ messages, busy, say, onAdd, hasOrders }) {
  const [text, setText] = useState('')
  const [speak, setSpeak] = useState(false)
  const end = useRef(null)
  const last = messages.at(-1)

  useEffect(() => {
    end.current?.scrollIntoView({ block: 'end' })
  }, [messages])

  async function send(message) {
    setText('')
    window.speechSynthesis?.cancel()
    const reply = await say(message)
    if (speak && reply) readAloud(reply)
  }

  return (
    <main className="chat">
      <div className="messages" aria-live="polite">
        <div className="column">
          {messages.length === 0 && (
            <section className="welcome">
              <h2>What are you in the mood for?</h2>
              <p className="muted">Try “order something spicy under ₹300 that arrives in 30 minutes”. I'll always show you a preview before ordering.</p>
            </section>
          )}
          {messages.map((m, i) => <Message key={i} message={m} isLast={m === last} send={send} onAdd={onAdd} />)}
          <div ref={end} />
        </div>
      </div>
      <form className="composer column" onSubmit={(e) => { e.preventDefault(); if (!busy) send(text) }}>
        {!busy && !last?.awaiting && !last?.options?.length && (
          <div className="chips">{suggestions(hasOrders).map((s) => <button type="button" key={s} className="chip" onClick={() => send(s)}>{s}</button>)}</div>
        )}
        <div className="inputbar">
          <input aria-label="Message Genie" placeholder="Ask Genie to order, swap or track something…" maxLength={1000} value={text} onChange={(e) => setText(e.target.value)} />
          <VoiceButton onText={send} disabled={busy} />
          {'speechSynthesis' in window && (
            <button type="button" className="icon" aria-pressed={speak} aria-label="Read replies aloud" title="Read replies aloud" onClick={() => { window.speechSynthesis.cancel(); setSpeak(!speak) }}>{speak ? <Volume2 size={18} /> : <VolumeX size={18} />}</button>
          )}
          <button className="send" disabled={busy || !text.trim()} aria-label="Send"><ArrowUp size={18} /></button>
        </div>
      </form>
    </main>
  )
}

// ---------- Voice ----------

function readAloud(text) {
  const speech = new SpeechSynthesisUtterance(text.replaceAll('*', '').replaceAll('⚠️', '').replace(/₹\s?(\d+)/g, '$1 rupees'))
  speech.lang = 'en-IN'
  window.speechSynthesis.speak(speech)
}

function VoiceButton({ onText, disabled }) {
  const [listening, setListening] = useState(false)
  const recognition = useRef(null)
  const Recognition = window.SpeechRecognition || window.webkitSpeechRecognition
  if (!Recognition) return null // Firefox has no speech input.

  function toggle() {
    if (listening) return recognition.current.stop()
    const r = new Recognition()
    r.lang = 'en-IN'
    r.onresult = (event) => onText(event.results[0][0].transcript)
    r.onend = () => setListening(false)
    recognition.current = r
    setListening(true)
    r.start()
  }

  return <button type="button" className={`icon ${listening ? 'listening' : ''}`} onClick={toggle} disabled={disabled} aria-pressed={listening} aria-label="Speak your order" title="Speak your order"><Mic size={18} /></button>
}

// ---------- Messages ----------

function Message({ message, isLast, send, onAdd }) {
  if (message.role === 'user') return <p className="bubble">{message.content}</p>
  if (message.role === 'news') return <p className="news"><Bell size={14} /> {message.content}</p>
  const preview = message.tools?.findLast((t) => t.name === 'preview_order' && t.ok)?.data
  return (
    <article className="reply">
      {message.tools?.length > 0 && <Trace tools={message.tools} />}
      <Text text={message.content} />
      {message.live && !message.content && <p className="muted thinking">Genie is thinking…</p>}
      {!preview && <Dishes message={message} onAdd={onAdd} />}
      {preview && <Preview preview={preview} active={isLast && message.awaiting} send={send} />}
      {!preview && isLast && message.awaiting && (
        <div className="chips"><button className="primary" onClick={() => send('yes')}>Yes, place it</button><button className="secondary" onClick={() => send('no, wait')}>No, wait</button></div>
      )}
      {isLast && message.options?.length > 0 && <div className="chips">{message.options.map((o) => <button key={o} className="chip on" onClick={() => send(o)}>{o}</button>)}</div>}
    </article>
  )
}

// Just enough Markdown for Genie: bold and bullet points. React escapes the rest.
function Text({ text }) {
  const bold = (line) => line.split(/\*\*(.+?)\*\*/).map((part, i) => (i % 2 ? <strong key={i}>{part}</strong> : part))
  return text.split('\n').filter((line) => line.trim()).map((line, i) => {
    const bullet = line.match(/^\s*[-*•]\s+(.*)/)
    return bullet ? <p key={i} className="bullet">{bold(bullet[1])}</p> : <p key={i}>{bold(line)}</p>
  })
}

function Trace({ tools }) {
  const blocked = tools.filter((t) => t.ok === false).length
  const args = (a) => Object.entries(a).filter(([, v]) => v !== false && v?.length !== 0).map(([k, v]) => `${k}: ${v}`).join(', ')
  return (
    <details className="trace" open={blocked > 0}>
      <summary><Terminal size={14} /> {tools.length} tool {tools.length === 1 ? 'call' : 'calls'}{blocked > 0 && <span className="red"> · {blocked} refused</span>}<ChevronRight size={14} className="arrow" /></summary>
      {tools.map((t) => (
        <div key={t.id} className={t.ok === false ? 'refused' : ''}>
          <code><b>{t.name}</b> {args(t.args)}</code>
          <code className={t.ok === false ? 'red' : 'ok'}>{t.ok === undefined ? 'running…' : t.ok ? `ok · ${t.ms} ms` : 'refused'}</code>
          {t.error && <p><ShieldAlert size={14} /> {t.error}</p>}
        </div>
      ))}
    </details>
  )
}

export function VegMark({ type }) {
  return <span className={`mark ${type}`} role="img" aria-label={{ veg: 'Vegetarian', egg: 'Contains egg', nonveg: 'Non-vegetarian' }[type]} />
}

// Cards only for dishes Genie actually mentions, so cards and words always agree.
function Dishes({ message, onAdd }) {
  const text = message.content.toLowerCase()
  const found = (message.tools || []).filter((t) => t.name === 'search_restaurants' && t.ok).flatMap((t) => t.data.restaurants)
  const cards = new Map()
  for (const r of found) {
    if (!text.includes(r.name.toLowerCase())) continue
    for (const d of r.matching_dishes) if (text.includes(d.name.toLowerCase())) cards.set(d.dish_id, { r, d })
  }
  return [...cards.values()].slice(0, 5).map(({ r, d }) => (
    <div key={d.dish_id} className="dish card">
      <div>
        <h3><VegMark type={d.veg_type} /> {d.name}</h3>
        <p className="muted small">{r.name} · {d.rating}★</p>
        <p className="muted small"><Clock size={13} /> {d.eta_minutes} min <Flame size={13} /> spice {d.spice_level}/5 · {d.allergens.length ? `contains ${d.allergens.join(', ').replaceAll('_', ' ')}` : 'no listed allergens'}</p>
      </div>
      <div className="right"><strong>₹{d.price}</strong><button className="chip on" onClick={() => onAdd(d.dish_id)}><Plus size={14} /> Add</button></div>
    </div>
  ))
}

function Preview({ preview, active, send }) {
  const [left, setLeft] = useState(() => new Date(preview.expires_at) - Date.now())
  useEffect(() => {
    if (!active) return
    const timer = setInterval(() => setLeft(new Date(preview.expires_at) - Date.now()), 1000)
    return () => clearInterval(timer)
  }, [active, preview])
  const seconds = Math.max(0, Math.floor(left / 1000))
  const { cart } = preview
  return (
    <section className={`preview card ${preview.warnings.length ? 'warn' : ''}`}>
      <h3>Your order from {cart.restaurant_name}</h3>
      {cart.items.map((i) => <p key={i.dish_id} className="line"><span>{i.quantity} × {i.name}</span><span>₹{i.line_total}</span></p>)}
      <p className="line total"><span>Total</span><span>₹{cart.total}</span></p>
      <p className="muted small">About {cart.eta_minutes} minutes, to {preview.delivery_address}</p>
      {preview.warnings.map((w) => <p key={w} className="warning">⚠️ {w} I'll ask you once more after this.</p>)}
      {active && (
        <div className="chips">
          <button className="primary" onClick={() => send('yes')}>Yes, place order</button>
          <button className="secondary" onClick={() => send('no, I want to change something')}>Change something</button>
          <code className="muted">{seconds ? `valid for ${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, '0')}` : 'expired, a yes shows a new one'}</code>
        </div>
      )}
    </section>
  )
}
