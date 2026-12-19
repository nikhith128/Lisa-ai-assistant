import { useEffect, useRef, useState } from 'react'
import type { FormEvent } from 'react'
import './App.css'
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
  const sessionId = useRef<string | null>(null)
  const nextMessageId = useRef(1)
  const voiceRef = useRef<VoiceRuntime | null>(null)

  useEffect(() => {
    fetch('http://127.0.0.1:8000/health')
      .then((res) => {
        if (!res.ok) throw new Error(`Backend returned ${res.status}`)
        return res.json() as Promise<BackendHealth>
      })
      .then(setHealth)
      .catch(() => setHealth(null))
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
      return
    }
    if (type === 'transcript') {
      applyTranscript(
        String(payload.source ?? 'model'),
        payload.text === null || payload.text === undefined
          ? null
          : String(payload.text),
        Boolean(payload.final),
      )
      return
    }
    if (type === 'interrupted') {
      runtime?.playback.flush()
      addMessage('assistant', '[interrupted]')
      return
    }
    if (type === 'error') {
      addMessage('assistant', `Voice error: ${String(payload.error ?? 'Unknown error')}`)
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
      socket.onerror = () => addMessage('assistant', 'Voice socket error.')
      socket.onclose = () => {
        voiceRef.current = null
        setVoiceActive(false)
        setMuted(false)
      }

      setVoiceActive(true)
      setMuted(false)
      setLatency(null)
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

    setVoiceActive(false)
    setMuted(false)
    setLatency(null)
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
  }

  function interruptVoice() {
    const runtime = voiceRef.current
    runtime?.playback.flush()
    if (runtime?.socket.readyState === WebSocket.OPEN) {
      runtime.socket.send(JSON.stringify({ type: 'interruption', v: 1 }))
    }
  }

  useEffect(
    () => () => {
      void stopVoice()
    },
    [],
  )

  function sendMessage(event: FormEvent) {
    event.preventDefault()
    const text = input.trim()
    if (!text || busy) return

    setInput('')
    setBusy(true)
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
        const id = nextMessageId.current++
        setMessages((prev) => [
          ...prev,
          { id, role: 'assistant', text: '', streaming: true },
        ])
        return
      }

      if (payload.type === 'assistant_delta') {
        const delta = String(payload.text ?? '')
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
        socket.close()
        return
      }

      if (payload.type === 'error') {
        addAssistantError(`Error: ${String(payload.error ?? 'Unknown error')}`)
        socket.close()
      }
    }

    socket.onerror = () => {
      addAssistantError('Could not reach Lisa backend.')
    }

    socket.onclose = () => setBusy(false)
  }

  const status = health
    ? `${health.provider}${health.provider_configured ? ' ready' : ' needs API key'} · voice ${health.voice_configured ? 'ready' : 'needs key'}`
    : 'offline'

  return (
    <main className="shell">
      <div className="stage" aria-hidden="true">
        <div className="halo" />
        <div className="avatar-placeholder">
          <span>LISA</span>
        </div>
        <div className="projection" />
      </div>

      <header className="topbar">
        <div className="brand">◉ Lisa</div>
        <div className="state">Desktop companion · Phase 3 · {status}</div>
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
