# Feature: Analizar un cierre (`/watermain`)

## Descripción
Analiza el impacto de cerrar una tubería (reparación o mantenimiento). **Todo el cálculo corre en el backend** (F4): la búsqueda de válvulas de aislamiento sobre la topología real del modelo (networkx) y la simulación de la red base y con el cierre (WNTR, EPANET 2.2), en la cola Celery `simulacion_interactiva`. El resultado cubre **todos** los nodos del modelo, sin recortes. El navegador solo pide el análisis, sondea la tarea y dibuja el resultado.

Si el modelo no tiene válvulas que aíslen el tramo, el resultado lo dice y se simula el cierre de la tubería sola; nunca se dibujan válvulas que no estén en el modelo.

## Componentes
- `ShutdownPanel.tsx`: panel del módulo y borrador imprimible de la orden de trabajo.
- `ShutdownSelector.tsx`: lista de todas las tuberías de la red; se sincroniza con el clic en el mapa.
- `ShutdownResults.tsx`: qué se cierra en realidad, cobertura (N de N nodos), métricas y nodos afectados (■ sin servicio, ▲ bajo el mínimo de `auditoria_reglas`).
- `ShutdownMapOverlay.tsx`: capas del cierre en el mapa con los tokens de `MAP_COLORS`.
- Hook: `src/hooks/useShutdownAnalysis.ts`.

## Endpoints
- `GET /api/v1/escenarios/cierre/tuberias?red_id=…`: todas las tuberías de la red con su geometría.
- `POST /api/v1/escenarios/cierre` `{red_id, tuberia_id}` → `task_id` (202).
- `GET /api/v1/tareas/{task_id}`: estado y resultado de la tarea.
