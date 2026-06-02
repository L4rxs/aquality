# Feature: Watermain Shutdown (Cierres de Tuberías)

## Descripción
Este módulo analiza el impacto de aislar tuberías para mantenimientos correctivos o preventivos. Utiliza lógica y algoritmos extraídos de `Watermain Shutdown` y la ejecuta localmente en el navegador mediante `epanet-js` compilado en WASM para obtener resultados instantáneos y retroalimentar al operador.

## Componentes Incluidos
- `ShutdownPanel.tsx`: Componente contenedor del flujo de análisis de cierres.
- `ShutdownSelector.tsx`: Dropdown interactivo con autocompletado para buscar y seleccionar una tubería a aislar.
- `ShutdownResults.tsx`: Muestra la lista de válvulas físicas que deben cerrarse para lograr el aislamiento, y calcula los nodos/clientes afectados aguas abajo.

## Endpoints Consumidos
- Simulación local vía epanet-js (WASM) sin peticiones de red iniciales.
- `POST /api/v1/escenarios` - Simular impacto de forma masiva y precisa en el backend utilizando WNTR.
- `POST /api/v1/reportes/generar` - Exportación de la orden de trabajo y plan de cierre en PDF.
