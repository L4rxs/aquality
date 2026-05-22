# Rule: Testing & QA
- Backend: `pytest tests/` debe mantener 105 passed. Cero regresiones.
- Frontend unit: Vitest + RTL. Coverage ≥70% en hooks y componentes de mapa.
- E2E: Playwright. Flujos críticos: auth, mapa, hover, KPIs, logout.
- Performance: Lighthouse CI en PR. Budgets en `lighthouserc.json`.
- Datos: usar seed controlado o staging. No mockear endpoints hidráulicos en E2E.
- Tests deterministas: no timeouts arbitrarios, no dependencias de red externa.
- Gate de merge: backend tests ✅ + frontend tests ✅ + lighthouse ✅ + checklist comercial ✅
- Reportar métricas en PR: bundle size, Lighthouse scores, test coverage.