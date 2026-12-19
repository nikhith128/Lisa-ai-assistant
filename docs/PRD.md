# Lisa — PRD.md (Product Requirements Document)

**Status:** v1.1 (revised) · 2026-12-19 · Product: **Lisa** (Windows desktop AI companion)

## 1. Product goals

| ID | Goal | Why |
|---|---|---|
| G1 | Hands-free, natural conversation | Core companion experience |
| G2 | Presence through a 3D anime avatar | Differentiates from chatbots/voice assistants |
| G3 | Respectful emotional awareness | Empathy without presumption |
| G4 | Personal continuity via memory | Usefulness grows over time |
| G5 | Safe computer actions | Turns talk into help |
| G6 | Affordable, provider-independent | Student budget; avoids lock-in |
| G7 | Desktop-native feel | Always-available Windows companion |

## 2. Target users

| Persona | Description | Key needs |
|---|---|---|
| **Primary — "Builder"** | CS student/developer on a Windows laptop | Study/coding companion, voice help, open tools by voice, low cost |
| Secondary — "Companion user" | Tech-comfortable user wanting a personal desktop AI | Friendly presence, clear controls, privacy |
| Out of scope (v1) | Enterprise teams, children, accessibility-first certification, multi-user orgs | — |

Single-user, single-machine in v1. Multi-user accounts are future scope.

## 3. Functional requirements

Priority: **P0** = MVP, **P1** = v1.0, **P2** = later.

### 3.1 Voice
| ID | Requirement | P |
|---|---|---|
| FR-V1 | User can start/stop listening via UI control and global desktop shortcut | P0 |
| FR-V2 | Lisa replies with synthesized speech streamed/played as generated | P0 |
| FR-V3 | User can interrupt; assistant stops speaking promptly | P0 |
| FR-V4 | Conversation context persists within a session (and across provider reconnects) | P0 |
| FR-V5 | Live transcript displayed (user + Lisa) | P0 |
| FR-V6 | Configurable wake word (on-device, explicit opt-in) | P2 |
| FR-V7 | Mute/"do not listen" hard switch that releases the microphone | P0 |

### 3.2 AI
| ID | Requirement | P |
|---|---|---|
| FR-A1 | Gemini API / Gemini Live API is the default provider | P0 |
| FR-A2 | Provider selected by configuration; adapters share one interface | P0 |
| FR-A3 | Persona/system prompt stored in editable config | P0 |
| FR-A4 | Graceful behavior on quota/rate-limit/network errors (spoken + visual notice, no crash) | P0 |
| FR-A5 | OpenAI Realtime adapter | P2 |
| FR-A6 | Cascaded STT→LLM→TTS fallback adapter | P1 |

### 3.3 Avatar
| ID | Requirement | P |
|---|---|---|
| FR-AV1 | Half-body anime 3D avatar with idle animation and natural blinking | P0 |
| FR-AV2 | Eyes/head track the user's cursor (MVP) or face (v1.0) | P0 / P1 |
| FR-AV3 | Lip sync driven by output audio | P0 |
| FR-AV4 | Expressions: neutral, smile, sad, thinking, speaking (plus subtle emotional blends) | P0 |
| FR-AV5 | Expression chosen from conversational context (tag/tool signal) | P0 |
| FR-AV6 | Avatar swappable by replacing the VRM model and config | P1 |
| FR-AV7 | Avatar identity remains visually consistent with the reference character direction | P0 |

### 3.4 Emotion awareness
| ID | Requirement | P |
|---|---|---|
| FR-E1 | Camera is **off by default**; enabling requires explicit user action each session | P1 |
| FR-E2 | Face analysis runs on-device; **no raw video or images leave the device** | P1 |
| FR-E3 | Only coarse, low-confidence cues (e.g. *possibly tense*) are passed to AI as context | P1 |
| FR-E4 | System prompt requires Lisa to **ask** rather than assert; tested with scripted cues | P1 |
| FR-E5 | Visible indicator whenever camera/mic is active | P0 |
| FR-E6 | Voice-tone cues | P2 |

### 3.5 Memory
| ID | Requirement | P |
|---|---|---|
| FR-M1 | Store conversation summaries and explicit facts (name, preferences, projects) | P1 |
| FR-M2 | Retrieve relevant memories semantically each turn | P1 |
| FR-M3 | Memory viewer: list, search, edit, delete one / all | P1 |
| FR-M4 | Show which memories were used in an answer | P1 |
| FR-M5 | "Forget that" voice command deletes referenced memory after confirmation | P1 |
| FR-M6 | Never store secrets (passwords, API keys, card numbers) — filtered before write | P1 |
| FR-M7 | Export all memory as JSON | P1 |

### 3.6 Automation
| ID | Requirement | P |
|---|---|---|
| FR-T1 | Open allow-listed apps and websites | P1 |
| FR-T2 | Web search (open results in browser or summarize) | P1 |
| FR-T3 | Create folders/files inside a user-approved workspace directory | P1 |
| FR-T4 | Screenshot on request | P1 |
| FR-T5 | Every tool is typed, allow-listed, and risk-tiered (read / write / destructive) | P1 |
| FR-T6 | Destructive or out-of-workspace actions need explicit confirmation | P1 |
| FR-T7 | No arbitrary shell execution; "approved commands" are named templates | P1 |
| FR-T8 | Append-only audit log viewable in UI | P1 |
| FR-T9 | Desktop/browser UI automation (PyAutoGUI/Playwright) under strict permissioning | P2 |

### 3.7 Desktop application
| ID | Requirement | P |
|---|---|---|
| FR-D1 | Runs as a Windows desktop application (Electron shell) | P1 |
| FR-D2 | Floating assistant window and/or normal app window | P1 |
| FR-D3 | System tray integration (show/hide/quit/mic toggle) | P1 |
| FR-D4 | Global keyboard shortcuts for mic and push-to-talk | P1 |
| FR-D5 | Secure desktop bridge: renderer has no direct Node.js access | P0 |
| FR-D6 | Background execution with explicit user-visible state | P1 |

## 4. Non-functional requirements (summary)

| Area | Requirement |
|---|---|
| Latency | Conversational turn feels immediate (TRD targets) |
| Reliability | Session survives provider reconnects; app never hard-crashes on API errors |
| Performance | Avatar ≥ 30 FPS on RTX 3050 4 GB; CPU moderate while idle |
| Privacy | Local-first storage; explicit consent per sensor; no raw camera frames leave device |
| Security | Secrets never in renderer bundle; Electron context isolation + least-privilege IPC |
| Cost | MVP $0 if free-tier limits suffice; paid usage visible and capped |
| Maintainability | Provider-independent interfaces; typed contracts |
| Usability | First-run setup in < 15 minutes following README |

## 5. User stories

| ID | Story | Priority |
|---|---|---|
| US1 | As a user, I want to talk and hear a reply so I don't have to type. | P0 |
| US2 | As a user, I want to interrupt her so conversation feels natural. | P0 |
| US3 | As a user, I want to see her react (blink, look, smile) so she feels present. | P0 |
| US4 | As a user, I want her lips to match her voice so it isn't uncanny. | P0 |
| US5 | As a user, I want a one-click mic kill switch so I stay in control. | P0 |
| US6 | As a user, I want her to ask "are you okay?" instead of declaring my mood. | P1 |
| US7 | As a user, I want her to remember my projects between days. | P1 |
| US8 | As a user, I want to see and delete everything she remembers. | P1 |
| US9 | As a user, I want to say "open VS Code" and approve it once. | P1 |
| US10 | As a user, I want a log of what she did on my computer. | P1 |
| US11 | As a developer, I want to switch AI provider by changing config. | P0 |
| US12 | As a user, I want Lisa available as a desktop window/tray app. | P1 |
| US13 | As a user, I want her to wake on a phrase so my hands stay free. | P2 |

## 6. Feature priorities (MoSCoW)

| Must | Should | Could | Won't (v1) |
|---|---|---|---|
| Voice loop, Gemini, anime avatar, lip sync, expressions, kill switch | Memory, tools, camera cues, fallback provider, Electron desktop shell | Wake word, voice-tone cues, UI automation, OpenAI adapter | Multi-user, mobile app, cloud hosting, self-trained models, autonomous destructive actions |

## 7. Acceptance criteria

| Story | Given / When / Then |
|---|---|
| US1 | Given mic permission granted, when I say "What's two plus two?", then I hear a spoken answer and see transcripts for both turns. |
| US2 | Given Lisa is mid-sentence, when I start speaking, then audio output stops within **500 ms** (target) and she responds to my new input. |
| US3 | Given idle for 30 s, then she blinks at least 3 times and shifts gaze/head at least once; no frozen pose. |
| US4 | Given speech playback, then jaw/mouth opening correlates with audio loudness; mouth is closed within 200 ms of silence. |
| US5 | When I press the kill switch, then the mic track is stopped (`track.readyState === "ended"`), UI shows "Mic off", and no audio is sent. |
| US6 | Given a scripted cue "possibly tense (low confidence)", then the reply contains a question and no statement of the form "you are angry/sad". |
| US7 | Given I said "I'm building FinanceAI" yesterday, when I ask "what project am I on?", then she answers correctly and the memory viewer shows the source entry. |
| US8 | When I delete a memory, then it is absent from viewer, DB row is gone, and it is not retrieved in later turns. |
| US9 | Given `open_application` is risk-tier *write*, when requested, then a confirmation card appears; the app opens only after Allow; the audit log records request, decision, result. |
| US10 | Audit log entries include timestamp, tool, arguments, decision, outcome; log cannot be edited from the UI. |
| US11 | Changing provider config and restarting changes backend provider with no frontend code changes. |
| US12 | Given the app is packaged, when I launch Lisa, then an Electron desktop window opens, tray icon is available, and global mic shortcut works. |

## 8. MVP scope

**Included (Phases 1–6):** FR-V1–V5,V7; FR-A1–A4; FR-AV1–AV5,AV7; FR-E5; local operation; transcripts saved locally (deletable); browser dev mode for UI debugging.

**Explicitly excluded from MVP:** camera cues, long-term semantic memory, computer control, wake word, OpenAI adapter, final Electron packaging polish (packaging is Phase 10 after core stability).

**MVP success test:** A 10-minute free-form conversation with ≥ 3 interruptions, no crash, avatar visibly animated throughout, $0 spent (subject to verified free-tier limits).

## 9. Future scope
- v1.0: camera cues, memory, automation, Electron desktop packaging (Phases 7–10)
- v1.x: wake word, voice-tone cues, proactive suggestions, OpenAI adapter, avatar swap
- v2: mobile companion, connectors, multi-device, local-model fallback

## 10. Open questions / assumptions

| # | Item | Resolve by |
|---|---|---|
| Q1 | Actual free-tier Gemini Live limits for the developer's project/region | Phase 1/2 |
| Q2 | Can Live model emit reliable expression tags in audio mode? | Phase 3/6 spike |
| Q3 | Can VRoid base achieve the reference look, or is Blender-heavy modeling required? | Phase 4 |
| Q4 | Which VRM export settings preserve expressions/materials best? | Phase 4/5 |
| Q5 | Wake-word engine license/behavior on Windows | post-v1 |
| A1 | Developer runs Windows 11 with Chrome/Edge | assumed |
| A2 | Single user; trust boundary = the laptop | assumed |
| A3 | Reference images provided by owner define intended character identity direction | assumed |
