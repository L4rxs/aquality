---
name: aquality-phase-delivery
description: Post-M2 workflow for executing, verifying, and closing an Aquality roadmap stage (E0-E6 in docs/horizonte/) or legacy phase (PLAN_MAESTRO.md) and preparing its PR. Use ONLY when the user explicitly asks to start, continue, or close a roadmap stage/phase. Do not use for ad-hoc questions or small fixes.
---

# Aquality Stage & Phase Delivery (Post-M2)

Execute this workflow only when the user explicitly requests working on a roadmap stage or phase.

## 1. Targeted Roadmap Lookup (Save Tokens)

- For post-M2 stages (`E0`–`E6`):
  - Read `docs/horizonte/guia-tecnica/00-INDICE.md` (`G-IND-04` rules) and ONLY the specific stage file (`03-E0-...` through `09-E6-...`) plus the relevant `R-*` section of `docs/horizonte/AQUALITY_ROADMAP.md`.
  - Do **not** load `docs/horizonte/guia-tecnica/evidencia/` unless inspecting a specific cited spike output.
  - Stop and ask if a required human gate (`R-COMP-01`, `R-DEC-01`, `R-DEC-03..05`) or `[NO VERIFICADO]` item blocks the stage.
  - Follow pinned versions in `docs/horizonte/guia-tecnica/02-VERSIONES.md` / `versiones.yaml` and migration numbering (`0021`–`0036`) without silently altering them.
- For legacy `docs/proximos-pasos/PLAN_MAESTRO.md` references: read only Section 2 and the target `### FNN` subsection—never read the full Section 5 history.

## 2. Branch Setup

- Never commit directly to `main`.
- Branch from updated `origin/main`:
  ```bash
  git fetch origin main && git checkout -B etapa/EN-nombre-corto origin/main
  ```

## 3. Implementation & Quality Gate

- Meet every criterion in the stage's **Hecho cuando** using the exact verification commands specified.
- Before closing a code stage, verify:
  1. `ruff check .` and `ruff format --check .`
  2. `mypy`
  3. `APP_ENV=test PYTHONPATH=src:. pytest tests/`
  4. `cd frontend/aquality-web && npm run lint && npm run build && npm run test`
  5. Playwright E2E (`npx playwright test --trace off`) when UI/API flows changed
  6. Unchanged SHA-256 hash of `epanet/modelos/*/red_activa.inp`
- If deployment changed, update Section 0 of `docs/horizonte/ROADMAP_EVOLUCION.md`.

## 4. Closing the Stage

- Commit in small, logical Spanish commits (`tipo(ámbito): resumen`, no AI model names), referencing the relevant `R-*` / `G-*` identifiers.
- Push the branch and open a normal PR against `main`. Never merge without explicit user approval.
