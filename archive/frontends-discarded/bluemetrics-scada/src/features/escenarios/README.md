# Feature: Escenarios What-If

## Descripción

Generador de escenarios hipotéticos "¿qué pasa si...?" para el modelo hidráulico. Permite crear modificaciones (cerrar válvula, cambiar diámetro, etc.), simular con WNTR en background via Celery, y visualizar el impacto comparativo con semáforo de colores.

## Componentes

| Componente | Archivo | Descripción |
|-----------|---------|-------------|
| `ScenarioBuilder` | `ScenarioBuilder.tsx` | Flujo de 3 pasos: crear → simular → resultados |
| `ModificationForm` | `ModificationForm.tsx` | Formulario dinámico (8 tipos de modificación) |
| `ComparisonView` | `ComparisonView.tsx` | Gráfico comparativo ECharts + KPIs de impacto |
| `DeltaLayer` | `DeltaLayer.tsx` | Capa MapLibre con semáforo de 5 colores |

## Hooks

| Hook | Archivo | Descripción |
|------|---------|-------------|
| `useSimulacion` | `src/hooks/useSimulacion.ts` | Ciclo completo: crear → simular → poll → resultado |

## Endpoints Consumidos

| Método | Endpoint | HTTP | Uso |
|--------|----------|------|-----|
| POST | `/api/v1/escenarios` | 201 | Crear escenario (borrador) |
| GET | `/api/v1/escenarios` | 200 | Listar escenarios existentes |
| GET | `/api/v1/escenarios/{id}` | 200 | Detalle con resultados |
| POST | `/api/v1/escenarios/{id}/simular` | 202 | Disparar simulación Celery |
| DELETE | `/api/v1/escenarios/{id}` | 204 | Eliminar escenario |

## Tipos de Modificación (8 del backend)

| Tipo Backend | UI Label | Parámetro |
|-------------|----------|-----------|
| `cerrar_valvula` | Cerrar Válvula | — |
| `abrir_valvula` | Abrir Válvula | — |
| `cambiar_diametro` | Cambiar Diámetro | `diametro_mm` |
| `cambiar_rugosidad` | Cambiar Rugosidad | `rugosidad` |
| `agregar_demanda` | Agregar Demanda | `demanda_ls` |
| `quitar_demanda` | Quitar Demanda | — |
| `cambiar_elevacion` | Cambiar Elevación | `elevacion_m` |
| `cerrar_bomba` | Cerrar Bomba | — |

## Semáforo de Delta Presión (5 niveles)

| Color | Rango | Significado |
|-------|-------|-------------|
| 🟢 Verde intenso | > +5 mca | Mejora significativa |
| 🟢 Verde claro | 0 a +5 mca | Mejora leve |
| 🟡 Amarillo | -2 a 0 mca | Neutro |
| 🟠 Naranja | -5 a -2 mca | Degradación |
| 🔴 Rojo | < -5 mca | Caída crítica |

## Polling Adaptativo (R10)

```
t=0..10s → polling cada 2s (respuesta rápida)
t=10s+   → polling cada 5s (reducir carga)
t>5min   → timeout con error
```

## Reglas Aplicadas

- **R3**: ECharts Canvas renderer para ComparisonView
- **R8**: Lazy loading via `React.lazy()` en App.tsx
- **R10**: Polling adaptativo (2s → 5s → timeout)
- **R18**: Comentarios en español
- **R19**: README documentado
