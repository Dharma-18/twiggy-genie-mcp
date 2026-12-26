import { Ear, LoaderCircle, Mic, Square } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { api } from './api.js'

const QUIET_MS = 1400 // This much silence after speech means the user is done.
const WAIT_MS = 7000 // Give up if nobody speaks.
const MAX_MS = 25000
const TICK_MS = 80
const MIN_LOUD = 3 // Ticks. A single click or tap is not speech.

// The browser removes echo and steady noise. voiceIsolation is stronger, where it exists.
const openMic = () => navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true, voiceIsolation: true } })

// Measures loudness between 120 and 4000 Hz, where voices are, so fans and rumble count less.
function voiceMeter(mic) {
  const audio = new AudioContext()
  const low = new BiquadFilterNode(audio, { type: 'highpass', frequency: 120 })
  const high = new BiquadFilterNode(audio, { type: 'lowpass', frequency: 4000 })
  const meter = audio.createAnalyser()
  audio.createMediaStreamSource(mic).connect(low).connect(high).connect(meter)
  const samples = new Float32Array(meter.fftSize)
  let noise = 0.01
  return {
    // Louder than the room's own noise, which it learns as it goes.
    hearsVoice(atLeast) {
      meter.getFloatTimeDomainData(samples)
      const volume = Math.sqrt(samples.reduce((sum, s) => sum + s * s, 0) / samples.length)
      if (volume > Math.max(atLeast, noise * 2.5)) return true
      noise = noise * 0.9 + volume * 0.1
      return false
    },
    beep() {
      const tone = new OscillatorNode(audio, { frequency: 880 })
      tone.connect(new GainNode(audio, { gain: 0.08 })).connect(audio.destination)
      tone.start()
      tone.stop(audio.currentTime + 0.12)
    },
    close: () => audio.close(),
  }
}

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
      mic = await openMic()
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

// Calls onDone after speech followed by silence.
function watchVolume(mic, onDone) {
  const meter = voiceMeter(mic)
  const began = Date.now()
  let loud = 0
  let lastLoud = 0
  const timer = setInterval(() => {
    const now = Date.now()
    if (meter.hearsVoice(0.012)) {
      loud += 1
      lastLoud = now
    }
    const spoke = loud >= MIN_LOUD
    if ((spoke && now - lastLoud > QUIET_MS) || (!spoke && now - began > WAIT_MS) || now - began > MAX_MS) onDone()
  }, TICK_MS)
  return {
    end() {
      clearInterval(timer)
      meter.close()
      return loud >= MIN_LOUD
    },
  }
}

// ---------- Hands-free: "Hey Genie" ----------
// The browser's free recogniser listens for the name. Only what follows goes to
// Whisper, which is more accurate but allows few recordings a day.

const Recognition = window.SpeechRecognition || window.webkitSpeechRecognition
// Phones cannot record and recognise at the same time, so they keep the mic button only.
export const canHandsFree = Boolean(Recognition && window.MediaRecorder && navigator.mediaDevices) && !/Android|iPhone|iPad/.test(navigator.userAgent)
const ANSWER_MS = 12000 // After Genie replies, you can answer this long without the name.
const NAME = /(?:\b(?:hey|hi|hello|ok|okay)\W+(?:genie|jeanie|jeannie|jini|jinni|gini|ginny|jenny)|\bgenie)\b[\s,.!?]*/i
const GOODBYE = /^(?:stop|bye|goodbye|that'?s all|no,? thanks|no,? thank you|thanks|thank you)\W*$/i

// "Hey Genie, a dosa please" gives "a dosa please". Null if the name was not said.
export function afterName(text) {
  const found = text.match(NAME)
  return found && text.slice(found.index + found[0].length).trim()
}

// status is off, waiting (for the name), answer (just speak), working or replying.
export function useHandsFree({ paused, onText, onProblem }) {
  const [status, setStatus] = useState('off')
  const latest = useRef({})
  const session = useRef(null)
  useEffect(() => {
    latest.current = { paused, onText, onProblem }
  })
  useEffect(() => () => session.current?.end(), [])

  async function toggle() {
    if (session.current) return session.current.end()
    try {
      const mic = await openMic()
      session.current = startSession(mic, latest, setStatus, () => { session.current = null })
    } catch {
      onProblem('Please allow the microphone for this site, then try again.')
    }
  }

  return { on: status !== 'off', status, toggle, listenNow: () => session.current?.answer() }
}

function startSession(mic, latest, setStatus, onEnd) {
  const meter = voiceMeter(mic)
  let recorder, loud, firstLoud, lastLoud, clipBegan
  let talking = false // In a conversation: no name needed.
  let answerUntil = 0
  let heard = '' // What the free recogniser heard since the last clip,
  let heardFrom = null // starting at this one of its results.
  let named = false
  let namedAt = 0
  let previous = null // The last clip, in case the name is recognised a moment late.
  let resumeAt = 0 // Set while paused.
  let working = false
  let ended = false

  // The recorder always runs, so the words right after the name are never cut off.
  function newClip() {
    const pieces = []
    const current = new MediaRecorder(mic)
    current.ondataavailable = (event) => pieces.push(event.data)
    current.start()
    recorder = { finish: () => new Promise((resolve) => { current.onstop = () => resolve(new Blob(pieces, { type: current.mimeType })); current.stop() }) }
    loud = 0
    clipBegan = Date.now()
  }
  function takeClip() {
    const clip = recorder.finish()
    newClip()
    return clip
  }

  const ears = new Recognition()
  ears.lang = 'en-IN'
  ears.continuous = true
  ears.interimResults = true
  ears.onresult = (event) => {
    if (latest.current.paused) return
    heardFrom ??= event.resultIndex
    heard = [...event.results].slice(heardFrom).map((r) => r[0].transcript).join(' ')
    if (talking || named || afterName(heard) === null) return
    named = true
    namedAt = Date.now()
    if (previous && Date.now() - previous.at < 3000) understand(previous.clip) // The sentence was already over.
  }
  ears.onerror = (event) => {
    if (!['no-speech', 'aborted'].includes(event.error)) end('This browser cannot listen for “Hey Genie”. Please use the mic button.')
  }
  ears.onend = () => { heardFrom = null; setTimeout(listen, 300) } // It stops by itself every minute or so.
  function listen() {
    if (ended || latest.current.paused) return
    try { ears.start() } catch { /* Already listening. */ }
  }

  function forget() {
    heard = ''
    heardFrom = null
  }
  function answer() {
    talking = true
    named = false
    previous = null
    forget()
    answerUntil = Date.now() + ANSWER_MS
    setStatus('answer')
    meter.beep()
  }
  function wait() {
    talking = named = false
    previous = null
    forget()
    setStatus('waiting')
  }

  async function understand(clip) {
    const wasNamed = named
    const guess = wasNamed ? afterName(heard) || '' : heard
    named = false
    previous = null
    // Only the name so far: now listen for the order. Speech that began after it is the order.
    if (wasNamed && !guess && firstLoud <= namedAt) return answer()
    working = true
    setStatus('working')
    let text = guess
    try {
      const { text: better } = await api('POST', '/transcribe', await clip)
      text = (wasNamed && afterName(better)) || better || guess
    } catch { /* Whisper's daily limit may be used up: keep what the browser heard. */ }
    working = false
    forget()
    if (ended) return
    if (GOODBYE.test(text)) return wait()
    if (!text) return talking ? answer() : wait()
    talking = true // Genie's reply opens the next turn.
    setStatus('replying')
    latest.current.onText(text)
  }

  const timer = setInterval(() => {
    const { paused } = latest.current
    if (paused || working) { // Genie is thinking or speaking, and must not hear herself.
      if (paused && !resumeAt) ears.abort()
      if (paused) resumeAt = Date.now() + 600 // A short gap before Genie starts to speak is not your turn.
      return
    }
    const now = Date.now()
    if (now < resumeAt) return
    if (resumeAt) {
      resumeAt = 0
      takeClip()
      listen()
      if (talking) answer()
    }
    // Stricter than the mic button, so quiet talk across the room is ignored.
    if (meter.hearsVoice(0.018)) {
      if (!loud) firstLoud = now
      loud += 1
      lastLoud = now
    }
    if (loud >= MIN_LOUD && now - lastLoud > QUIET_MS) {
      const clip = takeClip()
      if (talking || named) understand(clip)
      else {
        previous = { clip, at: now }
        forget()
      }
    } else if (now - clipBegan > (loud >= MIN_LOUD ? MAX_MS : 4000)) {
      takeClip()
    }
    if (named && loud < MIN_LOUD && now - namedAt > QUIET_MS) answer()
    if (talking && loud < MIN_LOUD && now > answerUntil && !working) wait()
  }, TICK_MS)

  function end(problem) {
    if (ended) return
    ended = true
    clearInterval(timer)
    document.removeEventListener('visibilitychange', onHide)
    ears.abort()
    recorder.finish()
    mic.getTracks().forEach((track) => track.stop())
    meter.close()
    setStatus('off')
    onEnd()
    if (problem) latest.current.onProblem(problem)
  }
  const onHide = () => document.hidden && end('Hands-free turned off because you left the page.')
  document.addEventListener('visibilitychange', onHide)

  newClip()
  wait()
  listen()
  return { end: () => end(), answer }
}

export function HandsFreeButton({ handsFree }) {
  return (
    <button type="button" className={`icon ${handsFree.on ? 'listening' : ''}`} aria-pressed={handsFree.on} aria-label="Hands-free: say Hey Genie" title="Hands-free: say Hey Genie" onClick={handsFree.toggle}><Ear size={18} /></button>
  )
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
  const done = () => { clearTimeout(limit); onChange(false) }
  const limit = setTimeout(done, 20000) // Some browsers forget to say when they finish.
  speech.onstart = () => onChange(true)
  speech.onend = speech.onerror = done
  window.speechSynthesis.cancel()
  window.speechSynthesis.speak(speech)
}

export const stopSpeaking = () => window.speechSynthesis?.cancel()
