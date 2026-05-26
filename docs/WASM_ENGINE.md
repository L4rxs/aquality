# WASM Engine - BlueMetrics

El motor WASM de BlueMetrics permite realizar simulaciones hidráulicas instantáneas (< 100ms) directamente en el navegador del usuario final, sin necesidad de realizar peticiones al backend para los cálculos. Esto mejora drásticamente la experiencia de usuario (UX) al permitir análisis "what-if" en tiempo real y sienta las bases para el funcionamiento offline de las cuadrillas en campo.

## Arquitectura

El motor está construido sobre `epanet-js` (versión compilada a WebAssembly de EPANET 2.2). Para evitar bloquear el hilo principal de React durante las simulaciones, el motor WASM se ejecuta en un **Web Worker** dedicado.

### Componentes Principales

1. **`epanet-wrapper.ts`**: Wrapper TypeScript orientado a objetos que encapsula la API cruda de `epanet-js` (`Project`, `Workspace`) proveyendo una interfaz asíncrona segura (`initialize`, `simulate`, `dispose`).
2. **`epanet-worker.ts`**: Web Worker que recibe las instrucciones desde el hilo principal, instancia el wrapper y le envía los resultados o errores.
3. **`useWasmSimulation.ts`**: Hook de React utilizado por la UI. Se encarga de instanciar el Worker, enviar mensajes de inicialización/simulación y manejar un **fallback automático al backend** en caso de que el WASM falle (ej. browser incompatible, Out of Memory).
4. **`benchmark.ts` y `PerformanceMonitor.tsx`**: Scripts y componentes de UI para monitorear en tiempo real el consumo de memoria del cliente, advirtiendo sobre posibles Memory Leaks si la RAM consumida excede los umbrales seguros (~200MB).

## Interfaz de Fallback

Dado que WebAssembly no está soportado en el 100% de los entornos (o puede fallar localmente por memoria), el sistema incorpora un fallback automático. El Hook `useWasmSimulation` interceptará la excepción y enrutará la petición de simulación hacia el backend (WNTR/Python).

La variable `source` retornada por el hook indica el origen de los resultados (`'wasm'` o `'backend'`) permitiendo al frontend mostrar un indicador visual ("⚡ Simulación instantánea" vs "🔄 Usando servidor").

## Paridad Hidráulica

El motor en el navegador fue diseñado para producir los mismos resultados que el backend basado en WNTR. Para asegurar la paridad a lo largo del tiempo, existe un script de validación automático `scripts/validate-wasm-parity.py`.

**Umbrales Aceptados:**
- IDEAL: delta <= 0.1 mca
- ACEPTABLE: delta <= 0.5 mca

## Limitaciones Conocidas

- **Solo Simulación Hidráulica:** La implementación actual de `epanet-js` carece del componente de simulación de calidad de agua (cloro, edad del agua). Para estos requerimientos, el sistema utilizará invariablemente el backend.
- **Memoria Manual:** WASM requiere la liberación explícita de la memoria; por lo tanto, el uso de `project.close()` y la reutilización cuidadosa de la instancia principal son obligatorios en toda modificación.
