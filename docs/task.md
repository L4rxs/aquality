# Checklist — Fase 9.0: Verdad Operacional y Estabilización

- `[x]` **STEP 1: Alinear Versión Única del Sistema**
  - `[x]` Actualizar `src/api/main.py` (FastAPI init y `/health` endpoint)
  - `[x]` Actualizar `frontend/bluemetrics-web/package.json`
  - `[x]` Actualizar `README.md`
  - `[x]` Actualizar `ESTADO_ACTUAL_PROYECTO.md`
  - `[x]` Crear `CHANGELOG.md`
  - `[x]` Validar Gate STEP 1 (Backend version, Health response, Frontend version = 9.0.0)

- `[x]` **STEP 2: Crear Scripts Estandarizados**
  - `[x]` Crear `Makefile`
  - `[x]` Crear `scripts/smoke-test.sh`
  - `[x]` Crear `scripts/doctor.sh`
  - `[x]` Crear `scripts/check-prereqs.sh`
  - `[x]` Hacer scripts ejecutables (permissions)
  - `[x]` Validar Gate STEP 2 (`make help`, `check-prereqs.sh`, `make smoke` ≥10/12 passed)

- `[x]` **STEP 3: Hacer Tests Reproducibles**
  - `[x]` Crear `docs/TESTING.md`
  - `[x]` Validar Gate STEP 3 (`make test-backend` passes 105 tests)

- `[x]` **STEP 4: Corregir Lint Frontend**
  - `[x]` Corregir `button.tsx` (modificar `eslint.config.js` for Fast Refresh waiver)
  - `[x]` Corregir `LoginView.tsx` (strongly-typed catch clause)
  - `[x]` Corregir `useKpis.ts` (strongly-typed raw response structure, removing any)
  - `[x]` Validar Gate STEP 4 (`npm run lint` yields 0 errors, max 7 warnings)

- `[x]` **STEP 5: Validar Docker Compose**
  - `[x]` Limpieza y reconstrucción de contenedores
  - `[x]` Verificar logs y estados
  - `[x]` Validar Gate STEP 5 (7 services running, smoke test 12/12, doctor passes)

- `[x]` **STEP 6: Documentar y Commit**
  - `[x]` Crear `docs/FASE_9.0_REPORTE.md`
  - `[x]` Actualizar `ESTADO_ACTUAL_PROYECTO.md` achievements
  - `[x]` Commitear con Conventional Commits y taggear `v9.0.0`
  - `[x]` Validar Gate STEP 6 (Commit & tags created)
