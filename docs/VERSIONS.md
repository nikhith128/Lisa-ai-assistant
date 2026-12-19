# Lisa — VERSIONS.md

Recorded 2026-12-19 during Phase 1 foundation; updated during Phase 2 with the Gemini SDK and Phase 4 with the character toolchain targets.

## Backend
| Component | Version |
|---|---|
| Python (target) | 3.12.14 |
| FastAPI | 0.168.3 |
| Uvicorn | 0.58.0 |
| Pydantic | 2.14.4 |
| SQLAlchemy | 2.1.10 |
| Alembic | 1.20.1 |
| asyncpg | 0.32.0 |
| google-genai | 3.12.0 |
| PyYAML | 6.0.3 |
| pytest | 9.2.0 |
| ruff | 0.17.8 |

## Frontend
| Component | Version |
|---|---|
| Node.js | 24.20.0 |
| npm | 11.19.0 |
| Vite | 8.4.4 |
| React | 19.3.1 |
| TypeScript | 7.0.2 |
| oxlint | 1.97.0 |

## Character toolchain (targets)
| Component | Version/status |
|---|---|
| VRoid Studio | Owner-installed; pin exact version in `docs/ASSETS.md` after first export |
| Blender | Owner-installed; pin exact version in `docs/ASSETS.md` after first export |
| VRM target | 1.0 (`VRMC_vrm`); 0.x accepted by validator with documented conversion |
| Git LFS | 3.8.1 |

## Notes
- `py -3.12` is not wired to the uv-installed 3.12.14 on this machine; use the explicit interpreter path or `uv` for venv creation. To be automated in `scripts/dev`.
- TypeScript 7.0.2 conflicts with `typescript-eslint`; Vite template uses `oxlint`, so keep oxlint unless a specific ESLint rule is needed.
