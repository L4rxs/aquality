# Feature: Mapa Hidráulico

## Descripción

Visualización interactiva de la red hidráulica municipal sobre un mapa vectorial (MVT). Permite al operador inspeccionar nodos y tuberías con data-driven styling y selección por click.

## Componentes

| Componente | Archivo | Descripción |
|-----------|---------|-------------|
| `HydraulicMap` | `HydraulicMap.tsx` | Mapa MapLibre GL JS con capas MVT de Martin |
| `PropertiesPanel` | `PropertiesPanel.tsx` | Panel lateral con propiedades del nodo seleccionado |

## Endpoints Consumidos

| Método | Endpoint | Uso |
|--------|----------|-----|
| GET | `/api/v1/red/nodos?municipio_id=N` | GeoJSON de nodos (para filtrado en frontend) |
| GET | `/api/v1/red/tuberias?municipio_id=N` | GeoJSON de tuberías |
| MVT | `{MARTIN_URL}/nodos/{z}/{x}/{y}.pbf` | Tiles vectoriales de nodos |
| MVT | `{MARTIN_URL}/tuberias/{z}/{x}/{y}.pbf` | Tiles vectoriales de tuberías |

## Capas MVT

### Nodos (`nodos-layer`)
- **Tipo**: Circle
- **Color**: Data-driven por `tipo` (junction=azul, reservoir=cian, tank=verde)
- **Radio**: Variable por zoom (3px→8px)
- **Interacción**: Click abre PropertiesPanel

### Tuberías (`tuberias-layer`)
- **Tipo**: Line
- **Ancho**: Data-driven por `diametro_mm` (1.5px→6px)
- **Color**: Azul claro (#4fc3f7)
- **Interacción**: Hover muestra highlight blanco

## Arquitectura de Datos

```
Martin MVT tiles ──→ MapLibre (renderizado visual)
API GeoJSON ──→ Zustand scadaStore ──→ PropertiesPanel (filtrado frontend)
```

El `PropertiesPanel` **NO** hace requests adicionales por nodo individual. Filtra el `FeatureCollection` cargado en `scadaStore` usando `features.find(f => f.properties.id === selectedNodeId)`.

## Configuración

Variables de entorno requeridas:
```env
VITE_API_URL=http://localhost:8000    # Backend FastAPI
VITE_MARTIN_URL=http://localhost:3001  # Martin MVT tiles
```
