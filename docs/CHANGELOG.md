# CHANGELOG.md — Lisa Documentation Revision

**Date:** 2026-12-19  
**Scope:** Documentation revision only (no application code, no migrations, no scaffolding).  
**Requested outcome:** Update existing JARVIS docs into one coherent plan for **Lisa**, a Windows desktop AI companion.

## Summary of changes

### 1) Product identity and framing
- **Renamed the product from JARVIS to Lisa** across all documents.
- Reframed the product from a local browser-first assistant to a **Windows desktop AI companion application** with a futuristic holographic interface and a living anime-style 3D presence.
- Preserved the core promise: real-time voice, emotion-aware (ask-not-assume) behavior, long-term memory, and safe computer automation.

### 2) Character / avatar direction (major addition)
- Replaced generic "3D female avatar" guidance with a **specific anime character visual direction** based on the owner-provided reference images (3 reference views described in Design/Research).
- Defined the canonical identity traits: soft delicate anime facial structure, large expressive grey-brown eyes, dark navy/black layered hair with front bangs (short-to-medium), soft anime skin shading, elegant black outfit, subtle beauty mark beneath the eye, calm/gentle/intelligent presence.
- Specified presentation as a **half-body 3D avatar** with consistent facial identity across expressions.
- Added an explicit avatar pipeline: **VRoid Studio → Blender → VRM → Three.js → React Three Fiber → VRM expression system → animation system**.
- Added realism notes: VRoid is suitable for base creation; Blender is expected for identity-matching facial/hair/outfit refinement, materials, and expression/blendshape cleanup.

### 3) Desktop application architecture (major addition)
- Added **Electron** as the Windows desktop shell (main process, preload, renderer).
- Defined Electron responsibilities: desktop windows, floating assistant window, system tray, global shortcuts, background execution, desktop integration, safe OS bridges.
- Kept **React + TypeScript + Vite + Three.js + React Three Fiber + Zustand + Framer Motion** for the renderer UI.
- Kept **Python + FastAPI + WebSockets** as the local backend/AI-orchestration layer.
- Documented dev-vs-prod mode: browser used for early UI development/debugging; Electron packaging after core functionality is stable.

### 4) Electron security architecture (major addition)
- Added secure Electron rules: **context isolation enabled, nodeIntegration disabled, sandbox on where feasible, secure preload scripts, restricted IPC allowlist, explicit permission management, secure API key handling, input validation, permission-based desktop automation**.
- Clarified that the React renderer never gets direct Node.js access; desktop capabilities flow through audited preload/IPC bridges.
- Kept the “no arbitrary shell / typed tools / confirm destructive actions” model.

### 5) Development strategy / roadmap revision
- Replaced the previous 10-phase plan with the finalized 11-phase plan:
  1. Foundation
  2. AI Brain
  3. Voice Engine
  4. Anime Character Creation
  5. 3D Avatar Integration
  6. Avatar Animation
  7. Emotion Awareness
  8. Memory
  9. Computer Automation
  10. Electron Integration
  11. Final Optimization
- Kept realistic milestones and preserved the MVP concept (usable voice+avatar companion before full desktop automation/packaging polish).

### 6) Technology validation and stack updates
- **Added:** Electron, Framer Motion, PyAutoGUI, Playwright (automation), OpenCV (where required for vision utilities), VRoid Studio/Blender/VRM toolchain.
- **Retained:** React, TypeScript, Vite, Three.js, React Three Fiber, Zustand, Python, FastAPI, WebSockets, Gemini API, Gemini Live API, OpenAI Realtime API (optional future), MediaPipe, PostgreSQL, pgvector, SQLAlchemy, Web Audio API.
- **Clarified:** WebRTC is optional/targeted (e.g., future transport/media scenarios), not required for the local desktop MVP; WebSockets remain the default local control/audio bridge.
- Added hardware-aware notes for a **16 GB RAM / RTX 3050 4 GB** Windows laptop (VRM texture/poly budgets, worker-based vision, no local LLM requirement).

### 7) Security/privacy updates
- Added Electron/IPC threat controls, desktop permission boundaries, API key storage guidance (env/OS credential store, never renderer bundle), and automation confirmation rules.
- Preserved camera/mic privacy rules, on-device vision, memory controls, prompt-injection defenses, and audit logging.

## Architectural decisions modified

| Decision | Before | After | Why |
|---|---|---|---|
| Product form | Local browser app (localhost UI) | Windows desktop app (Electron shell) with browser used only in early dev | Final product should feel like a desktop companion; Electron provides tray/shortcuts/floating window/background integration |
| Name | JARVIS | Lisa | Finalized product identity |
| Avatar spec | Generic 3D female VRM avatar | Specific anime-style female identity from reference images, half-body | Consistent recognizable character is a core product requirement |
| Avatar pipeline | Generic VRM loading | VRoid Studio → Blender → VRM → Three.js → R3F → VRM expressions → animation | Makes character creation realistic and tool-specific |
| Frontend runtime | Browser renderer only | Electron renderer + secure preload/IPC; no direct Node in React | Desktop capabilities require OS integration with strict security |
| Automation scope | Python typed tools (local server) | Same typed-tool model, expanded to desktop/browser automation via PyAutoGUI/Playwright with explicit permissions | Supports real desktop companion workflows while keeping safety controls |
| Packaging milestone | Not explicit / later | Explicit Phase 10 Electron integration after core is stable | Reduces risk; debug UI in browser first, then package |

## Technologies added
- **Electron** — Windows desktop shell, windows/tray/shortcuts/background integration.
- **Framer Motion** — UI animation/motion for holographic desktop interface.
- **PyAutoGUI** — Windows desktop automation (permissioned).
- **Playwright** — browser/app automation where appropriate (permissioned).
- **OpenCV** (where required) — camera/vision utility support alongside MediaPipe.
- **VRoid Studio** — initial anime character creation.
- **Blender** — advanced character refinement, rig/material/expression cleanup.

## Existing technologies retained
- React, TypeScript, Vite, Three.js, React Three Fiber, Zustand.
- Python, FastAPI, WebSockets.
- Gemini API / Gemini Live API (primary), OpenAI Realtime API (optional future).
- MediaPipe (on-device vision), Web Audio API.
- PostgreSQL, pgvector, SQLAlchemy.
- VRM/three-vrm avatar runtime.

## Notes / validation cautions
- Gemini free-tier limits, region availability, and Live audio/video behavior must be verified in AI Studio/docs at implementation time (do not assume free quotas).
- OpenAI Realtime is treated as optional/paid unless official pricing changes.
- VRoid may not reproduce every reference detail exactly; Blender is the expected fallback for final identity match.
- Electron adds attack surface; the security doc mandates context isolation, disabled nodeIntegration, minimal preload IPC, and audited desktop-automation permissions.
