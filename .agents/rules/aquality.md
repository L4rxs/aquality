# Aquality Engineering Rules

Always-on invariants for all coding agents. When the user explicitly invokes `docs/horizonte/AQUALITY_ROADMAP.md` or `docs/horizonte/guia-tecnica/00-INDICE.md` for a stage (E0–E6), those stage rules and human gates take precedence.

## Backend (`src/`, `alembic/`)

- **Layering:** `src/api/routers/` handles request/response validation only; business logic lives in `src/api/services/`; async jobs live in `src/api/tasks/`; data access uses synchronous SQLAlchemy Core (`text()` + bound parameter dicts).
- **Typing & linting:** Annotate all public functions (`mypy` clean on touched modules); keep `ruff check` and `ruff format` clean without new ignores.
- **Error handling & logging:** Never use `print()` or bare `except:` / `except Exception: pass`. Log with structured `logging` context. Return API errors in RFC 9457 (`application/problem+json`) with Spanish messages.
- **Security:** Every route except explicitly public ones (`/health`, `/auth/login`, `/audits/verify/{fingerprint}`, `/auditoria/verificar/{huella}` (old address printed in the QR codes of delivered documents), `POST /visits/link`) must declare `require_role([...])` with valid roles (`admin`, `gerencia`, `ingeniero`, `operador`). Keep `tests/test_f02_access_security.py` green.
- **Portability:** Keep containers stateless, offline-capable (no mandatory Internet), and env-configured without cloud-vendor lock-in (on-prem, AWS, Azure with identical images).

## Frontend (`frontend/aquality-web/`)

- **Stack:** Next.js 16 (`standalone`), React 19, TypeScript `strict` (no new `any` without an inline justification), Tailwind CSS 4.
- **Mapping & state:** Use MapLibre GL (never Mapbox GL) with the vector tiles the API serves (`/api/v1/tiles`, ADR 0019); global state in Zustand; server data in TanStack Query.
- **API client:** Route all requests through `src/lib/api/client.ts` with `withCredentials` (httpOnly cookies) and runtime URLs from `/config.json`—never hardcode API/tile URLs.
- **Design (`DESIGN.md`):** Strict compliance—color reserved for abnormal states, shape double-coding (■ alarm, ▲ warning), 44 px touch targets, semantic tokens only.
- **UX safety:** Adaptive Celery task polling (stops on completion/failure); explicit user confirmation for any action that modifies a model or registers a control order; clear Spanish (`es-CO`) error messages and formatting via `src/lib/format.ts`.
- **No client-side hydraulics:** All EPANET/WNTR computation runs on the backend; never reintroduce `epanet-js`, WASM, or offline PWA modes.

## Domain, AI & Governance Invariants

- **Immutable active model:** `epanet/modelos/*/red_activa.inp` changes only through recorded human approval.
- **Human gates & OT safety:** Never skip human gates (`R-COMP-01`, `R-DEC-01`, `R-DEC-03..05`), never approve/sign models or rules automatically, and never add routes or tools that write to OT/SCADA field equipment.
- **Honest analytics & grounded AI:** Never invent data or fall back to `0` when telemetry is missing; display `"Sin datos"` and label estimates explicitly. Numeric claims in agent responses must come strictly from tool outputs, never LLM generation.
- **Privacy & repo hygiene:** Label telecontrol entries `"Orden registrada"`. Never send subscriber PII externally. Never commit secrets, AI model identifiers, or OSM-derived files. Preserve proprietary headers (`Aquality S.A.S.`) and keep `.agents/` restricted to `rules/aquality.md` and `skills/` (`tests/test_f10a_standard_layout.py`).
