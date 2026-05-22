# Workflow: Fase 8 Master (Web-First Commercial Platform)
## Objetivo
Entregar plataforma WEB gerencial demo-ready con mapa interactivo WebGL, KPIs nativos y arquitectura híbrida MVT+GeoJSON, sin romper backend v7.5.

## Fases
1. **8A: Infra & Tiles** (3 días) → Martin, Caddy, Nginx, HTTPS dev, endpoints MVT
2. **8B: Web Core & Map** (8-10 días) → React+Vite, Maplibre, patrón híbrido, auth, TanStack Query
3. **8C: Dashboards & UX** (5 días) → Recharts, KPIs, loading/error states, branding, E2E, demo prep

## Gates de Validación
- ✅ 8A: `docker compose up` levanta Martin+Caddy+Nginx. Tiles `.pbf` responden <200ms. HTTPS local funciona.
- ✅ 8B: Mapa carga red base + overlay dinámico. Hover muestra presión/diámetro. Auth con cookie httpOnly. 0 freezes.
- ✅ 8C: Dashboard carga KPIs reales. Gráficos nativos. Lighthouse >90. Playwright pasa. `pytest tests/` = 105 passed.

## Reglas de Ejecución
- Backend changes ≤3 endpoints nuevos + ajuste cookies
- Frontend usa TypeScript strict, TanStack Query para todo fetch
- Arquitectura híbrida obligatoria: MVT estático + GeoJSON bbox dinámico
- Cero iframes Grafana. Cero localStorage para JWT.
- Timebox estricto: 18 días máximo. Recortar a 3 vistas si hay riesgo.

## Rollback
- Si Martin falla: fallback a pg_tileserv temporal
- Si Maplibre curva >5 días: mantener scaffold pero posponer estilos avanzados a Sprint 2
- Si performance < objetivo: activar lazy loading, code splitting, reducir overlay bbox a nodos críticos