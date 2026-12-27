# Feature: Mapa Hidráulico Interactiva

## Descripción
Este módulo es el núcleo visual (mapa-first) de Aquality. Proporciona una interfaz GIS interactiva y fluida para la visualización del Gemelo Digital en Cereté, Córdoba, usando MapLibre GL JS y capas vectoriales MVT que sirve la API (`GET /api/v1/tiles/…`).

## Componentes Incluidos
- `HydraulicMap.tsx`: Componente contenedor del mapa interactiva de MapLibre.
- `MapToolbar.tsx`: Barra de herramientas flotante sobre el mapa (Selección, Medición, Capas, Exportación).
- `PropertiesPanel.tsx`: Panel lateral deslizante (Sheet) que muestra los atributos hidráulicos y operacionales del elemento seleccionado.

## Endpoints Consumidos
- `GET /api/v1/network-elements/nodes` - Obtener nodos (vía Martin MVT tile layer).
- `GET /api/v1/network-elements/pipes` - Obtener tuberías (vía Martin MVT tile layer).
