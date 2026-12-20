import { useEffect, useRef, useState } from 'react'
import type { FormEvent } from 'react'
import './App.css'
import { AvatarStage, type VrmStatus } from './features/avatar/AvatarStage'
import type { AvatarGaze, AvatarMotion } from './features/avatar/VrmModel'
import type { LisaExpression } from './features/avatar/expressionMap'
import { createPlayback, startCapture } from './voice/audio'
import type { CaptureRuntime, PlaybackController } from './voice/audio'

type BackendHealth = {
  ok: boolean
  name: string
  service: string
  provider: string
  provider_configured: boolean
  text_model: string | null
  voice_provider: string
  voice_configured: boolean
  live_model: string | null
}

type ChatMessage = {
  id: number
  role: 'user' | 'assistant'
  text: string
  streaming?: boolean
}

type VoiceRuntime = {
  socket: WebSocket
  capture: CaptureRuntime
  playback: PlaybackController
  muted: boolean
  lastSentAt: number
}

const SESSION_TOKEN = String(import.meta.env.VITE_SESSION_TOKEN ?? 'change-me-dev-token')
const WS_URL = `ws://127.0.0.1:8000/ws/session?token=${encodeURIComponent(SESSION_TOKEN)}`

function inferExpression(text: string): LisaExpression {
  const t = text.toLowerCase()
  if (/[?]|\b(why|how|what|when|where|hmm|let me think)\b/.test(t)) return 'thinking'
  if (/\b(sorry|sad|unfortunate|miss you|can't|cannot|upset)\b/.test(t)) return 'sad'
  if (/\b(wow|surpris|whoa|really\?|amazing)\b/.test(t)) return 'surprised'
  if (/\b(great|happy|glad|awesome|nice|love|yay|good|thanks|thank you)\b/.test(t)) return 'happy'
  if (/\b(calm|relax|okay|alright|sure|peace|breathe)\b/.test(t)) return 'relaxed'
  return 'neutral'
}

function inferGesture(text: string): 'nod' | 'shake' | null {
  const t = text.toLowerCase()
  // Avoid treating "don't nod" / "no nodding" as an action request.
  if (/\b(no|not|never|don't|dont|stop)\s+(nod|nodding|nods|shake|shaking)\b/.test(t)) return null
  if (/\b(nod|nods|nodded|nodding|node)\b/.test(t)) return 'nod'
  if (/\b(shake|shakes|shaking|shook)\b.*\b(head|no)\b|\bno\b.*\b(shake|shakes|shaking|shook)\b/.test(t)) {
    return 'shake'
  }
  return null
}

function App() {
  const [health, setHealth] = useState<BackendHealth | null>(null)
  const [messages, setMessages] = useState<ChatMessage[]>([
    { id: 0, role: 'assistant', text: "Hi, I'm Lisa. What can I help you with?" },
  ])
  const [input, setInput] = useState('')
  const [busy, setBusy] = useState(false)
  const [voiceActive, setVoiceActive] = useState(false)
  const [muted, setMuted] = useState(false)
  const [latency, setLatency] = useState<number | null>(null)
  const [avatarStatus, setAvatarStatus] = useState<VrmStatus>('checking')
  const [reducedMotion, setReducedMotion] = useState(false)
  const [gaze, setGaze] = useState<AvatarGaze>(null)
  const [motion, setMotion] = useState<AvatarMotion>({
    expression: 'neutral',
    speaking: false,
    speechEnergy: 0,
  })
  const sessionId = useRef<string | null>(null)
  const nextMessageId = useRef(1)
  const voiceRef = useRef<VoiceRuntime | null>(null)
  const speechDecayTimer = useRef<number | null>(null)
  const speechLevelRaf = useRef<number | null>(null)
  const idleReturnTimer = useRef<number | null>(null)
  const gestureId = useRef(0)
  const assistantGestureFired = useRef(false)
  const assistantText = useRef('')

  useEffect(() => {
    fetch('http://127.0.0.1:8000/health')
      .then((res) => {
        if (!res.ok) throw new Error(`Backend returned ${res.status}`)
        return res.json() as Promise<BackendHealth>
      })
      .then(setHealth)
      .catch(() => setHealth(null))
  }, [])

  useEffect(() => {
    const mq = window.matchMedia('(prefers-reduced-motion: reduce)')
    const apply = () => setReducedMotion(mq.matches)
    apply()
    mq.addEventListener('change', apply)
    return () => mq.removeEventListener('change', apply)
  }, [])

  function addMessage(role: ChatMessage['role'], text: string) {
    const id = nextMessageId.current++
    setMessages((prev) => [...prev, { id, role, text }])
  }

  function applyTranscript(source: string, text: string | null, final: boolean) {
    if (!text) return
    const role: ChatMessage['role'] = source === 'user' ? 'user' : 'assistant'
    const id = nextMessageId.current++
    setMessages((prev) => {
      const last = prev[prev.length - 1]
      if (last?.role === role && last.streaming) {
        const merged = final ? text : last.text + text
        return [
          ...prev.slice(0, -1),
          { ...last, text: merged, streaming: !final },
        ]
      }
      return [...prev, { id, role, text, streaming: !final }]
    })
  }

  function finishAssistant() {
    setBusy(false)
    setMessages((prev) =>
      prev.map((message) =>
        message.streaming ? { ...message, streaming: false } : message,
      ),
    )
  }

  function addAssistantError(text: string) {
    addMessage('assistant', text)
    finishAssistant()
  }

  function pulseSpeech(energy = 0.7, holdMs = 180, hintText?: string) {
    const hinted = hintText ? inferExpression(hintText) : null
    setMotion((prev) => ({
      ...prev,
      expression:
        hinted && hinted !== 'neutral'
          ? hinted
          : prev.expression === 'thinking'
            ? 'speaking'
            : prev.expression,
      speaking: true,
      speechEnergy: energy,
    }))
    if (speechDecayTimer.current) window.clearTimeout(speechDecayTimer.current)
    speechDecayTimer.current = window.setTimeout(() => {
      setMotion((prev) => ({ ...prev, speaking: false, speechEnergy: 0 }))
    }, holdMs)
  }

  function startSpeechLevelMonitor() {
    if (speechLevelRaf.current !== null) return
    const tick = () => {
      const runtime = voiceRef.current
      if (!runtime) {
        speechLevelRaf.current = null
        return
      }
      const level = runtime.playback.getLevel()
      if (runtime.playback.isPlaying() || level > 0.01) {
        setMotion((prev) => ({
          ...prev,
          expression: prev.expression === 'thinking' ? 'speaking' : prev.expression,
          speaking: true,
          speechEnergy: level,
        }))
      } else {
        setMotion((prev) =>
          prev.speaking
            ? { ...prev, speaking: false, speechEnergy: 0, expression: 'relaxed' }
            : prev,
        )
      }
      speechLevelRaf.current = window.requestAnimationFrame(tick)
    }
    speechLevelRaf.current = window.requestAnimationFrame(tick)
  }

  function stopSpeechLevelMonitor() {
    if (speechLevelRaf.current !== null) {
      window.cancelAnimationFrame(speechLevelRaf.current)
      speechLevelRaf.current = null
    }
  }

  function triggerGesture(kind: 'nod' | 'shake') {
    gestureId.current += 1
    setMotion((prev) => ({ ...prev, gesture: { kind, id: gestureId.current } }))
  }

  function setThinking(gesture: 'nod' | 'shake' | null = null) {
    setMotion((prev) => ({
      expression: 'thinking',
      speaking: false,
      speechEnergy: 0,
      listening: prev.listening,
      gesture: prev.gesture ?? null,
    }))
    if (gesture) triggerGesture(gesture)
  }

  function setIdle(delayMs = 0, listening?: boolean) {
    if (idleReturnTimer.current) window.clearTimeout(idleReturnTimer.current)
    const apply = () =>
      setMotion((prev) => ({
        expression: 'neutral',
        speaking: false,
        speechEnergy: 0,
        listening: listening ?? prev.listening ?? false,
        gesture: prev.gesture ?? null,
      }))
    if (delayMs > 0) {
      idleReturnTimer.current = window.setTimeout(apply, delayMs)
    } else {
      apply()
    }
  }

  function settleAfterInterrupt() {
    if (speechDecayTimer.current) window.clearTimeout(speechDecayTimer.current)
    setMotion((prev) => ({
      ...prev,
      expression: 'relaxed',
      speaking: false,
      speechEnergy: 0,
    }))
    setIdle(650)
  }

  function handleVoiceMessage(event: MessageEvent) {
    const runtime = voiceRef.current

    if (event.data instanceof ArrayBuffer) {
      if (!runtime) return
      if (runtime.lastSentAt) {
        setLatency(Date.now() - runtime.lastSentAt)
        runtime.lastSentAt = 0
      }
      runtime.playback.enqueue(event.data)
      return
    }

    let payload: Record<string, unknown>
    try {
      payload = JSON.parse(String(event.data)) as Record<string, unknown>
    } catch {
      return
    }

    const type = String(payload.type ?? '')
    if (type === 'session.started') {
      setVoiceActive(true)
      setIdle()
      return
    }
    if (type === 'transcript') {
      const source = String(payload.source ?? 'model')
      const text =
        payload.text === null || payload.text === undefined ? null : String(payload.text)
      // In voice mode the analyser drives mouth motion; only pulse for text-only sessions.
      if (source === 'model' && text && !voiceRef.current) pulseSpeech(0.75, 220, text)
      if (source === 'model' && Boolean(payload.final) && text) {
        const hinted = inferExpression(text)
        setMotion({ expression: hinted, speaking: false, speechEnergy: 0 })
        setIdle(1400)
      }
      applyTranscript(source, text, Boolean(payload.final))
      return
    }
    if (type === 'interrupted') {
      runtime?.playback.flush()
      addMessage('assistant', '[interrupted]')
      settleAfterInterrupt()
      return
    }
    if (type === 'error') {
      addMessage('assistant', `Voice error: ${String(payload.error ?? 'Unknown error')}`)
      setMotion((prev) => ({ ...prev, expression: 'sad', speaking: false, speechEnergy: 0 }))
      setIdle(1400)
      return
    }
  }

  async function startVoice() {
    if (voiceRef.current) return
    try {
      const socket = new WebSocket(WS_URL)
      socket.binaryType = 'arraybuffer'
      const playback = createPlayback()
      const capture = await startCapture((pcm) => {
        const runtime = voiceRef.current
        if (!runtime || runtime.muted || runtime.socket.readyState !== WebSocket.OPEN) return
        runtime.lastSentAt = Date.now()
        runtime.socket.send(pcm)
      })

      voiceRef.current = {
        socket,
        capture,
        playback,
        muted: false,
        lastSentAt: 0,
      }

      socket.onopen = () => {
        socket.send(JSON.stringify({ type: 'session.start', v: 1 }))
      }
      socket.onmessage = handleVoiceMessage
      socket.onerror = () => {
        addMessage('assistant', 'Voice socket error.')
        setIdle()
      }
      socket.onclose = () => {
        voiceRef.current = null
        setVoiceActive(false)
        setMuted(false)
      }

      setVoiceActive(true)
      setMuted(false)
      setLatency(null)
      assistantText.current = ''
      assistantGestureFired.current = false
      setMotion({ expression: 'relaxed', speaking: false, speechEnergy: 0, listening: true })
      startSpeechLevelMonitor()
    } catch (error) {
      addMessage('assistant', `Microphone error: ${String(error)}`)
    }
  }

  async function stopVoice() {
    const runtime = voiceRef.current
    if (!runtime) return
    voiceRef.current = null

    if (runtime.socket.readyState === WebSocket.OPEN) {
      runtime.socket.send(JSON.stringify({ type: 'session.stop', v: 1 }))
    }
    runtime.socket.close()
    await runtime.capture.stop()
    await runtime.playback.close()
    stopSpeechLevelMonitor()

    setVoiceActive(false)
    setMuted(false)
    setLatency(null)
    setIdle(0, false)
  }

  function toggleMute() {
    const runtime = voiceRef.current
    if (!runtime) return
    const next = !runtime.muted
    runtime.muted = next
    if (runtime.socket.readyState === WebSocket.OPEN) {
      runtime.socket.send(JSON.stringify({ type: 'mic.state', v: 1, muted: next }))
    }
    setMuted(next)
    if (next) {
      setMotion((prev) => (prev.speaking ? prev : { ...prev, expression: 'neutral', speechEnergy: 0 }))
    } else {
      setMotion((prev) => (prev.speaking ? prev : { ...prev, expression: 'relaxed', speechEnergy: 0 }))
    }
  }

  function interruptVoice() {
    const runtime = voiceRef.current
    runtime?.playback.flush()
    if (runtime?.socket.readyState === WebSocket.OPEN) {
      runtime.socket.send(JSON.stringify({ type: 'interruption', v: 1 }))
    }
    settleAfterInterrupt()
  }

  useEffect(
    () => () => {
      if (speechDecayTimer.current) window.clearTimeout(speechDecayTimer.current)
      if (idleReturnTimer.current) window.clearTimeout(idleReturnTimer.current)
      stopSpeechLevelMonitor()
      void stopVoice()
    },
    [],
  )

  function sendMessage(event: FormEvent) {
    event.preventDefault()
    const text = input.trim()
    if (!text || busy) return

    const gesture = inferGesture(text)
    assistantGestureFired.current = Boolean(gesture)
    setInput('')
    setBusy(true)
    setThinking(gesture)
    setMessages((prev) => [
      ...prev,
      { id: nextMessageId.current++, role: 'user', text },
    ])

    const socket = new WebSocket(WS_URL)

    socket.onopen = () => {
      socket.send(
        JSON.stringify({ type: 'chat', text, session_id: sessionId.current }),
      )
    }

    socket.onmessage = (message) => {
      let payload: Record<string, unknown>
      try {
        payload = JSON.parse(String(message.data)) as Record<string, unknown>
      } catch {
        return
      }

      if (payload.type === 'assistant_start') {
        sessionId.current = String(payload.session_id ?? sessionId.current ?? '')
        assistantText.current = ''
        const id = nextMessageId.current++
        setMessages((prev) => [
          ...prev,
          { id, role: 'assistant', text: '', streaming: true },
        ])
        setMotion((prev) => ({ ...prev, expression: 'speaking', speaking: true }))
        return
      }

      if (payload.type === 'assistant_delta') {
        const delta = String(payload.text ?? '')
        assistantText.current += delta
        pulseSpeech(
          Math.min(1, 0.35 + delta.length / 40),
          180,
          assistantText.current,
        )
        const gesture = inferGesture(assistantText.current)
        if (gesture && !assistantGestureFired.current) {
          assistantGestureFired.current = true
          triggerGesture(gesture)
        }
        setMessages((prev) => {
          const last = prev[prev.length - 1]
          if (last?.role === 'assistant' && last.streaming) {
            return [...prev.slice(0, -1), { ...last, text: last.text + delta }]
          }
          return prev
        })
        return
      }

      if (payload.type === 'assistant_done') {
        finishAssistant()
        setMotion((prev) => ({ ...prev, speaking: false, speechEnergy: 0 }))
        setIdle(900)
        socket.close()
        return
      }

      if (payload.type === 'error') {
        addAssistantError(`Error: ${String(payload.error ?? 'Unknown error')}`)
        setIdle()
        socket.close()
      }
    }

    socket.onerror = () => {
      addAssistantError('Could not reach Lisa backend.')
      setIdle()
    }

    socket.onclose = () => {
      setBusy(false)
      setMotion((prev) => (prev.speaking ? { ...prev, speaking: false, speechEnergy: 0 } : prev))
    }
  }

  const status = health
    ? `${health.provider}${health.provider_configured ? ' ready' : ' needs API key'} · voice ${health.voice_configured ? 'ready' : 'needs key'}`
    : 'offline'

  return (
    <main className="shell">
      <div
        className="stage"
        onPointerMove={(e) => {
          const rect = (e.currentTarget as HTMLDivElement).getBoundingClientRect()
          const x = ((e.clientX - rect.left) / rect.width) * 2 - 1
          const y = ((e.clientY - rect.top) / rect.height) * 2 - 1
          setGaze({ x, y })
        }}
        onPointerLeave={() => setGaze(null)}
      >
        <AvatarStage
          onStatus={setAvatarStatus}
          motion={motion}
          reducedMotion={reducedMotion}
          gaze={gaze}
        />
      </div>

      <header className="topbar">
        <div className="brand">◉ Lisa</div>
        <div className="state">
          Desktop companion · Phase 6 · avatar {avatarStatus} · {status}
        </div>
      </header>

      <section className="panel" aria-label="Chat with Lisa">
        <div className="panel-heading">
          <h1>Talk to Lisa</h1>
          <span className={`status-dot ${health ? 'online' : ''}`} />
        </div>

        <div className="voice-bar">
          <button
            type="button"
            className={voiceActive ? 'danger' : ''}
            onClick={() => void (voiceActive ? stopVoice() : startVoice())}
          >
            {voiceActive ? 'Stop voice' : 'Start voice'}
          </button>
          <button type="button" onClick={toggleMute} disabled={!voiceActive}>
            {muted ? 'Unmute' : 'Mute'}
          </button>
          <button type="button" onClick={interruptVoice} disabled={!voiceActive}>
            Interrupt
          </button>
          <button
            type="button"
            aria-pressed={reducedMotion}
            onClick={() => setReducedMotion((v) => !v)}
            title="Reduce avatar motion"
          >
            {reducedMotion ? 'Motion: reduced' : 'Motion: full'}
          </button>
          {latency !== null ? <span className="latency">{latency} ms</span> : null}
        </div>

        <div className="messages" role="log" aria-live="polite">
          {messages.map((message) => (
            <div key={message.id} className={`message ${message.role}`}>
              <span className="message-label">
                {message.role === 'user' ? 'You' : 'Lisa'}
              </span>
              <p>{message.text || (message.streaming ? '…' : '')}</p>
            </div>
          ))}
        </div>

        <form className="composer" onSubmit={sendMessage}>
          <input
            value={input}
            onChange={(event) => setInput(event.target.value)}
            placeholder="Or type a message..."
            aria-label="Message"
            disabled={busy}
          />
          <button type="submit" disabled={busy || !input.trim()}>
            {busy ? '…' : 'Send'}
          </button>
        </form>
      </section>
    </main>
  )
}

export default App
