import { useEffect, useRef, useState } from 'react'
import type { FormEvent } from 'react'
import './App.css'

type BackendHealth = {
  ok: boolean
  name: string
  service: string
  provider: string
  provider_configured: boolean
  text_model: string | null
}

type ChatMessage = {
  id: number
  role: 'user' | 'assistant'
  text: string
  streaming?: boolean
}

const SESSION_TOKEN = String(import.meta.env.VITE_SESSION_TOKEN ?? 'change-me-dev-token')

function App() {
  const [health, setHealth] = useState<BackendHealth | null>(null)
  const [messages, setMessages] = useState<ChatMessage[]>([
    { id: 0, role: 'assistant', text: "Hi, I'm Lisa. What can I help you with?" },
  ])
  const [input, setInput] = useState('')
  const [busy, setBusy] = useState(false)
  const sessionId = useRef<string | null>(null)
  const nextMessageId = useRef(1)

  useEffect(() => {
    fetch('http://127.0.0.1:8000/health')
      .then((res) => {
        if (!res.ok) throw new Error(`Backend returned ${res.status}`)
        return res.json() as Promise<BackendHealth>
      })
      .then(setHealth)
      .catch(() => setHealth(null))
  }, [])

  function finishAssistant() {
    setBusy(false)
    setMessages((prev) =>
      prev.map((message) =>
        message.streaming ? { ...message, streaming: false } : message,
      ),
    )
  }

  function addAssistantError(text: string) {
    setMessages((prev) => [
      ...prev,
      { id: nextMessageId.current++, role: 'assistant', text },
    ])
    finishAssistant()
  }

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

    const socket = new WebSocket(
      `ws://127.0.0.1:8000/ws/session?token=${encodeURIComponent(SESSION_TOKEN)}`,
    )

    socket.onopen = () => {
      socket.send(
        JSON.stringify({ type: 'chat', text, session_id: sessionId.current }),
      )
    }

    socket.onmessage = (event) => {
      let payload: Record<string, unknown>
      try {
        payload = JSON.parse(String(event.data)) as Record<string, unknown>
      } catch {
        return
      }

      if (payload.type === 'assistant_start') {
        sessionId.current = String(payload.session_id ?? sessionId.current ?? '')
        setMessages((prev) => [
          ...prev,
          { id: nextMessageId.current++, role: 'assistant', text: '', streaming: true },
        ])
        return
      }

      if (payload.type === 'assistant_delta') {
        const delta = String(payload.text ?? '')
        setMessages((prev) => {
          const last = prev[prev.length - 1]
          if (last?.role === 'assistant' && last.streaming) {
            return [
              ...prev.slice(0, -1),
              { ...last, text: last.text + delta },
            ]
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
    ? `${health.provider}${health.provider_configured ? ' ready' : ' needs API key'}`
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
        <div className="state">Desktop companion · Phase 2 · {status}</div>
      </header>

      <section className="panel" aria-label="Chat with Lisa">
        <div className="panel-heading">
          <h1>Chat with Lisa</h1>
          <span className={`status-dot ${health ? 'online' : ''}`} />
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
            placeholder="Talk to Lisa..."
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
