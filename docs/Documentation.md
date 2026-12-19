# Lisa — Documentation.md

**Status:** v1.1 (revised) · 2026-12-19 · Product name: **Lisa** (formerly JARVIS)  
**Companion documents:** PRD, TRD, Architecture, Design, Roadmap, Security, Research, CHANGELOG

## 1. Introduction

Lisa is a personal AI companion for Windows desktop. She appears as a beautiful anime-style 3D female character inside a futuristic holographic interface, listens through your microphone, answers in natural speech, shows facial expressions and lip sync, remembers what matters about you, and — with your explicit permission — operates your computer.

Lisa is intentionally **not** a traditional chatbot and **not** a browser-only website. The final product should feel like an interactive anime AI companion living on the Windows desktop.

Two principles define the product:

1. **She asks instead of assuming.** Lisa may notice cues that suggest you look tired or tense; she asks a gentle question, never declares your emotion as fact.
2. **You hold the keys.** Microphone, camera, memory, and computer control are separate, revocable permissions. Sensitive actions are visible and audited.

> **We are not building just an AI chatbot.** We are building a personal, real-time, voice-controlled, emotion-aware AI companion with a 3D avatar and secure computer automation.

## 2. Vision and objectives

**Vision:** An assistant that feels present — she reacts while you speak, shows visible attention, keeps a consistent personality, and becomes more useful over time without taking control away from the user.

| # | Objective | Measurable signal |
|---|---|---|
| O1 | Natural spoken conversation | Interruptible; first audio < 1.5 s after user stops speaking (target, TRD) |
| O2 | Visually alive anime avatar | Half-body 3D avatar blinks, looks at user, lip-syncs, shows ≥ 5 distinct expressions |
| O3 | Emotion-aware, not emotion-presumptuous | No stated emotion-as-fact; asks a question when cues suggest distress |
| O4 | Useful memory | Recalls stated preferences/projects across sessions; user can view/edit/delete/export all memory |
| O5 | Safe computer control | Zero destructive actions without confirmation; every action audited |
| O6 | Affordable | MVP runs at $0/month if free-tier limits suffice (verify in AI Studio; see Research) |
| O7 | Replaceable AI | Swap Gemini ↔ OpenAI by changing one provider adapter/config |
| O8 | Desktop-native experience | Runs as a Windows desktop app with tray/shortcuts/floating window |

## 3. Problem statement

Existing assistants are either narrow voice command tools or typed, faceless chatbots. They rarely combine real-time interruptible speech, a persistent visual presence, durable personal memory, and the ability to act on the user's computer. Building all four **safely, coherently, and affordably** on a student Windows laptop is the problem Lisa solves.

## 4. Product overview

```
┌─────────────────────────────────────────────────────────────┐
│  Windows Desktop App (Electron)                             │
│  Main process: windows/tray/shortcuts/secure IPC/permissions│
│  Preload: minimal allowlisted bridge                        │
│  Renderer: React + TS + Vite + R3F/Three.js + holographic UI│
└──────────────▲───────────────────────────────┬──────────────┘
               │ secure IPC / local WS          │
┌──────────────┴───────────────────────────────▼──────────────┐
│  Local Lisa Backend (Python, FastAPI)                       │
│  Session/orchestrator · Providers · Memory · Tools · Audit  │
└───────┬───────────────┬──────────────┬──────────────┬──────┘
        │               │              │              │
  Gemini Live/API   PostgreSQL      Windows OS     Local vision
  (cloud AI)       + pgvector    (permissioned)   (MediaPipe/OpenCV)
```

Everything except the selected AI model runs on the user's machine. The backend binds to localhost by default.

## 5. Features

| ID | Feature | Phase | In MVP? |
|---|---|---:|---|
| F1 | Real-time voice conversation, barge-in | 2–3 | ✅ |
| F2 | Gemini primary AI, provider-swappable interface | 2–3 | ✅ |
| F3 | 3D anime avatar (idle, blink, eye tracking, head motion) | 4–6 | ✅ |
| F4 | Lip sync + expressions (neutral/smile/sad/thinking/speaking) | 5–6 | ✅ |
| F5 | Camera-based expression cues (opt-in, on-device) | 7 | ❌ v1.0 |
| F6 | Long-term memory with inspect/edit/delete/export | 8 | ❌ v1.0 |
| F7 | Computer automation (permissioned tools + audit) | 9 | ❌ v1.0 |
| F8 | Desktop packaging (Electron tray/floating window/shortcuts) | 10 | ❌ v1.0 package |
| F9 | Wake word, proactive suggestions, richer voice cues | post-v1 | ❌ later |

MVP target = Phases 1–6 produce a usable voiced anime avatar companion in dev mode; Electron packaging follows after core stability (Phase 10).

## 6. User experience

1. User launches Lisa on Windows. A floating/desktop window fades in with a half-body anime avatar and holographic HUD. Mic/camera are **off**.
2. User presses the mic control (or global shortcut). The UI shows *Listening*.
3. User speaks: "Help me plan my study week." Lisa listens, thinks (subtle expression), then replies with natural speech, lip sync, and captions.
4. User interrupts mid-sentence. Playback stops quickly; Lisa adapts.
5. (v1.0) User says "Open VS Code." A permission card shows the tool, args, risk, and Allow once / Deny. The action runs only after approval and is logged.
6. (v1.0) User asks "What project was I working on?" Lisa answers from memory and shows which memories were used.

## 7. Technology overview

| Layer | Choice | Purpose |
|---|---|---|
| Desktop shell | Electron | Windows desktop app, tray, shortcuts, floating window, secure OS bridge |
| Frontend | React + TypeScript + Vite | Fast UI development/debugging |
| 3D/avatar | Three.js, React Three Fiber, `@pixiv/three-vrm` | Real-time VRM avatar rendering and control |
| UI motion | Framer Motion + CSS | Holographic transitions and stateful UI motion |
| State | Zustand | Lightweight shared UI/session state |
| Backend | Python 3.12 + FastAPI | Local orchestration, WebSockets, tool execution |
| AI | Gemini API / Gemini Live API (primary), OpenAI Realtime (optional future) | Conversation and real-time voice |
| Vision | MediaPipe (+ OpenCV where required) | On-device face/cue processing |
| Database | PostgreSQL + pgvector + SQLAlchemy | Structured data + semantic memory |
| Automation | Python tools, PyAutoGUI, Playwright | Permissioned desktop/browser automation |
| Audio | Web Audio API (AudioWorklet), WebRTC where appropriate | Mic capture, playback, low-latency audio handling |

## 8. Development phases (summary)

| Phase | Name | Outcome |
|---|---|---|
| 1 | Foundation | React/TS/Vite + FastAPI skeleton, local WS, config/logging |
| 2 | AI Brain | Gemini text conversation, persona, provider interface |
| 3 | Voice Engine | Real-time mic/speaker loop, STT/TTS/Live voice, interruption |
| 4 | Anime Character Creation | VRoid base + Blender refinement + VRM export |
| 5 | 3D Avatar Integration | VRM loaded in R3F scene with lighting/stage |
| 6 | Avatar Animation | Blink, gaze, head motion, lip sync, expressions |
| 7 | Emotion Awareness | On-device cues + context-aware empathetic responses |
| 8 | Memory | PostgreSQL+pgvector memory with user controls |
| 9 | Computer Automation | Safe typed tools, permissions, audit log |
| 10 | Electron Integration | Package as Windows desktop app with secure IPC |
| 11 | Final Optimization | Performance, security, tests, packaging, release |

## 9. Future possibilities
- Wake-word hands-free mode (on-device, explicit opt-in).
- Voice-tone cues (with same ask-don't-assume rule).
- Richer proactive suggestions (rate-limited, dismissible).
- Mobile companion / multi-device presence.
- Local model fallback (only if hardware/support justifies it).

## 10. Document map

| Need | Read |
|---|---|
| What to build, for whom, acceptance tests | PRD.md |
| Requirements, versions, performance, compatibility | TRD.md |
| Components, data flows, Electron/IPC/backend design | Architecture.md |
| Visual/character/motion/interface design | Design.md |
| Build order and milestones | Roadmap.md |
| Threats and controls | Security.md |
| Technology evaluation and evidence | Research.md |
| What changed in this revision | CHANGELOG.md |

## 11. Glossary

| Term | Meaning |
|---|---|
| Barge-in | Interrupting Lisa while she is speaking |
| VRM | Open 3D humanoid avatar format based on glTF |
| Blendshape / expression | Named facial shape weight used for expressions/lip sync |
| Viseme | Mouth shape associated with speech sound |
| IPC | Inter-process communication (Electron main ↔ preload ↔ renderer) |
| pgvector | PostgreSQL extension for vector similarity search |
| Ephemeral token | Short-lived credential for client access without exposing a long-lived key |
