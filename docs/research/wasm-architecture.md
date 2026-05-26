# Arquitectura de Web Worker para WASM Engine

## Diagrama de Flujo

```
┌─────────────────────────────────────────────────────────┐
│ Main Thread (React UI)                                  │
│                                                         │
│  useWasmSimulation hook                                 │
│  ├─ Inicializa worker (una vez)                        │
│  ├─ Envía mensaje: { type: 'SIMULATE', model: .inp }  │
│  ├─ Recibe resultado: { type: 'RESULT', data: {...} } │
│  └─ Maneja errores: { type: 'ERROR', message: '...' } │
└─────────────────────────────────────────────────────────┘
                          │
                          │ postMessage
                          ▼
┌─────────────────────────────────────────────────────────┐
│ Web Worker (Background Thread)                          │
│                                                         │
│  onmessage(event) {                                     │
│    if (event.data.type === 'SIMULATE') {               │
│      // 1. Cargar modelo .inp                          │
│      // 2. Ejecutar simulación EPANET                  │
│      // 3. Extraer resultados                          │
│      // 4. Enviar resultado a main thread              │
│    }                                                   │
│  }                                                     │
│                                                         │
│  epanet-js instance (WASM module)                       │
│  ├─ Carga .inp file                                    │
│  ├─ Ejecuta runH() (hydraulic simulation)              │
│  └─ Extrae node pressures, link flows                  │
└─────────────────────────────────────────────────────────┘
```

## API de Mensajería

### Main Thread → Worker

```typescript
// Inicializar worker con modelo
{
  type: 'INIT',
  modelInp: string  // Contenido del archivo .inp
}

// Ejecutar simulación
{
  type: 'SIMULATE',
  modifications?: Modification[]  // Cambios al modelo base
}

// Terminar worker (cleanup)
{
  type: 'TERMINATE'
}
```

### Worker → Main Thread

```typescript
// Worker listo
{
  type: 'READY',
  nodeCount: number,
  linkCount: number
}

// Resultado de simulación
{
  type: 'RESULT',
  data: {
    timestamp: string,
    duration_ms: number,
    nodes: {
      [nodeId: string]: {
        pressure: number,  // mca
        demand: number,    // L/s
        quality?: number   // mg/L (si aplica)
      }
    },
    links: {
      [linkId: string]: {
        flow: number,      // L/s
        velocity: number   // m/s
      }
    }
  }
}

// Error
{
  type: 'ERROR',
  message: string,
  stack?: string
}

// Progreso (opcional, para redes grandes)
{
  type: 'PROGRESS',
  percent: number  // 0-100
}
```

## Gestión de Memoria

### Problema
- WASM modules no liberan memoria automáticamente
- Cada simulación crea buffers que pueden acumularse
- Memory leaks causan crashes después de ~50 simulaciones

### Solución

1. **Reutilizar instancia de epanet-js:**
   - Crear UNA instancia al inicializar worker
   - Reutilizar para todas las simulaciones
   - Llamar `project.close()` después de cada simulación

2. **Limitar cache de resultados:**
   - Mantener solo últimos 10 resultados en memoria
   - Persistir en IndexedDB para acceso offline
   - LRU eviction cuando cache lleno

3. **Monitoreo de memoria:**
   - Exponer `performance.memory` (Chrome)
   - Alertar si uso > 200MB
   - Forzar garbage collection manual (si disponible)

## Estrategia de Fallback

### Cuándo activar fallback
1. WASM module falla al cargar (browser incompatible)
2. Simulación WASM falla (modelo inválido)
3. Memoria insuficiente (< 100MB libre)
4. Usuario desactiva WASM manualmente (configuración)

### Cómo funciona
```typescript
async function simulate(modelInp: string, modifications: Modification[]) {
  try {
    // Intentar WASM primero
    if (wasmEnabled && wasmReady) {
      const result = await wasmWorker.simulate(modelInp, modifications)
      return { source: 'wasm', data: result }
    }
  } catch (error) {
    console.warn('WASM simulation failed, falling back to backend:', error)
    // Mostrar toast notification al usuario
    showToast('Usando servidor para esta simulación', 'info')
  }

  // Fallback a backend
  const result = await backendApi.simulate(modelInp, modifications)
  return { source: 'backend', data: result }
}
```

### UX transparente
- Usuario no ve diferencia entre WASM y backend
- Indicador sutil en UI: "⚡ Simulación instantánea" vs "🔄 Procesando..."
- Toast notification solo si fallback ocurre: "Usando servidor para esta simulación"

## Testing Strategy

### Unit Tests
- Worker responde a mensajes correctamente
- Resultados WASM coinciden con backend (delta < 0.5 mca)
- Memory usage estable después de 100 simulaciones

### Integration Tests
- Frontend inicializa worker sin errores
- Simulaciones completan en < 100ms (red mediana)
- Fallback a backend funciona cuando WASM falla

### Performance Tests
- Benchmark: 500 nodos, 24 horas simulación
- Objetivo: < 100ms (WASM) vs 2-5 min (backend)
- Memory: < 200MB después de 50 simulaciones

### Browser Compatibility
- Chrome 90+ (WebAssembly support)
- Firefox 88+ (WebAssembly support)
- Safari 14+ (WebAssembly support)
- Edge 90+ (Chromium-based)
