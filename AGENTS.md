# AGENTS.md — Aquality

Aquality is a hydraulic engineering and water-network operations platform for the Colombian market (Python 3.14 / FastAPI / WNTR / Celery / PostgreSQL 18 + PostGIS 3.6 + RLS / Valkey-Redis / Martin / Next.js 16 + MapLibre GL).

## Context & Code Exploration Discipline

- **Do NOT read roadmap documents unless the user explicitly asks to consult the roadmap or execute a stage/phase.** This applies to `docs/horizonte/AQUALITY_ROADMAP.md`, `docs/horizonte/guia-tecnica/`, `docs/proximos-pasos/PLAN_MAESTRO.md`, and `docs/proximos-pasos/PROPUESTA_PRODUCTO_AGENTICO_POST_M2.md`. When asked, read only the target stage/section—never load entire historical logs or `evidencia/` directories unnecessarily.
- **High-precision exploration (quality first):** If a code-graph or LSP MCP server (e.g., `codebase-memory-mcp`, `codegraph`, or `Serena`) is connected in the current session, use it to map cross-file callers, dependencies, and blast radius before refactoring. Always complement it with exhaustive `rg` searches for raw SQL inside `text()`, Celery `task_routes`, environment variables, and renames, and always read the full target file/function before editing.
- **On-demand skills only (progressive disclosure):** Skills live in `.agents/skills/<name>/SKILL.md`. Load a skill **only** when the current task directly matches its description. Never preload or scan all skills speculatively.
- Always-on engineering constraints live in `.agents/rules/aquality.md`.

## Non-Negotiable Guardrails

- **Database:** Synchronous SQLAlchemy Core with `psycopg 3` and parameterized `text()` queries (`{"param": value}`). Never use declarative ORM or f-strings with user data in SQL.
- **Schema migrations:** Always use Alembic (`alembic/versions/`) with manual `op.execute(text(...))`, revision IDs ≤ 32 chars, a real `downgrade()` (required after `0014`), and tests. Never add files to `sql/` or edit `sql/legacy/` or `alembic/sql/0001_esquema_base.sql`.
- **Auth & multi-tenancy:** Every non-public endpoint requires `require_role([...])` using valid roles (`admin`, `gerencia`, `ingeniero`, `operador`) and respects RLS (`network_id`).
- **Hydraulic & AI safety:** Never modify `epanet/modelos/*/red_activa.inp` without explicit human approval (guarded by `tests/conftest.py`). Never fabricate data—missing data is `"Sin datos"`, never `0` or mock values. Never write to OT/SCADA infrastructure, never emit ungrounded figures from an LLM, and never commit secrets, AI model identifiers, or OSM-derived files.
- **Language & conventions:** User-facing UI, API messages (RFC 9457) and docstrings use Colombian Spanish (`es-CO`). **All code is named in English** (files, functions, variables, types, tables, routes, JSON keys, tiles) with the terms in `docs/arquitectura/GLOSARIO_CODIGO_INGLES.md` (ADR 0018). Stored values (states, roles, types, rule codes) and JSON already stored in the database stay in Spanish; that JSON is translated only in `src/api/core/stored_json.py`. Agent configuration in `.agents/` and `AGENTS.md` is maintained in English.
- **Frontend workflow:** Preserve CRLF line endings on existing files in `frontend/aquality-web/` (check with `file <path>`). Use fast HMR (`npm run dev`) for UI iteration—never trigger full Docker image rebuilds for `frontend/aquality-web/src` edits.

## Verification Commands

- **Backend lint & types:** `ruff check .` · `ruff format --check .` · `mypy`
- **Backend tests:** `APP_ENV=test PYTHONPATH=src:. pytest tests/`
- **Guardrails (mistakes already made once):** `python scripts/guardrails.py` · install the hooks once with `pre-commit install`. When you fix a bug that can be spotted by reading code, add a rule there.
- **Frontend:** `cd frontend/aquality-web && npm run lint && npm run build && npm run test`
- **E2E:** `cd frontend/aquality-web && npx playwright test --trace off` (requires local `E2E_USER` / `E2E_PASSWORD`, never committed)

## Git Workflow (Post-M2)

- **Never push directly to `main` unless explicitly requested by the user.** Develop in `HorizonF1`, `HorizonF2`… branched from updated `origin/Horizon`; they enter `Horizon` by PR, and `Horizon` enters `main` by PR once stable.
- **Commits:** Spanish conventional style `tipo(ámbito): resumen` with no AI model identifiers.
- **PRs:** Open a PR only when requested or when closing a roadmap stage. Never merge PRs automatically without explicit user approval.
