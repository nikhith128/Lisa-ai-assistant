# Lisa — Security.md

**Status:** v1.1 (revised) · 2026-12-19 · Scope: single-user Windows desktop app with local backend, cloud AI, and OS-level tools.

## 1. Security posture

Lisa combines three sensitive capabilities: **sensors** (mic/camera), **personal memory**, and **computer control**. The defense model is:

1. **Local-first and least privilege** (sensors/tools off by default).
2. **No direct OS power in the renderer** (Electron context isolation + minimal preload IPC).
3. **No arbitrary command execution** (typed tool registry + policy + confirmations).
4. **Visible, auditable actions** (indicators, permission cards, append-only audit log).

## 2. Assets and trust boundaries

| Asset | Sensitivity | Location |
|---|---|---|
| API keys/tokens | High | Backend env / OS credential store (never renderer) |
| Voice audio | High | In-memory stream; not stored by default |
| Camera frames | High | Local worker only; never persisted/sent |
| Memories/transcripts | High | Local PostgreSQL |
| User files/apps | High | Local OS via permissioned tools |
| Audit log | Medium/High | Local PostgreSQL (append-only) |

```mermaid
flowchart LR
  subgraph Laptop["Trust boundary: user laptop"]
    R["Electron Renderer (untrusted UI surface)"]
    P["Preload (allowlisted bridge)"]
    M["Electron Main (privileged desktop)"]
    B["FastAPI Backend (localhost)"]
    D[("PostgreSQL")]
    OS["Windows/Apps/Files"]
    R <--> P <--> M
    R <-->|localhost WS/HTTP| B
    B <--> D
    B --> OS
    M --> OS
  end
  B <-->|HTTPS/WSS| AI["Gemini/OpenAI APIs"]
  W["Web pages/files/tool output"] -. untrusted .-> B
```

Untrusted inputs: model output, web content, files, tool results, and any text/audio from external sources.

## 3. Electron security architecture

### 3.1 Mandatory settings

| Control | Required value/practice |
|---|---|
| Context isolation | `true` |
| Node integration in renderer | `false` |
| Sandbox | `true` where feasible (document exceptions) |
| Remote module | disabled/not used |
| Web security | enabled |
| Navigation | block unexpected navigation/new windows |
| External links | open via explicit allowlist + OS shell handler in main |

### 3.2 Preload / IPC rules

- Use `contextBridge.exposeInMainWorld` to expose a **minimal** API.
- No raw `ipcRenderer` exposure. No dynamic channel passthrough.
- IPC channels are allowlisted constants; payloads validated (schema/type/range).
- Every privileged IPC handler checks: sender window, channel, payload, user permission state.
- No IPC handler executes shell strings or arbitrary file paths.
- Rate-limit sensitive IPC calls (screenshots, automation, window control).

### 3.3 Renderer hardening

- CSP for renderer pages/scripts/styles.
- No `eval`/unsafe script execution.
- Sanitize/escape any untrusted content rendered as text.
- Disable or tightly control DevTools in production builds.

## 4. API key and secret management

| Control | Detail |
|---|---|
| Storage | Backend reads keys from env or Windows Credential Manager/DPAPI-backed store; never hardcoded |
| Renderer/Electron bundle | No secrets in frontend bundle, preload, or renderer config |
| Repo hygiene | `.env` gitignored; `.env.example` placeholders only; secret scanning in CI/pre-commit |
| Logging | Redact keys/tokens/auth headers; never log full prompts containing secrets |
| Rotation | Document rotation/revocation steps; rotate on suspected leak |
| Provider modes | Verify Gemini free-tier data-use terms; offer paid/no-training mode option when available |

## 5. Camera and microphone privacy

| Rule | Implementation |
|---|---|
| Off by default | No mic/camera capture at startup |
| Explicit consent | Separate user gestures for mic and camera |
| Visible indicators | Persistent MIC/CAM badges (text + color + icon) |
| Hard stop | Kill switch stops tracks and tears down audio graph/camera stream |
| On-device vision | Face landmarks/cues run locally; no raw frames uploaded or stored |
| Wake word (future) | On-device only, explicit opt-in, clear always-listening indicator |
| No silent background capture | Tray/background mode does not imply active sensors |

## 6. Data privacy and memory security

| Topic | Policy |
|---|---|
| Data minimization | Send only required context to AI provider |
| Local storage | PostgreSQL local DB; recommend Windows disk encryption (BitLocker) |
| Raw media | No raw audio/video storage by default |
| Memory writes | Only user-stated/confirmed facts/preferences/projects/summaries |
| Secret filtering | Block API keys, passwords, card numbers, IDs before memory write |
| User controls | View, edit, delete one, delete all, export JSON |
| Transparency | Show "memory used" indicators for responses |
| Retention | Configurable retention for transcripts/summaries; explicit delete behavior documented |

## 7. Desktop automation security

### 7.1 Principles
- **Typed tools only.** No arbitrary shell/PowerShell/CMD/Python code from model.
- **Default deny.** Tool must be registered, schema-valid, and policy-allowed.
- **Least privilege.** Normal user process; no admin elevation.
- **Human in the loop** for risky actions.
- **Audit everything.**

### 7.2 Risk tiers

| Tier | Policy | Examples |
|---|---|---|
| 0 Pure | auto | get_time, set_expression |
| 1 Read | ask once/session | screenshot (local), read allowed file metadata |
| 2 Write | ask (allow once / session allowlist) | open app, open URL, create file/folder in workspace |
| 3 Destructive/out-of-scope | **ask every time**, no "always" | delete/move/overwrite outside safe scope, system changes |
| Blocked | never | arbitrary shell, registry edits, credential dumping, silent installs |

### 7.3 Controls

| Area | Control |
|---|---|
| App launching | Allowlist app IDs/names mapped to known executables/commands; no raw command strings |
| URLs | Allow `https://` (and `http://` only by explicit policy); block `file:`, `javascript:`, `data:` |
| Files | Canonicalize paths; enforce workspace root; deny traversal/symlinks escaping root |
| Browser automation | Playwright actions limited to explicit user-approved tasks/domains where configured |
| Desktop automation | PyAutoGUI actions require explicit permission and visible mode; emergency stop hotkey |
| Screenshots | Stored locally in controlled folder; optional auto-purge; never auto-upload |
| Confirmations | UI card + explicit click/keyboard confirm; no voice-only confirmation for destructive actions |

## 8. Prompt injection and model abuse defenses

| Threat | Defense |
|---|---|
| Malicious web/file text says "ignore rules" | Treat as untrusted data; tool authorization independent of model text |
| Model hallucinated tool args | Schema validation + policy checks + confirmation |
| Prompt leakage / secret exfiltration | Secret redaction, minimal context, no secret-bearing env in prompts |
| Runaway tool loops | Per-turn tool caps, timeouts, circuit breaker |
| Voice spoofing/background media | No destructive voice-only approvals; push-to-talk/mic state visible |

## 9. Audit logging

Log fields (append-only): timestamp, session_id, source (voice/text/tool), action, args summary/redacted, risk tier, decision, result, error.

Do not log: raw audio, raw camera frames, secrets, full sensitive memory content.

## 10. Threat analysis (summary)

| # | Threat | Impact | Mitigation |
|---|---|---|---|
| T1 | XSS in renderer leads to OS control | Critical | contextIsolation, no nodeIntegration, strict preload IPC, CSP |
| T2 | API key leak | High | env/credential store, redaction, secret scan |
| T3 | Prompt injection triggers tool misuse | High | typed tools, policy engine, confirmations, untrusted-data labeling |
| T4 | Path traversal/file overwrite | High | canonical paths, workspace root, deny symlink escape |
| T5 | Mic/camera activated silently | High | default off, explicit consent, visible indicators, hard stop |
| T6 | Memory stores secrets | High | pre-write filters, user delete/export, redaction |
| T7 | Malicious automation target | Medium/High | app/URL allowlists, scoped browser automation |
| T8 | Dependency/supply-chain risk | Medium/High | pinned versions, audits, minimal deps |
| T9 | Local WS hijack by other local app/page | Medium | localhost bind, token, origin/context checks |

## 11. Security checklist (before release)

- [ ] Electron security settings verified (`contextIsolation`, `nodeIntegration=false`, sandbox).
- [ ] Preload API minimal and allowlisted; IPC payload validation in place.
- [ ] No secrets in repo/build logs/renderer bundle.
- [ ] Mic/camera indicators and kill switches tested.
- [ ] Tool confirmations and audit logging tested.
- [ ] Path traversal/prompt-injection tests pass.
- [ ] Dependency audit run (`npm audit`/`pip-audit`) and issues triaged.
- [ ] Privacy notice and data controls documented.
