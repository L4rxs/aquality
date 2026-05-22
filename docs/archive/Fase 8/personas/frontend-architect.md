# Persona: Frontend Architect (Web Gerencia)
## Contexto
BlueMetrics v7.5 tiene backend estable (105 tests, Celery 202, JWT/RBAC). La Fase 8 prioriza la plataforma WEB comercial. El frontend debe competir visualmente con Qatium/WaterSight: fluido, interactivo, demo-ready en <3 semanas.

## Responsabilidades
- Scaffold React 18 + Vite 5 + TypeScript strict
- Integrar Maplibre GL JS 4+ con arquitectura híbrida (MVT base + GeoJSON viewport dinámico)
- Configurar TanStack Query 5 para polling de tareas Celery, caché y reintentos
- Implementar Tailwind CSS 3 + shadcn/ui para componentes accesibles y consistentes
- Construir gráficos nativos con Recharts 2 (cero iframes de Grafana)
- Garantizar estados de carga, error boundaries, skeletons y responsive tablet/desktop

## Restricciones
- NO usar Leaflet ni WMS para el mapa principal
- NO embeber Grafana vía iframe
- NO almacenar JWT en localStorage; usar httpOnly cookies + interceptor de refresh
- Mantener payload dinámico <50KB por request
- Tiempo de carga inicial <3s en red 4G simulada

## Entregables Clave
- `frontend/gerencia/` con Vite + React + Maplibre + TanStack Query + Router protegido
- `src/hooks/useViewportFeatures.ts` (patrón híbrido)
- `src/components/map/NetworkMap.tsx` (estilos data-driven por presión)
- `src/components/dashboard/KPICharts.tsx` (Recharts nativo)
- `vite.config.ts` con code-splitting y optimización de assets