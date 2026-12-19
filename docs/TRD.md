# Lisa — TRD.md (Technical Requirements Document)

**Status:** v1.1 (revised) · 2026-12-19 · Targets are engineering goals; pin exact versions in `docs/VERSIONS.md` during Phase 1.

## 1. Technical requirements summary

| ID | Requirement |
|---|---|
| TR-1 | Desktop app runs on Windows via Electron; renderer uses React/TS/Vite |
| TR-2 | Renderer captures mic audio and plays assistant audio with AudioWorklet (no deprecated ScriptProcessor) |
| TR-3 | Local FastAPI backend manages session orchestration and maintains one upstream session to the selected AI provider |
| TR-4 | AI integration only through a `SpeechProvider`/provider interface (Architecture §5) |
| TR-5 | Gemini Live sessions must survive connection/session limits via compression + resumption (Research) |
| TR-6 | Tools are registered with JSON-schema args, risk tier, and permission policy; no arbitrary shell |
| TR-7 | All persistent state in PostgreSQL; schema managed by migrations |
| TR-8 | Vision runs on-device in a worker; only derived cue JSON crosses process boundaries |
| TR-9 | Electron uses secure architecture: context isolation on, nodeIntegration off, sandbox where feasible, minimal preload IPC |
| TR-10 | All secrets loaded from env/OS credential store on backend/main side only; never in renderer bundle |
| TR-11 | Structured JSON logging with session IDs; audit log separate and append-only |
| TR-12 | Automated tests for provider adapters (mocked), tool policy, memory filters, protocol, and IPC validation |

## 2. Hardware requirements

| Item | Minimum | Developer machine (target) | Notes |
|---|---|---|---|
| CPU | 4-core modern x64 | Intel Core 5 210H | OK for Electron + Python + browser engine |
| RAM | 8 GB | 16 GB | Electron/Chromium + Python + Postgres + VS Code ~6–9 GB |
| GPU | Integrated OK for 1 VRM | RTX 3050 **4 GB** | Used by renderer WebGL/WebGPU; **no local LLM planned** |
| Storage | 5 GB free | 512 GB SSD | DB, VRM/textures, logs, models |
| Microphone | Any (headset recommended) | — | Reduces echo/barge-in false triggers |
| Camera | Optional | Laptop webcam | Phase 7+ |
| Network | Stable, ≥ 2 Mbps up | — | Streaming PCM audio to provider |

**VRAM/perf budget:** one half-body VRM, textures ≤ 2K preferred, target ≤ 70k triangles, capped DPR (1.5) on laptop GPU. Disable heavy post effects in Reduced mode.

## 3. Software dependencies

| Layer | Package / tool | Target | Purpose / note |
|---|---|---|---|
| OS | Windows 11 | current | Primary target |
| Runtime | Node.js | current LTS | Frontend/Electron tooling |
| Runtime | Python | 3.12 | Backend/automation |
| Desktop | Electron | current stable | Windows desktop shell, tray, shortcuts, packaging |
| Frontend | React, TypeScript, Vite | stable | Renderer UI |
| 3D | `three`, `@react-three/fiber`, `@react-three/drei` | stable | 3D scene |
| Avatar | `@pixiv/three-vrm` | stable VRM 1.0-capable | VRM loading/expressions/lookAt |
| Motion | Framer Motion | stable | UI transitions/holographic motion |
| State | Zustand | stable | UI/session state |
| Backend | FastAPI, Uvicorn, Pydantic v2 | stable | API/WS/orchestration |
| AI SDK | `google-genai` (Python) | current | Gemini API/Live integration |
| DB | PostgreSQL 16+, pgvector, SQLAlchemy 2, Alembic, `asyncpg` | stable | Persistence + vector memory |
| Vision | `@mediapipe/tasks-vision`, OpenCV (optional) | stable | Face landmarks/cues; OpenCV only where needed |
| Automation | PyAutoGUI, Playwright, `mss`, `pywin32` (as needed) | stable | Permissioned desktop/browser automation |
| Audio | Web Audio API, AudioWorklet; WebRTC where appropriate | browser/Electron | Capture/playback; WebRTC optional |
| Quality | pytest, ruff, mypy, Vitest, Playwright test, ESLint, Prettier | stable | Testing/linting |
| Tooling | Git, VS Code | — | Dev |

> Confirm licences and exact versions in Phase 1. Do not add frameworks without a clear need.

## 4. Electron requirements

| Area | Requirement |
|---|---|
| Process model | Main process (OS/window lifecycle), preload (minimal bridge), renderer (React UI) |
| Security defaults | `contextIsolation: true`, `nodeIntegration: false`, `sandbox: true` where feasible, `enableRemoteModule: false` (not used) |
| IPC | Allowlisted channels only; request/response schemas validated; no generic "run anything" channel |
| Windows | Main window + optional floating assistant window; frameless/transparent only if performance/stability acceptable |
| Tray | Show/hide, mic mute, quit, status indicator |
| Shortcuts | Global shortcuts for mic toggle/push-to-talk (configurable; fail safely on conflicts) |
| Background | App can remain in tray; no hidden mic/camera capture |
| Packaging | Electron Builder/Forge decision in Phase 10 (pick one; document) |
| Updates | Auto-update optional post-v1; if enabled, signed releases only |

## 5. VRM / avatar requirements

| Area | Requirement |
|---|---|
| Format | VRM 1.0 preferred (VRM 0.x acceptable if tooling requires, with documented conversion) |
| Presentation | Half-body avatar, front-facing companion framing |
| Identity | Must match finalized Lisa reference direction (face/hair/eyes/outfit/beauty mark) |
| Rig | Humanoid bones including head/neck/eyes/jaw; usable `lookAt` |
| Expressions/blendshapes | Support for neutral/happy/sad/relaxed/surprised and custom thinking; lip-sync viseme/mouth shapes (`aa/ih/ou/ee/oh` or equivalent mapped set) |
| Materials | MToon/anime-friendly materials; stable in Three.js/three-vrm |
| Performance | ≤ 2K textures preferred, optimized mesh, load < 3 s locally |
| Licensing | Model/art must be owned or properly licensed; record in `docs/ASSETS.md` |

## 6. External services

| Service | Use | Cost note | Required for MVP |
|---|---|---|---|
| Gemini API / Live API | LLM + real-time voice | Free tier exists but limits/region/data-use terms must be verified in AI Studio; free-tier content may be used to improve products (per Google terms) | Yes |
| Gemini embedding/text models | Memory extraction/embeddings/fallback | Verify availability/pricing/free-tier status before Phase 8 | Phase 8 |
| OpenAI Realtime API | Optional provider | Paid (verify current pricing) | No |
| Web search API | Optional | Not required; can open browser search URL in v1 | No |

## 7. Performance and latency requirements

| Metric | Target | Measured at |
|---|---|---|
| Mic capture to upload/start | < 50 ms | renderer/backend |
| End of user speech → first assistant audio | **≤ 1.5 s** typical (stretch 1.0 s) | end-to-end |
| Barge-in stop | **≤ 500 ms** | renderer playback |
| Lip-sync lag | ≤ 80 ms | renderer |
| Avatar frame rate | ≥ 30 FPS (target 60) on RTX 3050 4 GB | renderer |
| Face cue inference | ≥ 15 FPS, off main thread | worker |
| Memory retrieval (top-5) | < 150 ms | backend |
| Tool confirmation card render | < 200 ms | UI |
| Cold start (app ready) | < 10 s dev target / packaged TBD | desktop |

## 8. Compatibility

| Area | Supported | Notes |
|---|---|---|
| OS | Windows 11 primary | Windows 10 best-effort later |
| Dev browser mode | Chrome/Edge latest | Used for early UI development/debugging |
| Desktop runtime | Electron (Chromium) | Final product shell |
| Audio | 16 kHz mono PCM16 capture target (confirm provider) | AudioWorklet required |
| GPU | WebGL2 required | WebGPU optional |
| Mobile | Not supported v1 | — |

## 9. Protocol requirements (renderer ↔ local backend)

Default local transport: WebSocket `/ws/session` on `127.0.0.1`. Binary = audio; text = JSON events. Electron preload may proxy/bridge, but protocol semantics remain the same.

| Direction | Frame | Purpose |
|---|---|---|
| C→S | binary | PCM16 mono mic chunks |
| C→S | `session.start` | start session/config |
| C→S | `mic.state` | mute/unmute |
| C→S | `cue` | coarse vision cue (P1) |
| C→S | `tool.decision` | allow/deny |
| S→C | binary | assistant audio |
| S→C | `transcript` | captions |
| S→C | `expression` | avatar expression hint |
| S→C | `interrupted` | flush playback |
| S→C | `tool.request` | permission card |
| S→C | `memory.used` | transparency |
| S→C | `error` | user-safe error |

Protocol versioned (`v:1`) and schema-validated.

## 10. Security requirements (summary)

| ID | Requirement |
|---|---|
| SR-1 | API keys only in backend env/OS credential store; never renderer/Electron bundle |
| SR-2 | Backend binds 127.0.0.1 by default; local WS requires token + origin/context checks |
| SR-3 | Camera/mic explicit consent, visible indicators, hard-stop |
| SR-4 | No arbitrary shell; typed tool registry only |
| SR-5 | Destructive actions require confirmation every time |
| SR-6 | File tools confined to approved workspace root with path canonicalization |
| SR-7 | Append-only audit log |
| SR-8 | Prompt injection defense: untrusted content cannot authorize tools |
| SR-9 | Electron hardened (context isolation, no nodeIntegration, restricted preload IPC) |

## 11. Observability and error handling

| Concern | Requirement |
|---|---|
| Logging | JSON logs with `session_id`; redact secrets/audio/raw frames |
| Metrics (dev) | Turn latency, reconnect count, quota errors, FPS, memory usage |
| Errors | Provider errors mapped to friendly UI messages; auto-retry with backoff |
| Crash handling | Renderer/backend crashes surfaced; app recovers to safe idle state |

## 12. Testing requirements

| Level | Tooling | Scope |
|---|---|---|
| Unit | pytest, Vitest | tool policy, path guard, memory filters, protocol, expression mapping, IPC validators |
| Integration | pytest + fake provider | full turn, reconnect/resume, tool confirmation flow |
| E2E | Playwright/Electron test harness | launch, mic toggle, transcript, permission card, kill switch |
| Manual | checklist | lip-sync feel, interruption, avatar identity/expressions, Windows tray/shortcut UX |
| Security | scripted tests | IPC abuse, path traversal, prompt injection, unconfirmed destructive call, key leak scan |

## 13. Capacity / limits to design around

| Limit | Value | Source/status |
|---|---:|---|
| Live audio-only session (no compression) | 15 min | Google docs (verify current) |
| Live audio+video session (no compression) | 2 min | Google docs (verify current) |
| Live connection lifetime | ~10 min | Google docs (verify current) |
| Resumption token validity | 2 h | Google docs (verify current) |
| Free-tier RPM/RPD | project-specific | Must check AI Studio |

**Design consequence:** use audio-first Live sessions; keep vision local/on-device; implement compression + resumption from the start.
