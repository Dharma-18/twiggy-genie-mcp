import { ArrowUp, Bell, ChevronRight, Mic, ShieldAlert, Terminal, Volume2, VolumeX } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { DishRow } from './Browse.jsx'
import { canTalk, sayOneMoment, withoutIds, shortSpeech, speak, stopSpeaking, useConversation, VoiceButton } from './Voice.jsx'
import { WaiterBar, WelcomeDialog } from './Waiter.jsx'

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

const CORRECT_MS = 2500 // Time to fix a misheard word before it is sent.

export default function Chat({ messages, busy, say, cart, changeCart, hasOrders, view, setView, notice, welcome, onWelcomed, onManual, children }) {
  const [text, setText] = useState('')
  const [spoken, setSpoken] = useState(false) // The text came from the mic and will send itself.
  const [problem, setProblem] = useState('')
  const [readAloud, setReadAloud] = useState(false)
  const [speaking, setSpeaking] = useState(false)
  const end = useRef(null)
  const greeted = useRef(false)
  const otherReading = useRef('')
  const input = useRef(null)
  const newest = messages.at(-1)
  const last = messages.findLast((m) => m.role !== 'news') // News must not hide the Yes button of a preview.
  const waiter = useConversation({
    paused: busy || speaking || spoken,
    onText: (heard, other) => { setProblem(''); setText(heard); otherReading.current = other; setSpoken(true) },
    onProblem: setProblem,
  })

  useEffect(() => {
    if (view === 'chat') end.current?.scrollIntoView({ block: 'end' })
  }, [messages, view])

  useEffect(() => stopSpeaking, []) // Quiet after logging out.

  // Genie speaks first. Browsers allow sound once the visitor has clicked something, such as Log in.
  useEffect(() => {
    if (!welcome || !canTalk || !navigator.userActivation?.hasBeenActive) return
    greeted.current = true
    speak(welcome.text, setSpeaking)
  }, [welcome])

  // Read out news about the order, unless a conversation is going on.
  useEffect(() => {
    if (newest?.role === 'news' && ['answer', 'waiting'].includes(waiter.status) && !speaking) speak(newest.content, setSpeaking)
  }, [newest]) // eslint-disable-line react-hooks/exhaustive-deps

  function talk() {
    if (!greeted.current) speak(welcome?.text || "I'm Genie. What would you like to eat?", setSpeaking) // No sound was allowed before this click.
    greeted.current = true
    waiter.start()
    onWelcomed()
    setView('chat')
  }

  function orderMyself() {
    stopSpeaking()
    setSpeaking(false)
    waiter.stop()
    onManual()
  }

  async function send(message) {
    setText('')
    setSpoken(false)
    setProblem('')
    stopSpeaking()
    setView('chat')
    if (waiter.on) sayOneMoment()
    const answer = await say(message, waiter.on, spoken ? otherReading.current : '')
    otherReading.current = ''
    if ((readAloud || waiter.on) && answer?.reply) speak(shortSpeech(answer), setSpeaking)
  }

  // Spoken text waits a moment for corrections, and for Genie to finish the last request.
  useEffect(() => {
    if (!spoken || busy) return
    const timer = setTimeout(() => send(text), CORRECT_MS)
    return () => clearTimeout(timer)
  }) // Runs after every render, so send() is never an old copy.

  function edit() {
    setSpoken(false)
    input.current.focus()
  }

  return (
    <main className="chat">
      {welcome && canTalk && <WelcomeDialog welcome={welcome} onTalk={talk} onManual={orderMyself} />}
      <div className="view-tabs">
        <div className="tabs">
          <button className={view === 'browse' ? 'on' : ''} onClick={() => setView('browse')}>Food</button>
          <button className={view === 'chat' ? 'on' : ''} onClick={() => setView('chat')}>Chat</button>
        </div>
        {canTalk && !waiter.on && <button className="primary talk" onClick={talk}><Mic size={16} /> Talk to Genie</button>}
      </div>
      <div className="messages">
        {notice && <p className="error phone-only notice" role="alert">{notice}</p>}
        {view === 'browse' ? children : (
          <div className="column" aria-live="polite">
            {messages.length === 0 && (
              <section className="welcome">
                <h2>What are you in the mood for?</h2>
                <p className="muted">Try “order something spicy under ₹300 that arrives in 30 minutes”. I'll always show you a preview before ordering.</p>
              </section>
            )}
            {messages.map((m, i) => <Message key={i} message={m} isLast={m === last} send={send} cart={cart} changeCart={changeCart} />)}
            <div ref={end} />
          </div>
        )}
      </div>
      <form className="composer column" onSubmit={(e) => { e.preventDefault(); if (!busy && text.trim()) send(text) }}>
        {waiter.on ? (
          <WaiterBar
            state={spoken && !busy ? 'heard' : busy ? 'replying' : speaking ? 'speaking' : waiter.status === 'replying' ? 'answer' : waiter.status} problem={problem}
            onTap={() => { stopSpeaking(); setSpeaking(false); setSpoken(false); waiter.listenNow() }} onManual={orderMyself}
          />
        ) : spoken ? (
          <p className="voice-note" role="status"><span>I heard this. {busy ? "I'll send it when Genie is done." : 'Sending in a moment…'}</span> <button type="button" className="chip" onClick={edit}>Correct it</button></p>
        ) : speaking ? (
          <p className="voice-note" role="status"><span>Genie is speaking. Tap the mic to cut in.</span> <button type="button" className="chip" onClick={stopSpeaking}>Stop</button></p>
        ) : problem ? <p className="voice-note red" role="alert">{problem}</p>
        : !busy && !(view === 'chat' && (last?.awaiting || last?.options?.length)) && (
          <div className="chips">{suggestions(hasOrders).map((s) => <button type="button" key={s} className="chip" onClick={() => send(s)}>{s}</button>)}</div>
        )}
        <div className="inputbar">
          <input ref={input} name="message" aria-label="Message Genie" placeholder="Ask Genie to order, swap or track something…" maxLength={1000} value={text} onFocus={() => setSpoken(false)} onChange={(e) => { setText(e.target.value); setSpoken(false) }} />
          {!waiter.on && (
            <VoiceButton
              onStart={() => { stopSpeaking(); setProblem(''); setSpoken(false); input.current.blur() }}
              onText={(heard) => { setText(heard); setSpoken(true) }} onProblem={setProblem}
            />
          )}
          {!waiter.on && 'speechSynthesis' in window && (
            <button type="button" className="icon" aria-pressed={readAloud} aria-label="Read replies aloud" title="Read replies aloud" onClick={() => { stopSpeaking(); setReadAloud(!readAloud) }}>{readAloud ? <Volume2 size={18} /> : <VolumeX size={18} />}</button>
          )}
          <button className="send" disabled={busy || !text.trim()} aria-label="Send"><ArrowUp size={18} /></button>
        </div>
      </form>
    </main>
  )
}

// ---------- Messages ----------

function Message({ message, isLast, send, cart, changeCart }) {
  if (message.role === 'user') return <p className="bubble">{message.content}</p>
  if (message.role === 'news') return <p className="news"><Bell size={14} /> {message.content}</p>
  const preview = message.tools?.findLast((t) => t.name === 'preview_order' && t.ok)?.data
  return (
    <article className="reply">
      {message.tools?.length > 0 && <Trace tools={message.tools} />}
      <Text text={message.content} />
      {message.live && !message.content && <p className="muted thinking">Genie is thinking…</p>}
      {message.dishes?.map(({ dish, restaurant, why }) => <div key={dish.dish_id} className="card"><span className="why">{why}</span><DishRow dish={dish} place={restaurant} cart={cart} changeCart={changeCart} /></div>)}
      {!preview && <Dishes message={message} cart={cart} changeCart={changeCart} />}
      {preview && <Preview preview={preview} limitWarnings={message.limitWarnings || []} active={isLast && message.awaiting} send={send} />}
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
  return withoutIds(text).split('\n').filter((line) => line.trim()).map((line, i) => {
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

// Cards only for dishes Genie actually mentions, so cards and words always agree.
function Dishes({ message, cart, changeCart }) {
  const text = message.content.toLowerCase()
  const found = (message.tools || []).filter((t) => t.name === 'search_restaurants' && t.ok).flatMap((t) => t.data.restaurants)
  const cards = new Map()
  for (const r of found) {
    if (!text.includes(r.name.toLowerCase())) continue
    for (const d of r.matching_dishes) if (text.includes(d.name.toLowerCase())) cards.set(d.dish_id, { r, d })
  }
  return [...cards.values()].slice(0, 5).map(({ r, d }) => (
    <div key={d.dish_id} className="card"><DishRow dish={d} place={r.name} cart={cart} changeCart={changeCart} /></div>
  ))
}

function Preview({ preview, limitWarnings, active, send }) {
  const [left, setLeft] = useState(() => new Date(preview.expires_at) - Date.now())
  useEffect(() => {
    if (!active) return
    const timer = setInterval(() => setLeft(new Date(preview.expires_at) - Date.now()), 1000)
    return () => clearInterval(timer)
  }, [active, preview])
  const seconds = Math.max(0, Math.floor(left / 1000))
  const { cart } = preview
  const mixed = new Set(cart.items.map((i) => i.restaurant_id)).size > 1
  return (
    <section className={`preview card ${preview.warnings.length || limitWarnings.length ? 'warn' : ''}`}>
      <h3>Your order from {cart.restaurant_name}</h3>
      {cart.items.map((i) => <p key={i.dish_id} className="line"><span>{i.quantity} × {i.name}{mixed && <small className="muted"> from {i.restaurant_name}</small>}</span><span>₹{i.line_total}</span></p>)}
      <p className="line total"><span>Total</span><span>₹{cart.total}</span></p>
      <p className="muted small">About {cart.eta_minutes} minutes, to {preview.delivery_address}</p>
      {mixed && <p className="muted small">Each restaurant delivers separately, so this becomes {new Set(cart.items.map((i) => i.restaurant_id)).size} orders.</p>}
      {preview.warnings.map((w) => <p key={w} className="warning">⚠️ {w} I'll ask you once more after this.</p>)}
      {limitWarnings.map((w) => <p key={w} className="warning">⚠️ {w}</p>)}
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
