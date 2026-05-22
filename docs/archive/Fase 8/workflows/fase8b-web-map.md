# Workflow: Fase 8B — Web Core & Mapa Híbrido
## Pasos
1. Scaffold: `npm create vite@latest frontend/gerencia -- --template react-ts`
2. Instalar: `maplibre-gl`, `@tanstack/react-query`, `react-router-dom`, `tailwindcss`, `@radix-ui/*`, `lucide-react`
3. Configurar Tailwind + shadcn/ui + TypeScript strict
4. Crear `AuthProvider` con interceptor axios para cookies httpOnly + refresh silencioso
5. Implementar `NetworkMap.tsx`:
   - Capa 1: `source` tipo `vector` → URL Martin tiles
   - Capa 2: `source` tipo `geojson` → `GET /red/tuberias?bbox=` (TanStack Query, refetch on moveend)
   - Estilos: `line-color` interpolado por `presion_actual` (overlay) o `riesgo_score` (base)
6. Hook `useViewportFeatures.ts`: calcula bbox desde map.getBounds(), debounce 300ms, fetch dinámico
7. Popup/hover: muestra id, diametro, material, presion, demanda
8. Router protegido: `/login` → `/dashboard` (mapa + KPIs flotantes)

## Validación
- Zoom/pan 60fps con red 8k tuberías
- Hover responde <100ms
- Auth persiste sin localStorage
- TanStack Query cachea tiles y bbox correctamente
- `npm run build` <30s, bundle <300KB gzip

## Archivos Clave
- `frontend/gerencia/src/components/map/NetworkMap.tsx`
- `frontend/gerencia/src/hooks/useViewportFeatures.ts`
- `frontend/gerencia/src/providers/AuthProvider.tsx`
- `frontend/gerencia/src/lib/queryClient.ts`