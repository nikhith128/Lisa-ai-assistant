# Lisa — Roadmap.md

**Status:** v1.1 (revised) · 2026-12-19  
**Planning assumption:** one developer, ~8–10 hours/week. Estimates are indicative; re-plan after Phase 3.  
**Strategy:** build/debug core in browser dev mode first; package Electron after core is stable.

## Overview

```mermaid
gantt
  title Lisa phases (estimates)
  dateFormat  YYYY-MM-DD
  axisFormat  %b %d
  section Core
  P1 Foundation                 :p1, 2027-01-04, 2w
  P2 AI Brain                   :p2, after p1, 2w
  P3 Voice Engine               :p3, after p2, 3w
  section Avatar
  P4 Anime Character Creation   :p4, after p3, 3w
  P5 3D Avatar Integration      :p5, after p4, 2w
  P6 Avatar Animation           :p6, after p5, 3w
  section Companion
  P7 Emotion Awareness          :p7, after p6, 2w
  P8 Memory                     :p8, after p7, 3w
  P9 Computer Automation        :p9, after p8, 3w
  section Desktop/Release
  P10 Electron Integration      :p10, after p9, 2w
  P11 Final Optimization        :p11, after p10, 2w
```

| Milestone | After phase | Demo |
|---|---:|---|
| M0 Skeleton | P1 | UI ↔ backend health/ping |
| M1 Brain | P2 | Text conversation with persona |
| M2 Voice | P3 | Real-time voice conversation + interruption |
| M3 Character | P4 | VRM character exported (Lisa identity) |
| M4 Avatar Live | P6 | **MVP:** animated Lisa talking with expressions/lipsync |
| M5 Aware | P7 | Opt-in cues influence gentle responses |
| M6 Memory + Actions | P9 | Remembers context; permissioned desktop actions |
| M7 Desktop RC | P11 | Packaged Windows app, tested and hardened |

## Phase 1 — Foundation
| | |
|---|---|
| **Objectives** | Set up React frontend, TypeScript, Vite, Python FastAPI backend, and project contracts |
| **Tasks** | Repo/folder layout; pin versions (`docs/VERSIONS.md`); scaffold web + server; lint/test tooling; env/config loading; WebSocket ping/session skeleton; PostgreSQL + Alembic baseline; secret scan/pre-commit; basic CI; confirm Gemini region/key and record limits (`docs/LIMITS.md`) |
| **Technologies** | React, TS, Vite, Python, FastAPI, Uvicorn, Pydantic, PostgreSQL, Alembic, pytest/Vitest |
| **Output** | Running local skeleton (browser dev mode), green lint/tests |
| **Depends on** | none |
| **Done when** | Frontend talks to backend; config loads; no secrets in git; DB migration applies cleanly |

## Phase 2 — AI Brain
| | |
|---|---|
| **Objectives** | Integrate Gemini API and build conversational functionality |
| **Tasks** | Provider interface; Gemini text provider; persona prompt (`config/persona.md`); session/conversation state; transcript persistence; error mapping; fake provider for tests; provider config switch |
| **Technologies** | Gemini API (`google-genai`), FastAPI, Pydantic, SQLAlchemy |
| **Output** | Text chat with Lisa persona and swappable provider config |
| **Depends on** | P1 |
| **Done when** | Multi-turn chat works; provider swap works via config; errors are user-friendly |

## Phase 3 — Voice Engine
| | |
|---|---|
| **Objectives** | Real-time voice communication and interruption handling |
| **Tasks** | Mic capture (AudioWorklet PCM16), playback queue, barge-in/flush; Gemini Live integration; context compression + resumption/GoAway handling; transcript events; mic kill switch; push-to-talk; latency instrumentation; spike log (`docs/SPIKES.md`) for expression tags/audio formats |
| **Technologies** | Web Audio API, WebSockets, Gemini Live API |
| **Output** | Real-time voice conversation with interruption |
| **Depends on** | P2 |
| **Done when** | 10+ min session survives reconnect; interruption < 500 ms target; no crash on quota/network errors |

## Phase 4 — Anime Character Creation
| | |
|---|---|
| **Objectives** | Create Lisa character matching reference identity |
| **Tasks** | Build VRoid base from reference images; refine face/hair/outfit/beauty mark in Blender; create/verify blendshapes and eye bones; materials (MToon/anime shading); export VRM; document asset license/source (`docs/ASSETS.md`) |
| **Technologies** | VRoid Studio, Blender, VRM |
| **Output** | Lisa VRM model (half-body, expression-ready) |
| **Depends on** | P1 (asset pipeline can start earlier), P3 for integration timing |
| **Done when** | Model is recognizable vs reference direction; required expressions/visemes/lookAt work in test viewer |

## Phase 5 — 3D Avatar Integration
| | |
|---|---|
| **Objectives** | Integrate VRM model into Three.js and React Three Fiber |
| **Tasks** | R3F scene; VRM loader; camera/framing/lighting for half-body; stage background/hologram elements; resize/DPR handling; performance baseline on RTX 3050 4 GB |
| **Technologies** | Three.js, React Three Fiber, drei, three-vrm |
| **Output** | Lisa rendered in app with stable FPS |
| **Depends on** | P4 |
| **Done when** | Model loads reliably; >=30 FPS on target laptop; no major material/rig issues |

## Phase 6 — Avatar Animation
| | |
|---|---|
| **Objectives** | Blinking, eye tracking, lip synchronization, head movement, expressions |
| **Tasks** | Blink scheduler; gaze/lookAt; head sway/nods; audio analyser lipsync; expression mixer/state machine; map Gemini/emotion signals to expressions; tune timings; reduced-motion mode |
| **Technologies** | VRM expression system, Web Audio AnalyserNode, Zustand, Framer Motion |
| **Output** | **MVP**: expressive, lip-synced Lisa |
| **Depends on** | P3, P5 |
| **Done when** | MVP success test passes (10-min conversation, >=3 interruptions, no crash, visible animation) |

## Phase 7 — Emotion Awareness
| | |
|---|---|
| **Objectives** | Add opt-in visual cues and empathetic, non-presumptive responses |
| **Tasks** | Camera permission UI; MediaPipe worker; cue smoothing/confidence cap; context injection; persona tests for ask-not-assert; privacy indicator and hard-stop; optional OpenCV utilities only if needed |
| **Technologies** | MediaPipe, OpenCV (where required), Web Workers |
| **Output** | Lisa can gently respond to coarse visual cues |
| **Depends on** | P6 |
| **Done when** | No raw frames leave device; cue-based responses ask questions, not diagnoses; FPS remains acceptable |

## Phase 8 — Memory
| | |
|---|---|
| **Objectives** | Implement long-term conversational memory |
| **Tasks** | pgvector setup; memory schema/migrations; extraction/summarization; secret/PII filter; semantic retrieval + rerank; memory UI (view/edit/delete/export); "forget that" flow; memory-used transparency |
| **Technologies** | PostgreSQL, pgvector, SQLAlchemy, Gemini embeddings/text models (verified) |
| **Output** | Lisa remembers and manages user-approved context |
| **Depends on** | P2, P1 |
| **Done when** | Memory persists across restarts; delete/export works; secret filter tests pass |

## Phase 9 — Computer Automation
| | |
|---|---|
| **Objectives** | Add safe desktop and browser automation |
| **Tasks** | Tool registry/schema; policy engine; permission cards; allowlisted app/file/browser actions; PyAutoGUI desktop actions; Playwright browser automation; path guards; audit log UI; global stop/cancel; red-team tests (prompt injection/path escape) |
| **Technologies** | Python, PyAutoGUI, Playwright, FastAPI, Electron bridge (if needed) |
| **Output** | Permissioned, audited desktop actions |
| **Depends on** | P6 (UI), P8 recommended |
| **Done when** | No destructive action without confirmation; audit log complete; tool policy tests pass |

## Phase 10 — Electron Integration
| | |
|---|---|
| **Objectives** | Package the working application into a Windows desktop app |
| **Tasks** | Electron main/preload; secure IPC allowlist; embed/launch backend strategy; tray/floating window/global shortcuts; app icons/installers; env/key handling; Windows packaging (Builder/Forge decision); smoke tests on clean machine |
| **Technologies** | Electron, React/Vite build, Python packaging strategy |
| **Output** | Installable Windows desktop Lisa app |
| **Depends on** | P6 minimum, preferably P9 |
| **Done when** | Packaged app launches, voice works, avatar renders, tray/shortcuts work, no Node exposure in renderer |

## Phase 11 — Final Optimization
| | |
|---|---|
| **Objectives** | Performance, security, and release readiness |
| **Tasks** | Latency/FPS/memory profiling; soak tests; security review; dependency audit; installer/startup polish; docs (README/setup/privacy/troubleshooting); verify all ⚠️ API/licence assumptions; tag release |
| **Technologies** | Playwright, pytest, profiling tools, Electron packaging |
| **Output** | Release candidate |
| **Depends on** | P10 |
| **Done when** | PRD acceptance criteria pass; security checklist has no open high-severity items; fresh-machine setup < 15 minutes |

## Dependency map

```mermaid
flowchart LR
  P1 --> P2 --> P3 --> P6
  P1 --> P4 --> P5 --> P6
  P6 --> P7
  P2 --> P8
  P6 --> P9
  P8 --> P9
  P9 --> P10 --> P11
  P7 --> P11
```

## Early spikes (do not postpone)

| Spike | Phase | Question | Fallback |
|---|---:|---|---|
| S1 | P1 | Gemini free-tier limits/region enough? | Cascaded mode, shorter sessions, paid tier |
| S2 | P3 | Reliable expression tags in Live mode? | `set_expression` tool / local classifier |
| S3 | P4 | Can VRoid reproduce reference look? | Blender-heavy sculpt/refinement |
| S4 | P5 | VRM performance on RTX 3050 4 GB? | Lower poly/textures, disable effects |
| S5 | P8 | Embedding model availability/cost? | Local embedding model or smaller memory scope |
