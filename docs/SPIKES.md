# Lisa — SPIKES.md

Short experiments and decisions that affect later phases.

## Phase 3 — Audio formats

| Question | Decision | Evidence |
|---|---|---|
| Capture format | 16 kHz, mono, PCM16 in 100 ms chunks | TRD target + Gemini Live input spec |
| Playback format | 24 kHz, mono, PCM16 from Gemini Live | Official Live Interactions wire events |
| Browser capture API | AudioWorklet, not ScriptProcessor | TRD TR-2 |
| Browser playback API | Web Audio `AudioBufferSourceNode` queue | Local playback queue with interrupt flush |
| Local transport | Existing `/ws/session`, binary frames for audio | TRD §9 |

## Phase 3 — Expression tags

| Question | Decision | Evidence |
|---|---|---|
| Should v1 rely on model-emitted `[expr:...]` tags? | No. Keep as optional spike only. | Architecture §7 prefers tags when reliable, but reliability is unproven. |
| Fallback for Phase 6 | Explicit `set_expression` state from local emotion/voice events. | Architecture §7. |
| Phase 3 requirement | Emit transcript/status/interrupted events only; no avatar expression contract yet. | Phase 6 owns VRM expression system. |

## Phase 3 — Provider boundary

| Question | Decision |
|---|---|
| Connect browser directly to Gemini? | No for MVP. Browser ↔ local backend ↔ Gemini Live. |
| Why? | Keep long-lived API key on backend; preserve one local protocol for Electron. |
| Cost of decision | Slight extra hop; acceptable on localhost for Phase 3. |
| Future option | Ephemeral tokens + browser WebRTC can be evaluated after Electron shell is stable. |
