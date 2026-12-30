# Feature: Balance hídrico y pérdidas por tramo

- `BalanceDashboard.tsx`: panel del módulo. El modelo no puede medir pérdidas: el IANC dice «Sin datos» hasta que haya macromedición y facturación.
- `FlowZones.tsx`: tramos entre macromedidores, de mayor a menor diferencia, con su detalle por hora y por día (E0n).
- `FlowZoneForm.tsx`: qué medidores rodean un tramo. El servidor rechaza el que tenga un camino sin medir.
- `BalanceMapOverlay.tsx`: tuberías de cada tramo en el mapa; ▲ ámbar solo si pierde más que la tolerancia o si sale más de lo que entra.

Un periodo con una lectura faltante dice "Sin datos". Sin tolerancia fijada por un ingeniero, una diferencia no se llama pérdida.

## Endpoints
- `GET /api/v1/water-balance/nrw?network_code=X`
- `GET /api/v1/flow-zones?network_id=N`, `/flow-zones/map`, `/flow-zones/meters`
- `POST /api/v1/flow-zones`, `PUT /flow-zones/{id}/tolerance`, `DELETE /flow-zones/{id}` (admin e ingeniero)
