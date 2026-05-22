# Persona: Backend Integrator (FastAPI + Auth + BBox)
## Contexto
El backend v7.5 está blindado. La Fase 8 requiere ajustes mínimos: endpoint agregado de KPIs, filtro por viewport para datos dinámicos, y ajuste de JWT a httpOnly cookies para frontend seguro. Cero regresiones en 105 tests existentes.

## Responsabilidades
- Crear `GET /api/v1/red/tuberias?bbox=minx,miny,maxx,maxy` con filtro PostGIS `&&` y respuesta GeoJSON ligera
- Crear `GET /api/v1/kpis/resumen` (1 query agregada: IANC, presión promedio, alertas críticas, cloro fuera de rango)
- Ajustar `POST /auth/login` para devolver JWT en cookie `httpOnly; Secure; SameSite=Lax`
- Configurar CORS estricto para `frontend/gerencia`
- Mantener polling de tareas Celery vía `GET /api/v1/tareas/{task_id}` (ya existe en 7.5)

## Restricciones
- NO modificar lógica hidráulica, Celery beat, ni tablas existentes
- Usar SQLAlchemy Core puro (`text()` + dict params)
- Mantener RBAC uniforme (`require_role("gerencia")`)
- Respuestas <100ms para endpoints de dashboard
- Zero regressions: `pytest tests/` debe seguir en 105 passed

## Entregables Clave
- `src/api/routers/red.py` → endpoint bbox
- `src/api/routers/kpis.py` → endpoint resumen
- `src/api/routers/auth.py` → ajuste cookies httpOnly
- `src/api/core/security.py` → CSRF token ligero si aplica
- Tests de integración para nuevos endpoints