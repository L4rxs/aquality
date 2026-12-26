# Feature: Tele-Control Virtual de Activos

## Descripción
Este módulo proporciona una interfaz gráfica para interactuar con las válvulas y bombas del sistema. A diferencia del SCADA de campo físico, este es un módulo de tele-control virtual que opera exclusivamente en el MODELO del Gemelo Digital, requiriendo simulaciones predictivas previas antes de confirmar cualquier maniobra.

## Componentes Incluidos
- `ControlPanel.tsx`: Contenedor principal de activos y registro de cambios operacionales.
- `DeviceList.tsx`: Tabla ordenada por estado y tipo de dispositivo (válvulas, bombas) con indicadores dinámicos.
- `ValveControl.tsx`: Interruptor de palanca e indicadores de flujo de agua animados para simular e inspeccionar el comportamiento del activo.

## Endpoints Consumidos
- `GET /api/v1/dispositivos` - Consultar listado físico y estado base de las válvulas y bombas operables.
- `POST /api/v1/escenarios` - Generar escenario transitorio para simular la maniobra virtual planteada.
- `POST /api/v1/escenarios/{id}/simular` - Ejecutar la simulación hidráulica transitoria para evaluar riesgos operacionales.
