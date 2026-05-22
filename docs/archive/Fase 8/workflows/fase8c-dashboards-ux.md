# Workflow: Fase 8C — Dashboards Nativos & UX Comercial
## Pasos
1. Crear `KPICharts.tsx` con Recharts: presión promedio 48h, IANC por sector, alertas por severidad, cloro fuera de rango
2. Conectar a `GET /kpis/resumen` (TanStack Query, staleTime 5min)
3. Implementar skeletons, error boundaries, empty states, retry logic
4. Aplicar branding BlueMetrics: logo, paleta, tipografía, favicon, meta tags
5. Responsive: grid adaptable, mapa ocupa 70% viewport en desktop, 100% en tablet
6. Configurar Playwright E2E: login → ver mapa → hover tubería → verificar KPIs → logout
7. Ejecutar Lighthouse CI: performance >90, accessibility >85, best-practices >90
8. Preparar demo: script 15min, datos seed, video/screenshots, checklist comercial

## Validación
- Dashboard carga en <3s con datos reales
- Gráficos nativos sin iframes
- Playwright pasa 100%
- Lighthouse cumple budgets
- `pytest tests/` = 105 passed (zero regressions)

## Archivos Clave
- `frontend/gerencia/src/components/dashboard/KPICharts.tsx`
- `frontend/gerencia/src/components/ui/Skeletons.tsx`
- `frontend/gerencia/tests/e2e/gerencia-flow.spec.ts`
- `docs/demo-guion.md`