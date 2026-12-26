import { ListChecks, MapPin, MessageCircle, Mic, ShoppingCart } from 'lucide-react'
import { useState } from 'react'
import { Dialog } from './Dialogs.jsx'

const STEPS = [
  { Icon: MapPin, title: 'Food near you', text: 'Open restaurants in your city, nearest first. Dishes that break your diet or allergies are hidden. Tap Add to put one in your cart.' },
  { Icon: MessageCircle, title: 'Or just ask Genie', text: 'Type what you feel like and Genie finds it and fills your cart.', example: 'Something spicy under ₹300 in 30 minutes' },
  { Icon: Mic, title: 'Talk to your waiter', text: 'Talk to Genie starts a spoken conversation, from choosing food to placing the order. Or tap the mic to say just one thing.', example: 'I had a long day. What do you suggest?' },
  { Icon: ShoppingCart, title: 'Nothing is ordered without your yes', text: 'Genie always shows the dishes, total and address first. You can mix restaurants in one cart. Above ₹2,000 or your own budget, it asks twice.' },
  { Icon: ListChecks, title: 'Follow your order', text: 'Orders shows each step live. You can cancel until the restaurant starts preparing, and order the same again with one tap.' },
]

const key = (userId) => `twiggy-guide-seen:${userId}`
export const guideSeen = (userId) => localStorage.getItem(key(userId)) === 'yes'

// Shown once to new users. The Help button opens it again.
export default function Guide({ userId, onClose }) {
  const [step, setStep] = useState(0)
  const { Icon, title, text, example } = STEPS[step]
  const isLast = step === STEPS.length - 1

  function finish() {
    localStorage.setItem(key(userId), 'yes')
    onClose()
  }

  return (
    <Dialog title={title} onClose={finish}>
      <div className="guide" aria-live="polite">
        <span className="tile"><Icon size={26} /></span>
        <p>{text}</p>
        {example && <p className="bubble">{example}</p>}
      </div>
      <p className="dots" role="img" aria-label={`Step ${step + 1} of ${STEPS.length}`}>{STEPS.map((s, i) => <i key={s.title} className={i === step ? 'on' : ''} />)}</p>
      <div className="line">
        {step > 0 ? <button className="secondary" onClick={() => setStep(step - 1)}>Back</button> : <button className="secondary" onClick={finish}>Skip</button>}
        <button className="primary" onClick={() => (isLast ? finish() : setStep(step + 1))}>{isLast ? 'Start ordering' : 'Next'}</button>
      </div>
    </Dialog>
  )
}
