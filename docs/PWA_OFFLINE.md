# Arquitectura Offline-First (PWA) de BlueMetrics

BlueMetrics ha evolucionado a una **Progressive Web App (PWA) Offline-First**, diseñada específicamente para las condiciones hostiles del trabajo en campo de las cuadrillas. Esta arquitectura asegura que la aplicación siga siendo 100% funcional incluso sin conexión a internet.

## Arquitectura de Sincronización (Audit Queue)

El enfoque principal de la sincronización es la **prevención de pérdida de datos**. A diferencia de aplicaciones convencionales que usan el modelo *Last-Write-Wins* (El último en escribir sobrescribe todo), BlueMetrics utiliza una cola de auditoría (**Audit Queue**).

1. **Modo Offline**: Cualquier cambio realizado por el operario sin conexión (crear orden, editar nodo, tomar foto) no altera el estado principal, sino que genera un **evento de sincronización** que se almacena localmente en IndexedDB.
2. **Reconexión**: Al recuperar la señal, el `Sync Engine` (Motor de sincronización) empaqueta estos eventos en lotes (max. 50) y los envía al backend (`/api/v1/sync`).
3. **Resolución de Conflictos**: El backend evalúa la integridad de los datos por timestamp y autor. Si detecta una colisión de estados, el evento no se sobrescribe; se marca como `conflict` en la cola. El supervisor o el mismo operario pueden resolver manualmente estos conflictos desde la interfaz principal.

## Límites de Almacenamiento Local (IndexedDB)

Para evitar saturar la memoria de los dispositivos móviles (usualmente de gama media/baja), hemos implementado cuotas estrictas en IndexedDB:

- **Cache de Mapas (Tiles Vectoriales)**: Límite estricto de **50 MB**. Si un operario navega por áreas muy amplias y excede este límite, el sistema usará un algoritmo de *Least Recently Used (LRU)* para eliminar los tiles más antiguos.
- **Cola de Sincronización**: Límite visual, la interfaz alertará si se acumulan demasiados eventos.
- **Compresión de Imágenes**: Las fotografías tomadas en campo se comprimen automáticamente a formato WebP (<500 KB) antes de almacenarse localmente.

## Guía de Instalación para Cuadrillas

1. Abra el navegador (Google Chrome recomendado para Android, Safari para iOS).
2. Ingrese a la URL de BlueMetrics.
3. Se mostrará un banner en la parte inferior indicando "Añadir BlueMetrics a la pantalla de inicio".
4. Toque "Añadir" y confirme.
5. Acceda a la aplicación desde el icono en su pantalla de inicio. Funcionará independientemente de si cuenta con internet o no.
