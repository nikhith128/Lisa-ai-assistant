import { useEffect, useRef, useState } from 'react'
import type { FormEvent } from 'react'
import './App.css'
import { AvatarStage, type VrmStatus } from './features/avatar/AvatarStage'
import type { AvatarGaze, AvatarGestureKind, AvatarMotion } from './features/avatar/VrmModel'
import type { LisaExpression } from './features/avatar/expressionMap'
import { useEmotionAwareness } from './features/emotion/useEmotionAwareness'
import { CompanionDrawer } from './components/CompanionDrawer'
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
  cleanedUp: boolean
}

const SESSION_TOKEN = String(import.meta.env.VITE_SESSION_TOKEN ?? 'change-me-dev-token')
const WS_URL = `ws://127.0.0.1:8000/ws/session?token=${encodeURIComponent(SESSION_TOKEN)}`
const SESSION_STORAGE_KEY = 'lisa.sessionId'

function inferExpression(text: string): LisaExpression {
  const t = text.toLowerCase()
  // Check explicit smile/emotion words BEFORE question marks so "can you smile?" smiles!
  if (
    /\b(smile|smiling|grin|laugh|hehe|haha|lol|happy|glad|great|awesome|nice|love|cute|sweet|yay|good|thanks|thank you|excited|wonderful|fun|cheer|delight|pleasure|joy|welcome|hello!|hi!)\b/.test(
      t,
    )
  ) {
    return 'happy'
  }
  if (/\b(wow|surpris|whoa|omg|amazing|no way|shock|unbelievable)\b|\breally\?/.test(t)) {
    return 'surprised'
  }
  if (/\b(angry|mad|annoy|frustrat|furious|hate)\b/.test(t)) return 'angry'
  if (
    /\b(sorry|sad|unfortunate|miss you|can't|cannot|upset|cry|lonely|tired|hurt|depress)\b/.test(
      t,
    )
  ) {
    return 'sad'
  }
  if (/\b(calm|relax|okay|alright|sure|peace|breathe|gentle|rest|chill|fine)\b/.test(t)) {
    return 'relaxed'
  }
  if (/[?]|\b(why|how|what|when|where|hmm|let me think|wonder|think)\b/.test(t)) {
    return 'thinking'
  }
  return 'neutral'
}

/** Detect direct user requests to show a facial expression (e.g. "smile", "look surprised"). */
function inferCommandExpression(text: string): LisaExpression | null {
  const t = text.toLowerCase()
  if (/\b(don't|dont|not|never|stop)\s+(smile|smiling|laugh|grin|cry|frown)\b/.test(t)) return null
  if (/\b(smile|grin|laugh|be happy|look happy|cheer up)\b/.test(t)) return 'happy'
  if (/\b(look sad|be sad|frown|pout)\b/.test(t)) return 'sad'
  if (/\b(look angry|be angry|mad face)\b/.test(t)) return 'angry'
  if (/\b(look surprised|be surprised|act shocked|wow face)\b/.test(t)) return 'surprised'
  if (/\b(relax|calm down|chill)\b/.test(t)) return 'relaxed'
  if (/\b(think|hmm|ponder)\b/.test(t)) return 'thinking'
  return null
}

function inferGesture(text: string): AvatarGestureKind | null {
  const t = text.toLowerCase()
  // Avoid treating "don't nod" / "no nodding" as an action request.
  if (
    /\b(no|not|never|don't|dont|stop)\s+(nod|nodding|nods|shake|shaking|wave|waving|shrug|shrugging)\b/.test(
      t,
    )
  ) {
    return null
  }
  if (/\b(wave|waving|waves|bye|goodbye|see you)\b/.test(t)) return 'wave'
  if (/\b(shrug|shrugs|shrugging|i don't know|idk|not sure)\b/.test(t)) return 'shrug'
  if (/\b(nod|nods|nodded|nodding)\b/.test(t)) return 'nod'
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
  const [voiceStatus, setVoiceStatus] = useState<string>('idle')
  const [micLevel, setMicLevel] = useState(0)
  const [muted, setMuted] = useState(false)
  const [latency, setLatency] = useState<number | null>(null)
  const [avatarStatus, setAvatarStatus] = useState<VrmStatus>('checking')
  const [reducedMotion, setReducedMotion] = useState(false)
  const [drawerTab, setDrawerTab] = useState<'memory' | 'tools' | 'privacy' | null>(null)
  const [memoriesUsed, setMemoriesUsed] = useState<number>(0)
  const emotion = useEmotionAwareness()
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
  const messagesEndRef = useRef<HTMLDivElement | null>(null)
  const lastMicUpdate = useRef(0)
  const pttMutedBeforeRef = useRef(false)
  const exprHoldUntilRef = useRef(0)

  useEffect(() => {
    fetch('http://127.0.0.1:8000/health')
      .then((res) => {
        if (!res.ok) throw new Error(`Backend returned ${res.status}`)
        return res.json() as Promise<BackendHealth>
      })
      .then(setHealth)
      .catch(() => setHealth(null))

    const saved = window.localStorage.getItem(SESSION_STORAGE_KEY)
    if (saved) {
      sessionId.current = saved
      fetch(`http://127.0.0.1:8000/api/sessions/${encodeURIComponent(saved)}/transcript`)
        .then((res) => (res.ok ? res.json() : null))
        .then((data: { messages?: Array<{ role: 'user' | 'assistant'; text: string }> } | null) => {
          if (data?.messages?.length) {
            setMessages(
              data.messages.map((m, idx) => ({
                id: nextMessageId.current + idx,
                role: m.role,
                text: m.text,
              })),
            )
            nextMessageId.current += data.messages.length
          }
        })
        .catch(() => undefined)
    }
  }, [])

  useEffect(() => {
    const mq = window.matchMedia('(prefers-reduced-motion: reduce)')
    const apply = () => setReducedMotion(mq.matches)
    apply()
    mq.addEventListener('change', apply)
    return () => mq.removeEventListener('change', apply)
  }, [])

  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: reducedMotion ? 'auto' : 'smooth' })
  }, [messages, reducedMotion])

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

  function holdExpression(expr: LisaExpression, durationMs = 4200, listening?: boolean) {
    exprHoldUntilRef.current = Date.now() + durationMs
    setMotion((prev) => ({
      ...prev,
      expression: expr,
      listening: listening ?? prev.listening,
    }))
    setIdle(durationMs + 400, listening)
  }

  function pulseSpeech(energy = 0.7, holdMs = 520, hintText?: string) {
    const hinted = hintText ? inferExpression(hintText) : null
    const now = Date.now()
    if (hinted && hinted !== 'neutral') {
      exprHoldUntilRef.current = Math.max(exprHoldUntilRef.current, now + 3800)
    }
    setMotion((prev) => {
      const keepPrev = now < exprHoldUntilRef.current && prev.expression !== 'neutral' && prev.expression !== 'thinking' && prev.expression !== 'speaking'
      const nextExpr =
        hinted && hinted !== 'neutral'
          ? hinted
          : keepPrev
            ? prev.expression
            : prev.expression === 'thinking'
              ? 'speaking'
              : prev.expression
      return {
        ...prev,
        expression: nextExpr,
        speaking: true,
        speechEnergy: Math.max(prev.speechEnergy * 0.5, energy),
      }
    })
    if (speechDecayTimer.current) window.clearTimeout(speechDecayTimer.current)
    speechDecayTimer.current = window.setTimeout(() => {
      setMotion((prev) => ({ ...prev, speaking: false, speechEnergy: 0 }))
    }, holdMs)
  }

  function startSpeechLevelMonitor() {
    if (speechLevelRaf.current !== null) return
    let lastEnergy = -1
    let lastSpeaking = false
    const tick = () => {
      const runtime = voiceRef.current
      if (!runtime) {
        speechLevelRaf.current = null
        return
      }
      const level = runtime.playback.getLevel()
      const speaking = runtime.playback.isPlaying() || level > 0.01
      if (speaking) {
        if (!lastSpeaking || Math.abs(level - lastEnergy) > 0.035) {
          lastSpeaking = true
          lastEnergy = level
          setMotion((prev) => ({
            ...prev,
            expression: prev.expression === 'thinking' ? 'speaking' : prev.expression,
            speaking: true,
            speechEnergy: Math.max(0.15, level),
          }))
        }
      } else if (lastSpeaking) {
        lastSpeaking = false
        lastEnergy = 0
        const holdingEmotion = Date.now() < exprHoldUntilRef.current
        setMotion((prev) =>
          prev.speaking
            ? {
                ...prev,
                speaking: false,
                speechEnergy: 0,
                expression: holdingEmotion ? prev.expression : 'relaxed',
              }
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

  function triggerGesture(kind: AvatarGestureKind) {
    gestureId.current += 1
    setMotion((prev) => ({ ...prev, gesture: { kind, id: gestureId.current } }))
  }

  function setThinking(gesture: AvatarGestureKind | null = null) {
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
      setVoiceStatus('listening')
      setIdle(0, true)
      return
    }
    if (type === 'voice.status') {
      const detail = String(payload.status ?? '')
      if (detail) setVoiceStatus(detail)
      return
    }
    if (type === 'avatar.control') {
      const g = payload.gesture
      if (g === 'nod' || g === 'shake' || g === 'wave' || g === 'shrug') triggerGesture(g)
      const expr = String(payload.expression ?? '')
      const allowed: LisaExpression[] = [
        'neutral',
        'happy',
        'sad',
        'angry',
        'relaxed',
        'surprised',
        'thinking',
      ]
      if (allowed.includes(expr as LisaExpression)) {
        holdExpression(expr as LisaExpression, 4200, true)
      }
      return
    }
    if (type === 'tool.event') {
      const tool = String(payload.tool ?? 'tool')
      const statusText = String(payload.status ?? '')
      const args = payload.args as Record<string, unknown> | undefined
      const target = String(args?.name ?? args?.url ?? '')
      if (statusText === 'denied') {
        addMessage('assistant', `[${tool} blocked${target ? `: ${target}` : ''}] ${String(payload.error ?? '')}`)
      } else if (statusText === 'ask_browser') {
        addMessage('assistant', `[${target} isn't a desktop app — reply "yes" to open in browser]`)
      } else if (statusText === 'cancelled_browser') {
        addMessage('assistant', `[Cancelled opening ${target} in browser]`)
      } else if (statusText === 'pending_approval') {
        addMessage('assistant', `[${tool} needs approval in Tools tab: ${target}]`)
      } else if (statusText === 'executed') {
        addMessage('assistant', `[Opened ${target || tool}]`)
      }
      return
    }
    if (type === 'transcript') {
      const source = String(payload.source ?? 'model')
      const text =
        payload.text === null || payload.text === undefined ? null : String(payload.text)
      // In voice mode the analyser drives mouth motion; only pulse for text-only sessions.
      if (source === 'model' && text && !voiceRef.current) pulseSpeech(0.75, 220, text)
      if (Boolean(payload.final) && text) {
        const gesture = inferGesture(text)
        if (gesture) triggerGesture(gesture)
        if (source === 'user') {
          const cmdExpr = inferCommandExpression(text)
          if (cmdExpr) holdExpression(cmdExpr, 4200, true)
        }
      }
      if (source === 'model' && text) {
        const hinted = inferExpression(text)
        if (hinted !== 'neutral') {
          holdExpression(hinted, 3800, true)
        } else if (Boolean(payload.final) && Date.now() >= exprHoldUntilRef.current) {
          setMotion((prev) => ({
            ...prev,
            expression: 'relaxed',
            speaking: false,
            speechEnergy: 0,
            listening: true,
          }))
          setIdle(2200, true)
        }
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
      setVoiceStatus('error')
      addMessage('assistant', `Voice error: ${String(payload.error ?? 'Unknown error')}`)
      setMotion((prev) => ({ ...prev, expression: 'sad', speaking: false, speechEnergy: 0 }))
      setIdle(1400)
      return
    }
  }

  async function cleanupVoiceRuntime(runtime: VoiceRuntime) {
    if (runtime.cleanedUp) return
    runtime.cleanedUp = true
    if (voiceRef.current === runtime) {
      voiceRef.current = null
    }
    stopSpeechLevelMonitor()
    await runtime.capture.stop().catch(() => undefined)
    await runtime.playback.close().catch(() => undefined)
    setVoiceActive(false)
    setVoiceStatus('idle')
    setMicLevel(0)
    setMuted(false)
    setLatency(null)
    setIdle(0, false)
  }

  async function startVoice() {
    if (voiceRef.current) return
    let playback: PlaybackController | null = null
    let capture: CaptureRuntime | null = null
    setVoiceStatus('connecting')
    try {
      playback = createPlayback()
      capture = await startCapture((pcm, level) => {
        const now = performance.now()
        if (now - lastMicUpdate.current > 80) {
          lastMicUpdate.current = now
          setMicLevel(level)
        }
        const runtime = voiceRef.current
        if (!runtime || runtime.muted || runtime.socket.readyState !== WebSocket.OPEN) return
        runtime.lastSentAt = Date.now()
        runtime.socket.send(pcm)
      })

      const socket = new WebSocket(WS_URL)
      socket.binaryType = 'arraybuffer'

      const runtime: VoiceRuntime = {
        socket,
        capture,
        playback,
        muted: false,
        lastSentAt: 0,
        cleanedUp: false,
      }
      voiceRef.current = runtime

      socket.onopen = () => {
        socket.send(JSON.stringify({ type: 'session.start', v: 1 }))
      }
      socket.onmessage = handleVoiceMessage
      socket.onerror = () => {
        setVoiceStatus('error')
        addMessage('assistant', 'Voice socket error. Is the backend running on 127.0.0.1:8000?')
        setIdle()
      }
      socket.onclose = () => {
        void cleanupVoiceRuntime(runtime)
      }

      setVoiceActive(true)
      setMuted(false)
      setLatency(null)
      assistantText.current = ''
      assistantGestureFired.current = false
      setMotion({ expression: 'relaxed', speaking: false, speechEnergy: 0, listening: true })
      startSpeechLevelMonitor()
    } catch (error) {
      await capture?.stop().catch(() => undefined)
      await playback?.close().catch(() => undefined)
      setVoiceStatus('error')
      setMicLevel(0)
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
    await cleanupVoiceRuntime(runtime)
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
    const cmdExpr = inferCommandExpression(text)
    assistantGestureFired.current = Boolean(gesture)
    setInput('')
    setBusy(true)
    if (cmdExpr) {
      holdExpression(cmdExpr, 4500)
      if (gesture) triggerGesture(gesture)
    } else {
      setThinking(gesture)
    }
    setMessages((prev) => [
      ...prev,
      { id: nextMessageId.current++, role: 'user', text },
    ])

    const socket = new WebSocket(WS_URL)
    let completed = false

    socket.onopen = () => {
      socket.send(
        JSON.stringify({
          type: 'chat',
          text,
          session_id: sessionId.current,
          visual_cue: emotion.payload,
        }),
      )
    }

    socket.onmessage = (message) => {
      let payload: Record<string, unknown>
      try {
        payload = JSON.parse(String(message.data)) as Record<string, unknown>
      } catch {
        return
      }

      if (payload.type === 'tool.event') {
        const tool = String(payload.tool ?? 'tool')
        const statusText = String(payload.status ?? '')
        const args = payload.args as Record<string, unknown> | undefined
        const target = String(args?.name ?? args?.url ?? '')
        if (statusText === 'denied') {
          addMessage(
            'assistant',
            `[${tool} blocked${target ? `: ${target}` : ''}] ${String(payload.error ?? '')}`,
          )
        } else if (statusText === 'ask_browser') {
          addMessage('assistant', `[${target} isn't a desktop app — reply "yes" to open in browser]`)
        } else if (statusText === 'cancelled_browser') {
          addMessage('assistant', `[Cancelled opening ${target} in browser]`)
        } else if (statusText === 'pending_approval') {
          addMessage('assistant', `[${tool} needs approval in Tools tab: ${target}]`)
        } else if (statusText === 'executed') {
          addMessage('assistant', `[Opened ${target || tool}]`)
        }
        return
      }

      if (payload.type === 'assistant_start') {
        const nextId = String(payload.session_id ?? sessionId.current ?? '')
        if (nextId) {
          sessionId.current = nextId
          window.localStorage.setItem(SESSION_STORAGE_KEY, nextId)
        }
        const used = Array.isArray(payload.memories_used) ? payload.memories_used.length : 0
        setMemoriesUsed(used)
        assistantText.current = ''
        const id = nextMessageId.current++
        setMessages((prev) => [
          ...prev,
          { id, role: 'assistant', text: '', streaming: true },
        ])
        setMotion((prev) => ({
          ...prev,
          expression:
            Date.now() < exprHoldUntilRef.current && prev.expression !== 'neutral'
              ? prev.expression
              : 'speaking',
          speaking: true,
        }))
        return
      }

      if (payload.type === 'assistant_delta') {
        const delta = String(payload.text ?? '')
        assistantText.current += delta
        const holdMs = Math.min(1800, Math.max(550, delta.length * 45))
        pulseSpeech(
          Math.min(1, 0.45 + delta.length / 28),
          holdMs,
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
        completed = true
        finishAssistant()
        // Keep text-mode lip-sync running briefly so fast replies visibly animate.
        const replyLen = assistantText.current.length
        const tailMs = Math.min(2400, Math.max(900, replyLen * 32))
        pulseSpeech(0.7, tailMs, assistantText.current)
        const waitMs = Math.max(tailMs + 1600, exprHoldUntilRef.current - Date.now())
        setIdle(waitMs)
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
      if (!completed) {
        setMotion((prev) => (prev.speaking ? { ...prev, speaking: false, speechEnergy: 0 } : prev))
      }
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
        <div className="topbar-right">
          <nav className="topbar-nav" aria-label="Companion panels">
            <button
              type="button"
              className={drawerTab === 'memory' ? 'active' : ''}
              onClick={() => setDrawerTab(drawerTab === 'memory' ? null : 'memory')}
            >
              Memory
            </button>
            <button
              type="button"
              className={drawerTab === 'tools' ? 'active' : ''}
              onClick={() => setDrawerTab(drawerTab === 'tools' ? null : 'tools')}
            >
              Tools
            </button>
            <button
              type="button"
              className={`${drawerTab === 'privacy' ? 'active' : ''} ${emotion.enabled ? 'live' : ''}`}
              onClick={() => setDrawerTab(drawerTab === 'privacy' ? null : 'privacy')}
            >
              {emotion.enabled ? '● Privacy' : 'Privacy'}
            </button>
          </nav>
          <div className="state">
            avatar {avatarStatus} · {status}
            {memoriesUsed > 0 ? ` · ${memoriesUsed} mem` : ''}
          </div>
        </div>
      </header>

      <CompanionDrawer
        openTab={drawerTab}
        onClose={() => setDrawerTab(null)}
        onTabChange={setDrawerTab}
        cameraEnabled={emotion.enabled}
        cameraCue={emotion.cue}
        cameraError={emotion.error}
        onToggleCamera={() => void (emotion.enabled ? emotion.stop() : emotion.start())}
        onHardStopCamera={emotion.stop}
      />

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
          <button
            type="button"
            onPointerDown={() => {
              if (!voiceActive) return
              pttMutedBeforeRef.current = muted
              if (muted) toggleMute()
            }}
            onPointerUp={() => {
              if (voiceActive && pttMutedBeforeRef.current && !muted) {
                pttMutedBeforeRef.current = false
                toggleMute()
              }
            }}
            onPointerLeave={() => {
              if (voiceActive && pttMutedBeforeRef.current && !muted) {
                pttMutedBeforeRef.current = false
                toggleMute()
              }
            }}
            disabled={!voiceActive}
            title="When muted, hold to speak temporarily"
          >
            Hold to talk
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
          {voiceActive ? (
            <span className="voice-indicator" aria-live="polite">
              <span className="voice-state">{muted ? 'muted' : voiceStatus}</span>
              <span className="mic-meter" aria-label="Microphone level">
                <span
                  className="mic-meter-fill"
                  style={{ width: `${muted ? 0 : Math.round(micLevel * 100)}%` }}
                />
              </span>
            </span>
          ) : null}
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
          <div ref={messagesEndRef} />
        </div>

        <div className="emote-bar" aria-label="Quick avatar actions">
          <button
            type="button"
            onClick={() => {
              holdExpression('happy', 3800)
              triggerGesture('wave')
            }}
          >
            Wave
          </button>
          <button type="button" onClick={() => triggerGesture('nod')}>Nod</button>
          <button type="button" onClick={() => triggerGesture('shake')}>Shake</button>
          <button type="button" onClick={() => triggerGesture('shrug')}>Shrug</button>
          <button type="button" onClick={() => holdExpression('happy', 4500)}>Smile</button>
          <button type="button" onClick={() => holdExpression('surprised', 3600)}>Surprised</button>
          <button type="button" onClick={() => holdExpression('sad', 3800)}>Sad</button>
          <button type="button" onClick={() => holdExpression('thinking', 3800)}>Think</button>
          <button type="button" onClick={() => holdExpression('relaxed', 3800)}>Relaxed</button>
          <button type="button" onClick={() => holdExpression('angry', 3400)}>Angry</button>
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
