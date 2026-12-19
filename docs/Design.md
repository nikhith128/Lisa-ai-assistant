# Lisa — Design.md

**Status:** v1.1 (revised) · 2026-12-19

## 1. Overall visual direction

**Concept: "Holographic companion instrument."** Lisa should feel like a calm, intelligent anime companion projected into a dark desktop space — not a generic dashboard, not a game HUD, and not a browser chatbot. The avatar is the emotional center; the interface is a restrained glass/hologram layer that supports conversation.

Principles

| # | Principle | In practice |
|---|---|---|
| D1 | **Presence over panels** | Half-body avatar occupies the focal area; idle screen is mostly avatar + atmosphere |
| D2 | **Light, not clutter** | Soft glow, thin hairlines, blur/glass surfaces; no heavy boxed dashboard |
| D3 | **Quiet by default** | Captions, tools, memory, and status appear only when relevant |
| D4 | **One accent at a time** | State is communicated by a clear hue/motion shift |
| D5 | **Honest sensors** | Mic/camera/automation states are always visible and explicit |
| D6 | **Motion = meaning** | Animations communicate listening/thinking/speaking/confirmation |

**Avoid:** generic admin cards, neon rainbow UI, excessive fake telemetry, emoji icons, robotic sci-fi face, generic mascot styling.

## 2. Finalized character direction (from reference images)

The owner provided **3 reference images** (front/angled portrait views) as the primary visual identity reference. These references define the intended look; implementation may be stylized for real-time 3D but must remain recognizable.

Reference files (workspace): img/yangyang wuthering waves.jpg, img/Yangyang?No_1?.jpg, img/???? yangyang (1).jpg, img/???? yangyang.jpg, img/?? yangyang (1).jpg, img/?? yangyang.jpg (use the clearest front/angle views as the canonical identity set).

### 2.1 Canonical identity traits

| Trait | Direction |
|---|---|
| Face | Soft, delicate anime facial structure; gentle jaw/chin; calm intelligent expression |
| Eyes | Large expressive **grey-brown** eyes; clean highlights; readable gaze |
| Hair | Dark navy/black layered hair; **short-to-medium** length; front bangs framing face; slight side volume |
| Skin | Soft anime-style shading; smooth, natural tones (not hyper-realistic) |
| Outfit | Elegant black outfit with subtle neckline/detail; refined, not flashy |
| Beauty mark | Subtle beauty mark beneath the eye (placement locked in final model sheet) |
| Overall vibe | Calm, gentle, intelligent, approachable, slightly premium/futuristic |

### 2.2 Character presentation

- **Half-body 3D avatar** (head, shoulders, upper torso, arms/hands partially visible as rig allows).
- Consistent facial identity across all expressions and camera angles.
- Designed for desktop companion framing (not full-body gameplay camera).
- Neutral default pose: relaxed shoulders, slight head tilt available, hands/arms in calm resting pose.

### 2.3 Non-goals / identity guardrails

- Do **not** make a generic anime mascot or unrelated character.
- Do **not** exaggerate proportions into chibi or hyper-stylized forms.
- Do **not** change eye color, hair color family, outfit class, or beauty mark without owner approval.
- Do **not** use sexualized posing/costuming; keep elegant and respectful.

## 3. Color palette

Dark theme primary. Verify contrast (WCAG AA for body text) during implementation.

| Token | Hex | Use |
|---|---|---|
| `--ink-950` | `#06080C` | App background |
| `--ink-900` | `#0B0F15` | Base surface |
| `--ink-800` | `#121821` | Raised glass tint |
| `--line` | `#FFFFFF24` | Hairlines/borders |
| `--text-hi` | `#E8EEF2` | Primary text |
| `--text-mid` | `#9AA7B2` | Secondary text |
| `--text-lo` | `#617080` | Tertiary/disabled |
| `--hologram` | `#6FE6D8` | Active/listening/speaking accent |
| `--hologram-dim` | `#2E8F86` | Idle accent |
| `--amber` | `#FFB45A` | Thinking/attention/confirmation |
| `--rose` | `#FF6B7A` | Mic/cam live/destructive |
| `--violet` | `#8C7BFF` | Memory accent (sparingly) |
| `--ok` | `#7BE0A4` | Success |

State mapping: idle=`--hologram-dim`, listening=`--hologram`, thinking=`--amber`, speaking=`--hologram` + amplitude, sensor live=`--rose`, permission=`--amber`.

## 4. Typography

Self-hosted/open fonts preferred (confirm licences during Phase 1).

| Role | Typeface | Use |
|---|---|---|
| Display | Space Grotesk (500–600) | Titles/state labels |
| UI/body | Inter (400–500) | Captions, controls, settings |
| Mono/data | JetBrains Mono (400) | Tool args, logs, latency/debug |

## 5. Holographic desktop interface

### 5.1 Core elements

| Element | Description | Behavior |
|---|---|---|
| **Avatar stage** | Central half-body framing with depth and soft rim light | Subtle parallax and state-reactive lighting |
| **Halo ring** | Thin ring/arc behind shoulders | Radius/intensity responds to voice amplitude/state |
| **Projection floor** | Soft elliptical glow under avatar | Brightens during speech |
| **Glass panels** | Translucent right/bottom panels | Slide/fade in for memory, audit, settings, permissions |
| **Grain/scan veil** | Very subtle texture (2–4%) | Disabled in Reduced Effects mode |
| **Particles** | Small sparse motes (<=60) | Slow drift; slight response when thinking |

### 5.2 Desktop window modes

| Mode | Use |
|---|---|
| Main window | Full companion stage + panels |
| Floating widget | Compact always-on-top avatar/mic orb; quick interactions |
| Tray mode | Hidden window, tray icon indicates state; click/shortcut to summon |

## 6. Avatar interaction states

| State | Avatar behavior | UI/HUD behavior | Audio |
|---|---|---|---|
| Idle | Breathing, blinking, occasional gaze shift, soft neutral face | "Ready" / dim accent | silent |
| Listening | Attentive gaze toward user/camera, slight lean, subtle open posture | Cyan listening ring/meter | mic active cue optional |
| Thinking | Eyes look slightly up/aside, brow soft-focus, small head tilt | Amber state, subtle dots | silent |
| Speaking | Lip sync + natural head nods + expression emphasis | Halo/amplitude response, captions stream | TTS playback |
| Interrupted | Speaking stops immediately, mouth closes, returns to attentive | Interrupted marker, quick state snap | playback flushed |
| Happy/acknowledging | Soft smile, eyes brighten slightly | success/positive accent momentary | normal |
| Concerned/empathy | Gentle brows, softened gaze, no exaggerated sadness | calm prompt card/text | gentle tone |
| Error | Neutral/reset pose, no frantic animation | clear error banner + retry | short spoken/visual notice |

## 7. Animation and expression guidelines

| Animation | Spec |
|---|---|
| Blink | Random 2.5–6 s; close 90 ms, open 140 ms; occasional double blink (10%) |
| Gaze | Saccade-like: hold 0.8–2.5 s, move 80–120 ms; micro-aim at cursor/face target |
| Head | Sway ±2–3° at 0.1–0.2 Hz; small nods on emphasis |
| Breathing | Subtle torso/shoulder motion at ~0.2 Hz |
| Expression blend | Ease in 180–250 ms, hold >= 600 ms, ease out 300–400 ms; avoid extreme 1.0 except surprise |
| Lip sync | Mouth open from smoothed RMS (attack ~40 ms, release ~90 ms); viseme hints optional |
| State transitions | 200–280 ms, `cubic-bezier(.2,.8,.2,1)`; no bounce |
| Reduced motion | Disable particles/parallax/grain; keep blink/lipsync/essential state cues |

### Expression set (VRM)

| Name | Use | Notes |
|---|---|---|
| `neutral` | default/rest | baseline |
| `happy` | friendly/success | soft smile, not exaggerated |
| `sad` | empathy | gentle only; never dramatic |
| `relaxed` | calm reassurance | mild |
| `surprised` | brief reaction | rare, short |
| `thinking` (custom blend) | processing | subtle brow + gaze shift + slight head tilt |
| `speaking` (behavioral) | talking state | driven by audio + small gestures |

Expression mapping file: `web/src/features/avatar/expressionMap.ts` (planned).

## 8. Layout

Desktop main window (>= 1200 px wide)

```text
┌──────────────────────────────────────────────────────────────┐
│ ◉ LISA            state · latency                 ⚙  🔒  ─ □ ✕ │
├───────────────┬──────────────────────────────┬───────────────┤
│ Left rail     │                              │ Right panel   │
│ • Talk        │      HALF-BODY LISA STAGE    │ Memory /      │
│ • Memory      │   halo · light · particles   │ Activity /    │
│ • Activity    │                              │ Permissions / │
│ • Settings    │  captions (2 lines max)      │ Settings      │
│               │  [ mic orb ] [cam] [mode]    │               │
└───────────────┴──────────────────────────────┴───────────────┘
```

Responsive/fallback rules:
- 768–1199 px: rail collapses; panel overlays.
- <768 px (dev fallback): avatar + mic + captions prioritized.
- Floating widget mode: avatar bust + mic + tiny status only.

## 9. Component inventory

| Component | Description | States |
|---|---|---|
| `MicOrb` | Primary voice control | off/listening/thinking/speaking/error |
| `SensorBadge` | MIC/CAM/Automation indicators | on/off/blocked |
| `CaptionStream` | User/Lisa captions | streaming/final |
| `PermissionCard` | Tool request confirmation | pending/allowed/denied/expired |
| `MemoryChip` | "Used N memories" indicator | collapsed/expanded |
| `MemoryRow` | Memory item with edit/delete | view/edit/confirm-delete |
| `AuditRow` | Tool/action log row | allowed/denied/failed |
| `SettingsPanel` | Privacy/device/provider controls | — |
| `WindowControls` | Desktop window mode/tray actions | normal/floating/minimized |

## 10. Accessibility

- Captions on by default.
- Keyboard support: mic toggle, push-to-talk, mute, close panel, focus navigation.
- Visible focus ring (2 px hologram accent).
- No color-only meaning; labels/icons/text accompany state.
- `prefers-reduced-motion` respected.
- Clear permission language (plain English, no hidden defaults).

## 11. Design deliverables

1. Character reference sheet (front/3-4/side) derived from owner reference images.
2. VRM expression/blendshape map.
3. Figma/Penpot frames: main window, floating widget, listening, speaking, permission card, memory, settings.
4. `tokens.css` for color/type/motion tokens.
5. Avatar stage performance checklist for RTX 3050 4 GB.
