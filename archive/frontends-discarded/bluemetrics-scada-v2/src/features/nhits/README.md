# Feature: N-HiTS — Predicción de Demanda

## Descripción

Panel de predicción de demanda usando el modelo N-HiTS. Muestra el histórico de 7 días de consumo de agua y la predicción de las próximas 24 horas con intervalo de confianza del 95%.

## Componentes

| Componente | Archivo | Descripción |
|-----------|---------|-------------|
| `ForecastPanel` | `ForecastPanel.tsx` | Panel principal con header, gráfico y leyenda |
| `ForecastChart` | `ForecastChart.tsx` | Gráfico de predicción (ECharts Canvas) |

## Hooks

| Hook | Archivo | Descripción |
|------|---------|-------------|
| `useForecast` | `src/hooks/useForecast.ts` | Carga predicción para nodo seleccionado |

## Endpoints Consumidos

| Método | Endpoint | Uso |
|--------|----------|-----|
| GET | `/api/v1/kpis/prediccion_demanda?nodo_id=J-42&horas=24` | Histórico + predicción + IC 95% |

## Series del Gráfico

| Serie | Color | Descripción |
|-------|-------|-------------|
| Histórico | Azul (#4fc3f7) | Demanda medida de los últimos 7 días |
| Predicción | Verde (#66bb6a, dashed) | Predicción N-HiTS de las próximas 24h |
| IC 95% | Gris translúcido | Banda de confianza entre lower_ic y upper_ic |

## Metadatos del Modelo

El panel muestra:
- **Versión del modelo** (e.g., `v1.2.3`)
- **MAE de validación** (error absoluto medio en L/s)

## Reglas Aplicadas

- **R3**: ECharts Canvas renderer (NUNCA SVG)
- **R8**: Lazy loading via `React.lazy()` en App.tsx
- **R10**: Recarga automática al cambiar nodo seleccionado

## Arquitectura

```
User selecciona nodo (mapa o tabla STUMPY)
  ↓
useScadaStore.selectedNodeId cambia
  ↓
useForecast hook → fetchPrediccionDemanda
  ↓
ForecastPanel
  └── ForecastChart (ECharts Canvas)
      ├── serie "Histórico" (7d, azul)
      ├── serie "Predicción" (24h, verde dashed)
      └── serie "IC 95%" (banda gris)
```
