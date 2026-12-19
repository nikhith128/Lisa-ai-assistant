# Lisa — LIMITS.md

Verified 2026-12-19 from official Gemini API docs. Updated during Phase 3 with Live API details.

## Text / brain

| Item | Value | Source |
|---|---|---|
| Text model | `gemini-3.5-flash-lite` | https://ai.google.dev/gemini-api/docs/models/gemini-3.5-flash-lite |
| Free tier | Yes, input and output free of charge | Official model pricing page |
| Free tier data use | Yes, may be used to improve products | Official model pricing page |
| Paid tier in MVP | No | Product decision |
| Context window | 1,048,576 input tokens | Official model page |
| Max output | 65,536 tokens | Official model page |
| SDK | `google-genai` | https://googleapis.github.io/python-genai/ |
| API used | `client.aio.models.generate_content` / `generate_content_stream` | Official Python SDK docs |

## Live voice (Phase 3)

| Item | Value | Source |
|---|---|---|
| Live model | `gemini-live-1` | https://ai.google.dev/gemini-api/docs/live-api |
| Status | Stable / GA, Free and Paid tiers | Official Live API docs |
| Transport used in Phase 3 | Backend WebSocket → Gemini Live WebSocket (`Live Interactions`) | Official Live Interactions guide |
| Input audio | 16 kHz, 16-bit, mono PCM, base64 `input.audio.append` | Official wire events reference |
| Output audio | 24 kHz, 16-bit, mono PCM, base64 `output.audio.append` | Official wire events reference |
| VAD | Automatic (`vad_mode: auto`) | Official Live Interactions guide |
| Voice | `Fola`, `en-US` (configurable) | Official voice config guide |
| Thinking level | `low` | Official thinking guide |
| Reconnection | Handle `interaction.requires_reconnection`, reconnect to same `interaction.id` | Official reconnection guide |
| Session retention | `store: false`; active interaction state up to 24 h, detached up to 1 h | Official limitations |
| Local transport | WebSocket `/ws/session`; binary = PCM audio, text = JSON events | TRD §9 |

## Other models noted for later

| Item | Value |
|---|---|
| Live duplex | `gemini-live-duplex-1` (full-duplex, 1 FPS vision) |
| STT | `gemini-transcribe-1` |
| TTS | `gemini-3.8-flash-tts` |

## Notes
- Do not assume paid services are free.
- `gemini-3.5-flash-lite` is free tier but Google states usage may improve products; confirm this is acceptable before storing private user data.
- `gemini-live-1` is also available on a free tier; rate limits and region availability must still be checked in AI Studio.
- Live Interactions SDK helpers are experimental on v1beta and may change; keep the provider isolated behind `lisa.voice`.
- For API-free development, set `LISA_PROVIDER=echo` and `LISA_VOICE_PROVIDER=echo`.
