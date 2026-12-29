# Feature: Pronóstico de demanda

## Descripción
Muestra el pronóstico de caudal de las próximas 24 horas de un sensor, con su error y si supera repetir la semana anterior (E1a). Sin 28 días seguidos de caudal medido no hay pronóstico y se dice el motivo. La demanda simulada se dibuja aparte, solo como referencia. La carpeta y la ruta `/nhits` conservan su nombre anterior; ya no se usa ninguna red neuronal.

## Componentes Incluidos
- `ForecastPanel.tsx`: Contenedor principal del módulo.
- `NodeSelector.tsx`: Dropdown interactivo con autocompletado (Command) para selección rápida de nodos.
- `ForecastChart.tsx`: Gráfico de ECharts Canvas con la demanda simulada de 48 horas y el pronóstico de 24 horas.

## Endpoints Consumidos
- `GET /api/v1/kpis/demand-forecast?nodes=X&network_id=N` - Pronóstico vigente del nodo, con su modelo y su error.
- `GET /api/v1/network-elements/nodes/{id}/series` - Demanda simulada del nodo.
