# Feature: Balance Hídrico y Sectores (IANC)

## Descripción
Este módulo consolida e inspecciona el balance hídrico del sistema distribuidor por sectores hidráulicos, rastreando los caudales de entrada, la facturación comercial y calculando el Índice de Agua No Contabilizada (IANC).

## Componentes Incluidos
- `BalanceDashboard.tsx`: Panel principal flotante que presenta las métricas globales del municipio y del balance hídrico.
- `BalanceMapOverlay.tsx`: Controlador GIS de MapLibre que inyecta dinámicamente los 4 polígonos de sectores hidráulicos sobre el mapa con semitransparencias neon.
- `useBalanceHidrico.ts`: Hook reactivo (TanStack Query) para consultar el balance histórico y dinámico con fallback mock resiliente.

## Endpoints Consumidos
- `GET /api/v1/balance/ianc?municipio=X` - Consultar balance hídrico e IANC histórico del municipio.
