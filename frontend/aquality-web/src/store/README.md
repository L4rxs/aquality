# Zustand Global Stores

## Descripción
Contenedores y slices de Zustand para la gestión de estado global reactiva y ligera en el cliente, respetando estrictamente la regla R7 (Zustand, NO Redux).

## Stores Planeados
- `mapStore.ts`: Estado del mapa (selección de activos, capas activas, coordenadas del cursor).
- `scadaStore.ts`: Estados transitorios de dispositivos virtuales operados en el modelo.
- `forecastStore.ts`: Selección y cacheo local de series de tiempo e inferencias de N-HiTS.
