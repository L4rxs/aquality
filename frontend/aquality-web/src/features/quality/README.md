# Feature: Calidad del Agua y Edad del Agua

## Descripción
Monitoreo predictivo y espacial de la calidad del agua en la red de distribución. Epanet simula la degradación del cloro residual y el incremento de la edad del agua (tiempo de viaje desde las fuentes/tanques).

## Componentes Incluidos
- `QualityDashboard.tsx`: Panel principal de análisis de calidad del agua, con métricas clave, filtros por umbral y tabla de nodos.
- `QualityMapOverlay.tsx`: Controlador GIS de MapLibre que renderiza auras de neón e indicadores HD sobre los nodos del mapa representando el cloro residual y permitiendo focalización.
- `useWaterQuality.ts`: Hook reactivo (TanStack Query) para consultar el cloro residual y edad de agua por nodo con fallback mock resiliente.

## Endpoints Consumidos
- `GET /api/v1/quality/chlorine?network_code=X` - Consultar cloro residual y edad de agua calculados en los nodos del sistema.
