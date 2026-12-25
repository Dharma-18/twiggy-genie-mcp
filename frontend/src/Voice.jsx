import { LoaderCircle, Mic, Square } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { api } from './api.js'

const QUIET_MS = 1400 // This much silence after speech means the user is done.
const WAIT_MS = 7000 // Give up if nobody speaks.
const MAX_MS = 25000

// ---------- Speech in ----------

// Records until the user stops talking, then our server turns it into text.
export function VoiceButton({ onStart, onText, onProblem }) {
  const [state, setState] = useState('idle') // idle, listening, working
  const stop = useRef(null)
  useEffect(() => () => stop.current?.(false), [])
  if (!navigator.mediaDevices || !window.MediaRecorder) return null

  async function start() {
    onStart() // Stops Genie's voice at once, so the user can always cut in.
    setState('listening')
    let mic
    try {
      mic = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true } })
    } catch {
      setState('idle')
      return onProblem('Please allow the microphone for this site, then try again.')
    }
    const recorder = new MediaRecorder(mic)
    const pieces = []
    const heard = watchVolume(mic, () => stop.current?.(true))
    let use = true
    stop.current = (keep) => {
      use = keep
      if (recorder.state !== 'inactive') recorder.stop()
    }
    recorder.ondataavailable = (event) => pieces.push(event.data)
    recorder.onstop = async () => {
      stop.current = null
      mic.getTracks().forEach((track) => track.stop())
      const spoke = heard.end()
      if (!use) return
      if (!spoke) {
        setState('idle')
        return onProblem("I didn't hear anything. Tap the mic and speak close to it.")
      }
      setState('working')
      try {
        const { text } = await api('POST', '/transcribe', new Blob(pieces, { type: recorder.mimeType }))
        if (text) onText(text)
        else onProblem("I couldn't make that out. Please try again or type it.")
      } catch (error) {
        onProblem(error.message)
      }
      setState('idle')
    }
    recorder.start()
  }

  const label = { idle: 'Speak your order', listening: 'Stop listening', working: 'Writing down what you said' }[state]
  return (
    <button type="button" className={`icon ${state === 'listening' ? 'listening' : ''}`} aria-label={label} title={label} disabled={state === 'working'} onClick={() => (state === 'listening' ? stop.current?.(true) : start())}>
      {state === 'idle' ? <Mic size={18} /> : state === 'listening' ? <Square size={18} fill="currentColor" /> : <LoaderCircle size={18} className="spin" />}
    </button>
  )
}

// Calls onDone after speech followed by silence. Adapts to the room's own noise.
function watchVolume(mic, onDone) {
  const audio = new AudioContext()
  const meter = audio.createAnalyser()
  audio.createMediaStreamSource(mic).connect(meter)
  const samples = new Float32Array(meter.fftSize)
  const began = Date.now()
  let noise = 0.01
  let loud = 0
  let lastLoud = 0
  const timer = setInterval(() => {
    meter.getFloatTimeDomainData(samples)
    const volume = Math.sqrt(samples.reduce((sum, s) => sum + s * s, 0) / samples.length)
    if (volume > Math.max(0.012, noise * 2.5)) {
      loud += 1
      lastLoud = Date.now()
    } else noise = noise * 0.9 + volume * 0.1
    const now = Date.now()
    const spoke = loud >= 3 // A single click or tap is not speech.
    if ((spoke && now - lastLoud > QUIET_MS) || (!spoke && now - began > WAIT_MS) || now - began > MAX_MS) onDone()
  }, 80)
  return {
    end() {
      clearInterval(timer)
      audio.close()
      return loud >= 3
    },
  }
}

// ---------- Speech out ----------

// Say the point, not the whole message. The details are on the screen.
export function shortSpeech({ reply, preview }) {
  if (preview) {
    const { items, total, eta_minutes } = preview.cart
    const names = items.slice(0, 3).map((i) => `${i.quantity} ${i.name.replace(/ \(.*/, '')}`).join(', ')
    const more = items.length > 3 ? ` and ${items.length - 3} more` : ''
    return `${names}${more}. ${total} rupees, about ${eta_minutes} minutes. Shall I order it?`
  }
  const plain = reply.replace(/\*|⚠️/g, '').replace(/₹\s?([\d,]+)/g, '$1 rupees')
  const sentences = plain.split(/\n+|(?<=[.!?])\s+/).map((s) => s.replace(/^\s*[-•]\s*/, '').trim()).filter(Boolean)
  let short = sentences.shift() || ''
  while (sentences.length && short.length + sentences[0].length < 160) short += `${/[.!?:]$/.test(short) ? '' : '.'} ${sentences.shift()}`
  return short
}

export function speak(text, onChange) {
  const speech = new SpeechSynthesisUtterance(text)
  speech.lang = 'en-IN'
  speech.rate = 1.1
  speech.onstart = () => onChange(true)
  speech.onend = speech.onerror = () => onChange(false)
  window.speechSynthesis.cancel()
  window.speechSynthesis.speak(speech)
}

export const stopSpeaking = () => window.speechSynthesis?.cancel()
