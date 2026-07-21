# Feature: STUMPY — Dashboard de Anomalías

## Descripción

Dashboard de detección de anomalías usando STUMPY Matrix Profile. Muestra alertas de presión baja, roturas probables y demanda anómala detectadas por el backend. Refresco automático cada 60 segundos.

## Componentes

| Componente | Archivo | Descripción |
|-----------|---------|-------------|
| `AnomalyDashboard` | `AnomalyDashboard.tsx` | Dashboard principal con header, gráfico y tabla |
| `MatrixProfileChart` | `MatrixProfileChart.tsx` | Gráfico de discord scores (ECharts Canvas, 50K+ pts) |
| `AnomalyTable` | `AnomalyTable.tsx` | Tabla virtualizada de alertas (TanStack Table + Virtual) |

## Hooks

| Hook | Archivo | Descripción |
|------|---------|-------------|
| `useAnomalias` | `src/hooks/useAnomalias.ts` | Carga alertas con polling cada 60s |

## Endpoints Consumidos

| Método | Endpoint | Uso |
|--------|----------|-----|
| GET | `/api/v1/alertas?tipo=stumpy_anomaly&atendida=false&municipio_id=1` | Lista de anomalías activas |
| POST | `/api/v1/alertas/{id}/reconocer` | Marcar alerta como reconocida |

## Interacciones

- **Click en fila de tabla** → selecciona nodo en mapa + cambia a vista mapa (click-to-focus)
- **Click en punto del gráfico** → misma acción de click-to-focus
- **Botón ✓** → reconoce la alerta (POST al backend) + refresco automático
- **Ordenar columnas** → click en header de tabla (severidad, score, fecha)
- **Zoom/pan en gráfico** → scrollwheel o slider inferior

## Reglas Aplicadas

- **R3**: ECharts Canvas renderer (NUNCA SVG)
- **R7**: TanStack Virtual para virtualización de 1000+ filas
- **R8**: Lazy loading via `React.lazy()` en App.tsx
- **R10**: Polling cada 60s con cleanup automático

## Arquitectura

```
useAnomalias hook → fetchAlertas (60s interval)
  ↓
AnomalyDashboard
  ├── MatrixProfileChart (ECharts Canvas)
  │   └── click → handleFocusNode → selectNode + setActivePage('mapa')
  └── AnomalyTable (TanStack Table + Virtual)
      ├── click row → handleFocusNode
      └── click ✓ → reconocerAlerta → refetch
```
