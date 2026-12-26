---
name: aquality-backend-patterns
description: Aquality backend implementation patterns for FastAPI routers, services, sync SQLAlchemy Core (psycopg 3), Alembic migrations, Celery tasks, and RLS. Use when writing or refactoring Python code in src/ or alembic/. Do not use for frontend-only or pure documentation tasks.
---

# Aquality Backend Patterns

Follow these concrete patterns whenever modifying `src/` or `alembic/`.

## 1. FastAPI Routers & Services

- Keep routers in `src/api/routers/` thin: parse inputs with Pydantic v2, enforce RBAC, delegate to `src/api/services/`, and return typed schemas.
- Prefer synchronous `def` handlers when calling synchronous SQLAlchemy Core (`psycopg 3`) so FastAPI dispatches them cleanly to its threadpool without blocking the event loop.
- Protect every non-public route with `Depends(require_role([...]))` using only `admin`, `gerencia`, `ingeniero`, or `operador`.
- Raise `HTTPException` or domain errors handled by `src/api/core/problems.py` so every error returns `application/problem+json` (RFC 9457) in Spanish.

## 2. Database Access & RLS

- Use synchronous SQLAlchemy Core `text()` with bound dictionary parameters:
  ```python
  row = (
      conn.execute(
          text("SELECT id, name FROM networks WHERE id = :network_id"),
          {"network_id": network_id},
      )
      .mappings()
      .first()
  )
  ```
- Never interpolate variables into SQL strings, never introduce declarative ORM models, and always preserve tenant isolation (`organizacion_id` / RLS context) and `red_id` domain naming.

## 3. Alembic Migrations

- Generate a revision with `alembic revision -m "descripcion_corta"` and write SQL explicitly via `op.execute(text(...))`.
- Keep revision IDs ≤ 32 characters (e.g. `0021_bitacora_inmutable`) and implement a real `downgrade()` (required for all revisions after `0014` because `TestMigracionF27b` downgrades to `0014`).
- Never edit `sql/legacy/` or `alembic/sql/0001_esquema_base.sql`, and never create standalone files in `sql/`.
- Add a migration/schema test in `tests/` verifying the new tables, columns, indexes, and RLS policies.

## 4. Celery Tasks

- Register tasks under `src/api/tasks/` and route exclusively via `task_routes` in `src/core/celery_app.py` (do not hardcode `queue=` on decorators).
- Inherit from `TrackedTask` so task state transitions, timeouts, and failures are recorded idempotently and preserve RLS tenant context.

## 5. Verification Before Finishing

1. Run `ruff check .`, `ruff format --check .`, and `mypy`.
2. Run targeted tests plus `tests/test_f02_access_security.py` and `tests/test_f10a_standard_layout.py`.
3. Confirm `epanet/modelos/*/red_activa.inp` is untouched.
