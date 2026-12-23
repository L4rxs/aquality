# Feature: Contingencias (`/contingency`)

Qué pasa si falla una bomba, una captación, un tanque o una tubería: quién se queda sin agua y a qué hora, cuánto duran los tanques, en qué orden restablecer el servicio y un borrador del aviso a usuarios. Todo el cálculo corre en el backend (`src/api/services/contingency.py`, cola `simulacion_interactiva`). Aquality no acciona equipos ni envía mensajes.

- `FailureForm.tsx`: qué falló (varios elementos a la vez, p. ej. un corte de energía en la estación), hora y duración.
- `ContingencyResults.tsx`: resultado, siempre rotulado como simulado, con la versión del modelo y su confianza.
- `ContingencyMapOverlay.tsx`: ■ sin agua y ▲ presión baja. Mientras se ve, oculta los nudos del mapa base, que usan las mismas formas para la presión.
- Hook: `src/hooks/useContingency.ts`.

Endpoints: `GET /api/v1/contingency/elements`, `POST /api/v1/contingency` (202) y `GET /api/v1/tareas/{task_id}`.
