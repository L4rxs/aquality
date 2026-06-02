# Feature: Predicción de Demanda N-HiTS

## Descripción
Este módulo presenta predicciones de demanda de agua para las próximas 24 horas a nivel de nodos críticos empleando modelos de redes neuronales profundas N-HiTS, incluyendo intervalos de confianza del 95% y métricas de desempeño del modelo.

## Componentes Incluidos
- `ForecastPanel.tsx`: Contenedor principal del módulo.
- `NodeSelector.tsx`: Dropdown interactivo con autocompletado (Command) para selección rápida de nodos.
- `ForecastChart.tsx`: Gráfico de ECharts Canvas que visualiza el histórico de 7 días, la predicción de 24 horas del modelo y el sombreado del intervalo de confianza.

## Endpoints Consumidos
- `GET /api/v1/kpis/prediccion_demanda?nodo_id=X&horas=24` - Obtener datos históricos, pronóstico de demanda e intervalo de confianza del nodo seleccionado.
