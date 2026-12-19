# Lisa — Research.md

**Status:** v1.1 (revised) · 2026-12-19  
**Purpose:** Evidence-informed rationale for Lisa's architecture and technology choices.  
**Rule:** items marked ⚠️ must be re-verified against current official docs before implementation/release.

## 0. Evidence tags

| Tag | Meaning |
|---|---|
| ✅ | Confirmed in prior official-doc review used by this project / stable engineering fact |
| ⚠️ | Needs re-verification on current official docs (pricing, limits, versions, policies) |
| 🧮 | Estimate/engineering inference |

## 1. Product-direction research conclusion

The target is a **Windows desktop AI companion** (not a browser-only chatbot). This requires:
- real-time voice interaction,
- a persistent visual character,
- local OS integration (windows/tray/shortcuts/automation),
- strong local privacy/security controls.

**Conclusion:** keep a web-tech UI for speed of iteration, but ship inside **Electron** and keep privileged operations behind secure IPC and a local backend.

## 2. VRoid Studio vs Blender (character pipeline)

| Criterion | VRoid Studio | Blender |
|---|---|---|
| Best for | Fast anime base creation (face/hair/body/clothing presets) | Precise custom modeling, sculpting, topology, materials, rig fixes |
| Speed | ✅ Very fast for first draft | Slower, higher skill |
| Identity matching (reference photos/art) | ⚠️ Medium: may get close but not exact | ✅ High: can manually match facial details |
| Hair/outfit customization | Good presets; limited for very specific looks | ✅ Full control |
| Expression/blendshape cleanup | Limited | ✅ Full control |
| VRM workflow | Strong starting point | Strong for refinement/export prep |

**Decision (adopted):** VRoid Studio for initial base + Blender for refinement.  
**Reason:** the Lisa reference requires specific facial identity (grey-brown eyes, delicate face, navy/black layered bangs, beauty mark, elegant black outfit) that is unlikely to be perfectly matched by presets alone.

### Practical risks
- VRoid-to-VRM exports can need blendshape/viseme cleanup in Blender/Unity toolchains ⚠️.
- Hair clipping and material translation into Three.js/three-vrm need testing ⚠️.
- Keep one canonical "identity sheet" from the 3 reference images before modeling.

## 3. VRM compatibility and expression systems

| Topic | Finding | Impact |
|---|---|---|
| VRM format | VRM is a glTF-based humanoid avatar format; VRM 1.0 is the modern target ⚠️ | Prefer VRM 1.0 export path |
| three-vrm | `@pixiv/three-vrm` supports VRM loading/expressions/lookAt in Three.js ✅/⚠️ version-specific | Use for renderer avatar control |
| Expressions | VRM expression presets can map to Lisa states (neutral/happy/sad/relaxed/surprised) | Supports PRD expression set |
| Lip sync | Requires mouth/viseme blendshapes or mapped jaw/mouth shapes | Must verify during Phase 4 |
| Eye tracking | Needs eye bones and lookAt rig; quality depends on model rig | Validate in VRM test before integration |

**Decision:** use VRM as the runtime avatar format. Require a rig checklist (humanoid bones, eye bones, lookAt, mouth shapes, expression presets).

## 4. Electron vs browser-only architecture

| Criterion | Browser-only | Electron desktop |
|---|---|---|
| Install/feel | Tab/app URL | Native desktop app |
| Tray/global shortcuts | Limited/no (OS-level) | ✅ Native support |
| Floating assistant window | Limited | ✅ Full control |
| Background behavior | Browser-dependent | ✅ App-managed |
| OS automation integration | Hard/unsafe | ✅ Possible with controlled backend/IPC |
| Security surface | Web-only | Larger surface (must harden) |
| Performance cost | Lower | Higher (Chromium runtime) |

**Decision:** Electron for final product; browser dev mode for early UI iteration.  
**Reason:** desktop companion UX requires OS-level affordances. Security cost is manageable with strict architecture.

## 5. Gemini / OpenAI capability and cost notes (verify before build)

### Gemini (primary)
- Gemini API / Gemini Live are suitable for low-latency conversational voice and text orchestration ⚠️ verify current model IDs/limits.
- Live sessions have connection/session duration constraints; design must include reconnect/resumption/compression ✅ (per prior official docs, re-verify).
- Free-tier availability/quotas are account/project/region-specific and change over time ⚠️.
- Free-tier data-use policy may allow content use for product improvement; paid tier terms differ ⚠️ verify current policy.

### OpenAI (optional)
- Realtime API is a viable alternative provider for voice conversations ⚠️ verify current models/pricing.
- Typically paid; do not assume free tier.

**Decision:** Gemini primary; provider abstraction mandatory; OpenAI optional adapter later.

## 6. Desktop automation stack

| Tool | Role | Caution |
|---|---|---|
| PyAutoGUI | Desktop keyboard/mouse/window automation | Dangerous if unconstrained; must be permissioned and allowlisted |
| Playwright | Browser automation | Scope to approved tasks/domains; no arbitrary script execution |
| Python subprocess (controlled) | Open known apps | No `shell=True` with model text; allowlist only |

**Decision:** use typed tools + policy + confirmations + audit log. No arbitrary shell.

## 7. Vision stack

| Tool | Role |
|---|---|
| MediaPipe Face Landmarker | On-device landmarks/blendshapes for coarse cues and gaze signals |
| OpenCV (optional) | Camera utilities/preprocessing where needed |

**Decision:** on-device only. No raw frame upload/storage. Emotion outputs are coarse cues, never diagnoses.

## 8. Memory stack

| Tool | Role |
|---|---|
| PostgreSQL | Durable structured storage |
| pgvector | Semantic memory retrieval |
| SQLAlchemy/Alembic | ORM/migrations |

**Decision:** local PostgreSQL + pgvector. User controls memory visibility and deletion.

## 9. Laptop feasibility (16 GB RAM / RTX 3050 4 GB)

🧮 Feasibility is good with constraints:
- one VRM avatar only, optimized textures/mesh
- no local LLM
- on-device vision in worker
- disable heavy post effects on low-performance mode
- keep Electron windows minimal (avoid multiple heavy renderer windows)

## 10. Final technology decisions

| Technology | Status | Why |
|---|---|---|
| Electron | Added | Desktop shell/tray/shortcuts/floating window |
| React + TS + Vite | Retained | Fast UI dev and maintainable renderer |
| Three.js + R3F + three-vrm | Retained | Real-time 3D VRM avatar |
| FastAPI (Python) | Retained | Local orchestration, tools, AI integration |
| Gemini API/Live | Retained (primary) | Voice+LLM capability; verify limits/cost |
| OpenAI Realtime | Optional | Future provider option |
| PostgreSQL + pgvector | Retained | Memory + structured storage |
| MediaPipe (+ OpenCV optional) | Retained/extended | On-device cues |
| PyAutoGUI + Playwright | Added | Desktop/browser automation |
| Framer Motion | Added | UI motion |

## 11. Re-verification checklist (before coding)

- [ ] Gemini current model IDs, Live limits, pricing, free-tier policy, region availability
- [ ] OpenAI Realtime current pricing/model availability
- [ ] three-vrm version compatibility with chosen VRM export
- [ ] VRoid/Blender VRM export path for expressions/visemes
- [ ] Electron security defaults for chosen Electron version
- [ ] PyAutoGUI/Playwright permissions and safe operation boundaries on Windows 11
- [ ] PostgreSQL + pgvector Windows install path (native vs Docker)
