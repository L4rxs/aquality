# Feature: Generador de Escenarios What-If (Hipotéticos)

## Descripción
Este módulo permite la planificación operacional mediante la creación, ejecución y comparación de escenarios hipotéticos "What-If" sobre el Gemelo Digital. Los escenarios se simulan en segundo plano en el backend mediante Celery y WNTR.

## Componentes Incluidos
- `ScenarioBuilder.tsx`: Formulario principal para la edición y creación de escenarios y sus modificaciones.
- `ModificationForm.tsx`: Componente interactivo para añadir modificaciones físicas y operacionales (8 tipos admitidos como cambio de estado de válvulas, diámetros de tuberías, demandas base, velocidades de bomba, etc.).
- `ComparisonView.tsx`: Panel que compara las presiones y caudales resultantes del escenario simulado contra el estado base de la red, usando gráficos de barras de ECharts.
- `useNetworkScenario.ts`: El escenario abierto, solo si es de la red activa. El panel, la capa y el formulario lo leen de aquí.
- `DeltaLayer.tsx`: Capa espacial para MapLibre GL JS que representa visualmente las deltas de presión en el mapa mediante una rampa de 5 colores.

## Endpoints Consumidos
- `POST /api/v1/scenarios` - Crear un nuevo borrador de escenario.
- `POST /api/v1/scenarios/{id}/simulate` - Encolar la simulación hidráulica en Celery.
- `GET /api/v1/scenarios/{id}` - Consultar el estado de ejecución y progreso de la simulación.
