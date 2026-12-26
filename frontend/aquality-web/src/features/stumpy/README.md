# Feature: Dashboard STUMPY (Detección de Anomalías)

## Descripción
Este módulo proporciona visualización en tiempo real y análisis histórico de las anomalías hidráulicas (como fugas invisibles, roturas o comportamientos anómalos de presión) utilizando algoritmos STUMPY (Matrix Profiles).

## Componentes Incluidos
- `AnomalyDashboard.tsx`: Panel principal de control de anomalías.
- `AnomalyTable.tsx`: Tabla virtualizada (TanStack Table + react-virtual) para visualización eficiente de miles de eventos sin degradación de rendimiento.
- `MatrixProfileChart.tsx`: Gráfico interactivo de alta densidad basado en ECharts Canvas (50,000+ puntos de datos) con visualización de Matrix Profile y umbrales de score de discordias.

## Endpoints Consumidos
- `GET /api/v1/alerts/?type=stumpy_anomaly&is_acknowledged=false&network_id=N` - Consultar anomalías hidráulicas activas detectadas por STUMPY.
