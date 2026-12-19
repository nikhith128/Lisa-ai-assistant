# Lisa — LIMITS.md

Verified 2026-12-19 from official Gemini API docs. These are the Phase 2 defaults.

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

## Live voice (Phase 3 targets, not enabled yet)

| Item | Value | Source |
|---|---|---|
| Live model | `gemini-live-1` | https://ai.google.dev/gemini-api/docs/latest-model |
| Live duplex model | `gemini-live-duplex-1` | https://ai.google.dev/gemini-api/docs/latest-model |
| STT model | `gemini-transcribe-1` | https://ai.google.dev/gemini-api/docs/latest-model |
| TTS model | `gemini-3.8-flash-tts` | https://ai.google.dev/gemini-api/docs/latest-model |

## Notes
- Do not assume paid services are free.
- `gemini-3.5-flash-lite` is free tier but Google states usage may improve products; confirm this is acceptable before storing private user data.
- Rate limits and region availability were not verified in Phase 2; check AI Studio before release.
- For local development without an API key, set `LISA_PROVIDER=echo`.
