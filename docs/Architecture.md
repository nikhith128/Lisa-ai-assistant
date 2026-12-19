# Lisa — Architecture.md

**Status:** v1.1 (revised) · 2026-12-19 · Desktop-first architecture (Electron + local FastAPI + React renderer)

## 1. Architectural decisions (summary)

| # | Decision | Alternatives considered | Reason |
|---|---|---|---|
| AD1 | **Windows desktop app using Electron** | Browser-only web app | Final product needs tray, global shortcuts, floating window, native desktop integration |
| AD2 | **Secure Electron split: main / preload / renderer** | Node enabled in renderer | Prevents direct OS access from UI; reduces XSS-to-RCE blast radius |
| AD3 | **Local FastAPI backend as AI/orchestration core** | Put all logic in Electron main or renderer | Keeps Python ecosystem (AI/tools/vision/db), clear boundaries, testable services |
| AD4 | **WebSocket localhost bridge (renderer/backend)** | IPC-only for all streaming | WS is simple for binary audio streaming; IPC used for desktop-native controls |
| AD5 | **Gemini Live/API primary, provider interface** | Hard-code Gemini | Avoid lock-in; supports fallback/optional OpenAI |
| AD6 | **Vision on-device** | Send camera frames to cloud | Privacy + latency + Live audio-video limits |
| AD7 | **Typed tool registry + policy broker** | Model-generated shell commands | Core safety requirement |
| AD8 | **VRM avatar pipeline (VRoid → Blender → VRM → R3F)** | Generic model, Live2D-only | Matches 3D anime companion requirement and controllable expressions |
| AD9 | **PostgreSQL + pgvector** | SQLite now/migrate later | One store for structured data + semantic memory |

## 2. High-level system architecture

```mermaid
flowchart LR
  subgraph Desktop["Windows Desktop (Electron)"]
    subgraph Main["Main Process"]
      WIN["Window Manager<br/>(main/floating)"]
      TRAY["Tray + Shortcuts"]
      IPCM["Secure IPC Handlers"]
      PERM["Permission Gate + Audit bridge"]
    end
    subgraph Preload["Preload (contextBridge)"]
      BR["Minimal API bridge<br/>(allowlisted channels)"]
    end
    subgraph Renderer["Renderer (React + TS + Vite)"]
      UI["Holographic UI"]
      AV["Avatar (R3F + three-vrm)"]
      AUD["AudioWorklet I/O"]
      VIS["Vision Worker<br/>(MediaPipe/OpenCV)"]
      STATE["Zustand Store"]
    end
  end

  subgraph Backend["Local Backend (FastAPI, 127.0.0.1)"]
    WS["Session Gateway (WebSocket)"]
    ORCH["Conversation Orchestrator"]
    PROV["Provider Adapters"]
    MEM["Memory Service"]
    TOOLS["Tool Registry + Policy"]
    AUDIT["Audit Log"]
  end

  DB[("PostgreSQL + pgvector")]
  GEM["Gemini API / Live API"]
  OAI["OpenAI Realtime (optional)"]
  OS["Windows / Apps / Browser / Files"]

  UI <--> BR
  BR <--> IPCM
  WIN --- IPCM
  TRAY --- IPCM
  AUD <-->|PCM/audio WS| WS
  UI <-->|JSON events WS| WS
  VIS -->|coarse cues only| UI
  WS <--> ORCH
  ORCH <--> PROV
  PROV <--> GEM
  PROV -.-> OAI
  ORCH <--> MEM
  MEM <--> DB
  ORCH <--> TOOLS
  TOOLS --> OS
  TOOLS --> AUDIT
  AUDIT --> DB
  IPCM <--> PERM
```

## 3. Electron desktop architecture

```mermaid
flowchart TB
  M["Main Process"] --> W1["Main Window (Lisa stage)"]
  M --> W2["Floating Widget Window (optional)"]
  M --> T["System Tray"]
  M --> G["Global Shortcuts"]
  M --> S["Safe OS services<br/>(dialogs, path pickers, app launch bridge)"]
  M --> P["Preload scripts"]
  P --> R["Renderer (no Node.js APIs)"]
  R -->|invoke(channel, payload)| P
  P -->|validated IPC| M
```

### 3.1 Main process responsibilities
- Create/manage windows (main, floating, settings).
- Register tray menu and global shortcuts.
- Enforce desktop permission gates and confirmations for privileged actions.
- Own secrets access (OS credential store/env) where appropriate.
- Start/monitor local backend process in packaged mode (or attach in dev mode).

### 3.2 Preload responsibilities
- Expose a **small, allowlisted** API via `contextBridge`.
- Validate request shape/client-side constraints before invoking IPC.
- Never expose raw `ipcRenderer`, `fs`, `child_process`, or Node primitives.

### 3.3 Renderer responsibilities
- Render holographic UI and VRM avatar.
- Handle mic/camera UI state and user interactions.
- Run audio capture/playback and vision worker.
- Communicate with backend via localhost WS (and/or preload bridge for desktop actions).

## 4. Frontend (renderer) architecture

```mermaid
flowchart TB
  subgraph Pages
    Home["Companion Stage"]
    Mem["Memory Panel"]
    Audit["Audit/Activity Panel"]
    Set["Settings / Privacy"]
  end
  subgraph Features
    Voice["voice/ (mic, playback, VAD UI)"]
    Avatar["avatar/ (VRM loader, expressions, lipsync, gaze)"]
    Vision["vision/ (worker, cue mapper)"]
    Perm["permissions/ (confirm cards)"]
    Desktop["desktop/ (window/tray/shortcut controls)"]
  end
  subgraph Core
    Store["state (Zustand)"]
    Net["net/ (ws client, protocol types)"]
    IPC["ipc/ (typed preload client)"]
  end
  Pages --> Features --> Core
```

| Module | Responsibility |
|---|---|
| `voice/` | Mic permission, AudioWorklet capture, playback queue, interruption flush, meters |
| `avatar/` | VRM load, idle/blink/gaze/head motion, expression blending, lip sync |
| `vision/` | Worker-based face landmarks/blendshapes, smoothing, coarse cue mapping |
| `permissions/` | Render tool requests and collect explicit decisions |
| `desktop/` | Window mode, tray actions, shortcuts, desktop status |
| `core/net` | WS reconnect, typed protocol, binary audio framing |
| `core/ipc` | Typed allowlisted desktop bridge calls |

## 5. Backend architecture

```mermaid
flowchart TB
  API["api/ (FastAPI REST + WS)"] --> CORE
  subgraph CORE["core/"]
    ORCH["orchestrator"]
    PERSONA["persona/prompt builder"]
    EXPR["expression tag parser"]
  end
  CORE --> PROVIDERS["providers/ (gemini_live, gemini_text, cascaded, openai_realtime)"]
  CORE --> MEMORY["memory/ (extract, embed, retrieve, filters)"]
  CORE --> TOOLING["tools/ (registry, policy, builtins)"]
  TOOLING --> AUDIT["audit/"]
  MEMORY --> DBM["db/ (models, migrations)"]
  AUDIT --> DBM
```

**Rules**
- `api/` knows no vendor-specific Gemini details.
- `providers/` know no Electron/desktop UI details.
- `tools/builtins/*` may touch OS APIs; everything else goes through registry/policy.
- Cross-module contracts are typed (Pydantic models / interfaces).

## 6. AI architecture (provider-independent)

```mermaid
classDiagram
  class SpeechProvider {
    <<interface>>
    +connect(config, resume_handle)
    +send_audio(pcm)
    +send_text(text)
    +send_tool_result(call_id, result)
    +events() AsyncIterator~ProviderEvent~
    +close()
  }
  class GeminiLiveProvider
  class CascadedProvider
  class OpenAIRealtimeProvider
  SpeechProvider <|.. GeminiLiveProvider
  SpeechProvider <|.. CascadedProvider
  SpeechProvider <|.. OpenAIRealtimeProvider
```

Neutral event types: `AudioOut`, `TranscriptDelta`, `Interrupted`, `ToolCall`, `GoAway`, `ResumeHandle`, `ProviderError`.

Expression channel strategy: prefer model-emitted tags (e.g. `[expr:smile]`) when reliable; fallback to a zero-risk `set_expression` tool call. Final choice after Phase 3/6 spike.

## 7. Voice pipeline

```mermaid
sequenceDiagram
  participant U as User
  participant R as Renderer
  participant B as FastAPI Backend
  participant G as Gemini Live
  U->>R: speaks
  R->>B: PCM16 chunks (WS)
  B->>G: audio stream
  G-->>B: audio + transcripts/tool events
  B-->>R: audio + JSON events
  R->>R: play audio, drive lipsync, animate avatar
  U->>R: interrupts
  B-->>R: interrupted
  R->>R: flush playback queue, close mouth
  G-->>B: GoAway
  B->>G: reconnect with resumption handle
```

## 8. Vision / emotion cue pipeline

```mermaid
flowchart LR
  CAM["Camera (opt-in)"] --> W["Worker: Face Landmarker"]
  W --> BS["Blendshapes + head pose"]
  BS --> SM["Smoothing / calibration"]
  SM --> MAP["Cue mapper (coarse, low-confidence)"]
  MAP -->|"cue label + confidence"| ORCH["Orchestrator context"]
  BS --> GAZE["Avatar gaze/head target"]
  ORCH --> PROMPT["Prompt context: uncertain cue only"]
```

Rules: no raw frames leave worker; no frame persistence; confidence capped; rate-limited cue updates; Lisa asks, never asserts.

## 9. Memory architecture

```mermaid
flowchart TB
  T["Turns/transcripts"] --> X["Extractor (post-turn/session)"]
  X --> F["Secret/PII filter"]
  F --> E["Embed"]
  E --> DB[("memories + vectors")]
  Q["Current turn"] --> R["Semantic retrieve top-k + rerank"]
  DB --> R
  R --> C["Context injection (small, relevant)"]
  R --> UI["memory.used transparency event"]
```

Memory types: fact, preference, project, summary, instruction. User can view/edit/delete/export/delete-all.

## 10. Automation architecture

```mermaid
flowchart LR
  M["Model tool call"] --> V["Schema validate"]
  V --> P["Policy/risk/path checks"]
  P -->|auto-allowed low risk| X["Execute"]
  P -->|needs consent| U["Permission card in UI"]
  U -->|Allow| X
  U -->|Deny/timeout| D["Return denied"]
  X --> A["Append-only audit log"]
  D --> A
  X --> R["Tool result to model"]
```

Risk tiers: 0 pure, 1 read, 2 write, 3 destructive/out-of-scope (ask every time), not implemented (arbitrary shell/registry edits/credential access). 

## 11. Database architecture

```mermaid
erDiagram
  USER_SETTINGS ||--o{ SESSIONS : has
  SESSIONS ||--o{ TURNS : contains
  SESSIONS ||--o{ MEMORIES : sourced_from
  MEMORIES ||--o{ MEMORY_USE : referenced_by
  SESSIONS ||--o{ AUDIT_LOG : produces
  USER_SETTINGS {
    int id PK
    json privacy
    json persona
    text workspace_root
  }
  SESSIONS {
    uuid id PK
    timestamptz started_at
    text provider
    text summary
  }
  TURNS {
    bigint id PK
    uuid session_id FK
    text role
    text text
    timestamptz at
  }
  MEMORIES {
    uuid id PK
    text kind
    text content
    vector embedding
    real importance
    uuid source_session FK
    timestamptz created_at
  }
  MEMORY_USE {
    bigint id PK
    uuid memory_id FK
    bigint turn_id FK
  }
  AUDIT_LOG {
    bigint id PK
    uuid session_id FK
    timestamptz at
    text tool
    json args
    text risk
    text decision
    text outcome
  }
```

## 12. Desktop window management

| Window | Purpose | Notes |
|---|---|---|
| Main window | Full companion stage + panels | Default launch window |
| Floating widget | Small always-on-top avatar/mic control | Optional; same renderer route/mode |
| Settings window/modal | Privacy, permissions, providers, devices | Can be modal or routed panel |
| Permission prompt | Tool confirmation | Must be visible and focusable; no silent approval |

## 13. Suggested folder structure

```text
Lisa/
├── docs/                         # project docs
├── config/
│   ├── providers.yaml
│   ├── persona.md
│   └── tools.yaml
├── apps/
│   └── desktop/                  # Electron main/preload + packaging
│       ├── src/main/
│       ├── src/preload/
│       └── package.json
├── web/                          # React renderer (browser-dev + Electron renderer)
│   ├── src/
│   │   ├── app/
│   │   ├── features/ (voice/avatar/vision/memory/permissions/desktop)
│   │   ├── core/ (state/net/ipc/protocol)
│   │   └── ui/
│   └── public/avatars/
├── server/                       # FastAPI backend
│   ├── pyproject.toml
│   └── lisa/
│       ├── api/
│       ├── core/
│       ├── providers/
│       ├── memory/
│       ├── tools/
│       ├── audit/
│       ├── db/
│       └── settings.py
├── scripts/
└── .env.example
```

## 14. Component responsibilities

| Component | Owns | Must NOT |
|---|---|---|
| Electron main | windows/tray/shortcuts/privileged OS bridge | contain AI reasoning or renderer UI logic |
| Preload | allowlisted typed bridge | expose raw Node APIs |
| Renderer | UI/avatar/audio/vision UX | access Node/OS directly |
| Session gateway | WS lifecycle/auth/framing | execute tools or vendor logic |
| Orchestrator | turn state, reconnect, context assembly | call OS APIs directly |
| Provider adapter | vendor translation | know tool policy/memory rules |
| Tool policy | validation, risk, confirmation, audit | trust model output |
| Memory service | extract/store/retrieve/filter | grant permissions |
