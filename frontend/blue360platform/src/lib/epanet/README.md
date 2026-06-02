# epanet-js WebAssembly Wrapper

## Descripción
Wrapper personalizado sobre la librería de WebAssembly `epanet-js` para cargar dinámicamente y ejecutar simulaciones hidráulicas instantáneas directamente en el navegador del operador.

## Contenido Planeado
- `loader.ts`: Carga asíncrona del archivo `.wasm` de EPANET.
- `simulator.ts`: Adaptadores para formatear el archivo INP de red de Cereté y leer presiones y flujos locales.
