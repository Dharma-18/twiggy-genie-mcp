import { Dialog } from './Dialogs.jsx'

const STATES = {
  speaking: ['Genie is speaking', 'Tap Genie to cut in.'],
  replying: ['One moment', 'Genie is checking the kitchen…'],
  heard: ['I heard this', 'Tap the text below if a word is wrong.'],
  answer: ['Genie is listening', 'Just say what you feel like.'],
  working: ['Got it', 'Writing down what you said…'],
  waiting: ['Genie is resting', 'Say “Hey Genie”, or tap Genie.'],
}

export function Avatar({ state = 'answer' }) {
  return <span className={`avatar ${state}`} aria-hidden="true"><img src="/icon.svg" alt="" /></span>
}

// Genie as a waiter: always shows whether it is listening, thinking or speaking.
export function WaiterBar({ state, problem, onTap, onManual }) {
  const [title, hint] = STATES[state]
  return (
    <section className="waiter">
      <button type="button" className="plain" onClick={onTap} aria-label="Speak to Genie now"><Avatar state={state} /></button>
      <div role="status"><strong>{title}</strong><p className="muted small">{problem || hint}</p></div>
      <button type="button" className="secondary" onClick={onManual}>I'll order myself</button>
    </section>
  )
}

// The first thing a visitor sees.
export function WelcomeDialog({ welcome, onTalk, onManual }) {
  return (
    <Dialog title="Genie, your waiter" onClose={onManual}>
      <div className="greeting">
        <Avatar state="speaking" />
        <p>{welcome.text}</p>
      </div>
      <div className="line">
        <button className="secondary" onClick={onManual}>I'll order myself</button>
        <button className="primary" onClick={onTalk}>Talk to Genie</button>
      </div>
      <p className="muted small">Talking uses your microphone while this page is open. What you say becomes text through your browser's speech service and Groq.</p>
    </Dialog>
  )
}
