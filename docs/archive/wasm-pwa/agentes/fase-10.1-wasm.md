# Rules: Fase 10.1 — WASM Engine (Simulación en Navegador)

**Versión:** 1.0  
**Aplica a:** Fase 10.1 exclusivamente  
**Última actualización:** 2026-05-26  
**Dependencia:** `.agents/rules/fase-9-estabilizacion.md` (reglas generales), Fase 9.6 completada

---

## 🎯 Principio Fundamental

**USAR EPANET-JS EXISTENTE, NO COMPILAR DESDE CERO.** El toolkit `epanet-js` (https://github.com/modelcreate/epanet-js) ya está compilado a WebAssembly, mantenido por la comunidad, y tiene API JavaScript limpia. Compilar EPANET manualmente con Emscripten es reinventar la rueda y consumir 2-3 semanas innecesarias.

---

## 🔧 Arquitectura del Motor WASM

```
┌─────────────────────────────────────────────────────────────┐
│  BROWSER (Cliente)                                          │
│  ┌──────────────────────────────────────────────────────┐  │
│  │  React UI (Main Thread)                              │  │
│  │  ├─ EscenariosWhatIf View                            │  │
│  │  ├─ useWasmSimulation hook                           │  │
│  │  └─ Performance Monitor (FPS, RAM)                   │  │
│  └──────────────────────────────────────────────────────┘  │
│                         │ (postMessage)                     │
│                         ▼                                   │
│  ┌──────────────────────────────────────────────────────┐  │
│  │  Web Worker (Background Thread)                      │  │
│  │  ├─ epanet-js WASM Engine                            │  │
│  │  ├─ Model Cache (IndexedDB)                          │  │
│  │  └─ Results Cache (LRU)                              │  │
│  └──────────────────────────────────────────────────────┘  │
└─────────────────────────────────────────────────────────────┘
                            │
                            │ (fallback si WASM falla)
                            ▼
┌─────────────────────────────────────────────────────────────┐
│  BACKEND (Servidor)                                         │
│  ┌──────────────────────────────────────────────────────┐  │
│  │  WNTR Engine (Python)                                │  │
│  │  ├─ Celery Worker (concurrency=1)                    │  │
│  │  └─ PostgreSQL (resultados históricos)               │  │
│  └──────────────────────────────────────────────────────┘  │
└─────────────────────────────────────────────────────────────┘
```

---

## 📦 epanet-js: API Correcta

### Reglas Obligatorias

1. **Instalación desde npm**
   ```bash
   cd frontend/bluemetrics-web
   npm install epanet-js
   npm install --save-dev @types/epanet-js  # Si existe
   ```

2. **API real de epanet-js (NO `ws.loadModule()`)**
   ```typescript
   import { Workspace, Project } from 'epanet-js';
   
   // 1. Crear workspace (sistema de archivos virtual)
   const ws = new Workspace();
   ws.writeFile('model.inp', inpContent);  // Escribir .inp en memoria
   
   // 2. Crear proyecto
   const project = new Project();
   project.open('model.inp', 'model.rpt', 'model.out');
   
   // 3. Ejecutar simulación
   project.solveH();  // Hydraulic simulation
   
   // 4. Leer resultados (NO son binarios, son métodos del objeto)
   const nodeIndex = project.getNodeIndex('J-123');
   const pressure = project.getNodeValue(nodeIndex, 'PRESSURE');  // mca
   const demand = project.getNodeValue(nodeIndex, 'DEMAND');      // L/s
   
   // 5. Cerrar proyecto
   project.close();
   ```

3. **NO usar la API de la EPA original**
   ```typescript
   // ❌ Prohibido — API antigua de EPA
   ws.loadModule();
   const results = ws.runH();
   
   // ✅ Correcto — API de modelcreate/epanet-js
   const project = new Project();
   project.solveH();
   ```

4. **Tipos TypeScript (si `@types/epanet-js` no existe)**
   ```typescript
   // frontend/bluemetrics-web/src/types/wasm.d.ts
   declare module 'epanet-js' {
     export class Workspace {
       writeFile(filename: string, content: string): void;
       readFile(filename: string): string;
       deleteFile(filename: string): void;
     }
   
     export class Project {
       open(inputFile: string, reportFile: string, outputFile: string): void;
       close(): void;
       solveH(): void;
       getCount(countType: 'NODE' | 'LINK'): number;
       getNodeId(index: number): string;
       getNodeIndex(id: string): number;
       getNodeValue(index: number, property: string): number;
       getLinkId(index: number): string;
       getLinkIndex(id: string): number;
       getLinkValue(index: number, property: string): number;
     }
   }
   ```

---

## 🧵 Web Workers: Obligatorio

### Reglas Obligatorias

1. **Simulaciones SIEMPRE en Web Worker**
   ```typescript
   // ❌ Prohibido — bloquea UI principal
   import { Project } from 'epanet-js';
   const project = new Project();
   project.solveH();  // Congela UI por 100-500ms
   
   // ✅ Correcto — en background thread
   const worker = new Worker(
     new URL('@/lib/wasm/epanet-worker.ts', import.meta.url),
     { type: 'module' }
   );
   worker.postMessage({ type: 'SIMULATE', modelInp });
   ```

2. **Estructura del Web Worker**
   ```typescript
   // frontend/bluemetrics-web/src/lib/wasm/epanet-worker.ts
   import { Workspace, Project } from 'epanet-js';
   
   const wrapper = new EpanetWrapper();
   
   self.onmessage = async (event: MessageEvent<WorkerMessage>) => {
     const { type, modelInp, modifications } = event.data;
     
     try {
       if (type === 'INIT') {
         await wrapper.initialize(modelInp);
         self.postMessage({ type: 'READY' });
       } else if (type === 'SIMULATE') {
         const result = await wrapper.simulate(modifications);
         self.postMessage({ type: 'RESULT', data: result });
       } else if (type === 'TERMINATE') {
         wrapper.dispose();
         self.close();
       }
     } catch (error) {
       self.postMessage({
         type: 'ERROR',
         message: error instanceof Error ? error.message : String(error)
       });
     }
   };
   ```

3. **Manejo de errores en main thread**
   ```typescript
   worker.onerror = (event) => {
     console.error('Worker error:', event.message);
     // Fallback a backend
     showToast('Usando servidor para esta simulación', 'info');
   };
   ```

4. **Cleanup al desmontar componente**
   ```typescript
   useEffect(() => {
     const worker = new Worker(...);
     
     return () => {
       worker.postMessage({ type: 'TERMINATE' });
       worker.terminate();
     };
   }, []);
   ```

---

## 🎯 Paridad Hidráulica: Validación Obligatoria

### Reglas Obligatorias

1. **Script de validación automático**
   ```bash
   # scripts/validate-wasm-parity.py
   python scripts/validate-wasm-parity.py epanet/modelos/cerete/red_activa.inp
   ```

2. **Umbrales de aceptación**
   ```python
   IDEAL_THRESHOLD = 0.1  # mca
   ACCEPTABLE_THRESHOLD = 0.5  # mca
   
   if max_delta <= IDEAL_THRESHOLD:
       print("✅ PASS (IDEAL)")
   elif max_delta <= ACCEPTABLE_THRESHOLD:
       print("✅ PASS (ACCEPTABLE)")
   else:
       print("❌ FAIL")
       sys.exit(1)
   ```

3. **Export `.inp` desde backend usando WNTR**
   ```python
   # ✅ Correcto — usar wn.write_inpfile()
   wn = wntr.network.WaterNetworkModel(inp_path)
   wn.write_inpfile('/tmp/export.inp')
   
   # ❌ Prohibido — construir .inp manualmente desde SQL
   # (propenso a errores de formato)
   ```

4. **Endpoint de export en backend**
   ```python
   # src/api/routers/red.py
   @router.get("/api/v1/red/{municipio_id}/export-inp")
   def export_inp(municipio_id: int):
       inp_path = f"/app/epanet/modelos/{municipio_codigo}/red_activa.inp"
       
       # Validación de integridad con WNTR
       wn = wntr.network.WaterNetworkModel(inp_path)
       
       # Hash SHA-256 para cache en IndexedDB
       with open(inp_path, 'rb') as f:
           file_hash = hashlib.sha256(f.read()).hexdigest()
       
       return FileResponse(
           inp_path,
           headers={"X-Content-SHA256": file_hash},
           media_type="text/plain"
       )
   ```

5. **Validación en CI**
   ```yaml
   # .github/workflows/ci.yml
   - name: Validate WASM parity
     run: |
       python scripts/validate-wasm-parity.py \
         epanet/modelos/cerete/red_activa.inp
   ```

---

## 💾 Memory Management: Estricto

### Reglas Obligatorias

1. **Límites de memoria**
   ```typescript
   const MEMORY_LIMIT_MB = 200;
   const CACHE_SIZE = 10;  // Últimos 10 resultados
   
   function checkMemoryUsage() {
     const memory = (performance as any).memory;
     if (memory) {
       const usedMB = memory.usedJSHeapSize / 1024 / 1024;
       if (usedMB > MEMORY_LIMIT_MB) {
         console.warn(`Memory usage high: ${usedMB.toFixed(2)}MB`);
         clearOldCacheEntries();
       }
     }
   }
   ```

2. **Cache LRU en IndexedDB**
   ```typescript
   // Guardar resultados recientes
   async function cacheResult(modelHash: string, result: SimulationResult) {
     const db = await openIndexedDB();
     const tx = db.transaction('cache', 'readwrite');
     const store = tx.objectStore('cache');
     
     await store.put({
       hash: modelHash,
       result,
       timestamp: Date.now()
     });
     
     // LRU eviction
     const allEntries = await store.getAllKeys();
     if (allEntries.length > CACHE_SIZE) {
       const oldest = allEntries.slice(0, allEntries.length - CACHE_SIZE);
       for (const key of oldest) {
         await store.delete(key);
       }
     }
   }
   ```

3. **Reutilizar instancia de epanet-js**
   ```typescript
   class EpanetWrapper {
     private project: Project | null = null;
     
     async simulate(modifications: ModelModification[]) {
       // Reutilizar project existente
       if (!this.project) {
         this.project = new Project();
       }
       
       // Aplicar modificaciones
       this.applyModifications(modifications);
       
       // Simular
       this.project.solveH();
       
       // Extraer resultados
       const nodes = this.extractNodeResults();
       
       // NO cerrar project aquí (reutilizar en próxima simulación)
       return { nodes };
     }
     
     dispose() {
       if (this.project) {
         this.project.close();
         this.project = null;
       }
     }
   }
   ```

4. **Benchmark de memory leaks**
   ```typescript
   // frontend/bluemetrics-web/src/lib/wasm/benchmark.ts
   export async function runBenchmark(modelInp: string, iterations = 50) {
     const wrapper = new EpanetWrapper();
     await wrapper.initialize(modelInp);
     
     const memories = [];
     
     for (let i = 0; i < iterations; i++) {
       const startMemory = (performance as any).memory?.usedJSHeapSize || 0;
       await wrapper.simulate([]);
       const endMemory = (performance as any).memory?.usedJSHeapSize || 0;
       
       memories.push((endMemory - startMemory) / 1024 / 1024);
     }
     
     const memoryPerIteration = memories.reduce((a, b) => a + b, 0) / memories.length;
     
     console.log(`Memory per iteration: ${memoryPerIteration.toFixed(2)}MB`);
     
     if (memoryPerIteration > 1.0) {
       throw new Error(`Memory leak detected: ${memoryPerIteration.toFixed(2)}MB/iter`);
     }
   }
   ```

---

## ⚡ Performance Targets

### Reglas Obligatorias

1. **Objetivos de performance**
   ```typescript
   const PERFORMANCE_TARGETS = {
     meanDuration_ms: 100,  // Red mediana (~500 nodos)
     maxDuration_ms: 200,
     memoryGrowth_MB: 200,  // Después de 50 iteraciones
     memoryPerIteration_MB: 1.0
   };
   ```

2. **Benchmark obligatorio en CI**
   ```yaml
   # .github/workflows/ci.yml
   - name: Run WASM benchmark
     run: |
       cd frontend/bluemetrics-web
       npm run benchmark
   ```

3. **Performance Monitor en UI**
   ```typescript
   // frontend/bluemetrics-web/src/components/PerformanceMonitor.tsx
   export function PerformanceMonitor() {
     const [metrics, setMetrics] = useState<PerformanceMetrics | null>(null);
     
     useEffect(() => {
       const interval = setInterval(() => {
         const memory = (performance as any).memory;
         if (memory) {
           setMetrics({
             memoryUsed: Math.round(memory.usedJSHeapSize / 1024 / 1024),
             memoryTotal: Math.round(memory.totalJSHeapSize / 1024 / 1024)
           });
         }
       }, 1000);
       
       return () => clearInterval(interval);
     }, []);
     
     if (!metrics) return null;
     
     const memoryPercent = (metrics.memoryUsed / metrics.memoryTotal) * 100;
     const isHighMemory = memoryPercent > 80;
     
     return (
       <div className={isHighMemory ? 'warning' : ''}>
         <span>💾 Memoria: {metrics.memoryUsed}MB / {metrics.memoryTotal}MB</span>
         {isHighMemory && (
           <div>⚠️ Uso de memoria alto. Considere recargar la página.</div>
         )}
       </div>
     );
   }
   ```

---

## 🔄 Fallback a Backend: Obligatorio

### Reglas Obligatorias

1. **Fallback automático si WASM falla**
   ```typescript
   async function simulateWithFallback(
     modelInp: string,
     modifications: ModelModification[]
   ): Promise<SimulationResult> {
     try {
       // Intentar WASM primero
       if (wasmEnabled && wasmReady) {
         const result = await wasmWorker.simulate(modelInp, modifications);
         return { source: 'wasm', data: result };
       }
     } catch (error) {
       console.warn('WASM simulation failed, falling back to backend:', error);
       showToast('Usando servidor para esta simulación', 'info');
     }
     
     // Fallback a backend
     const response = await fetch('/api/v1/simulaciones/manual', {
       method: 'POST',
       headers: { 'Content-Type': 'application/json' },
       body: JSON.stringify({ modifications })
     });
     
     if (!response.ok) {
       throw new Error(`Backend simulation failed: ${response.statusText}`);
     }
     
     const result = await response.json();
     return { source: 'backend', data: result };
   }
   ```

2. **Indicador visual de source**
   ```typescript
   const { isReady, isSimulating, simulate, source } = useWasmSimulation({
     modelInp,
     enabled: true,
     onFallback: (reason) => console.warn('Fallback:', reason)
   });
   
   return (
     <div>
       {source === 'wasm' && <span>⚡ Simulación instantánea</span>}
       {source === 'backend' && <span>🔄 Usando servidor</span>}
     </div>
   );
   ```

3. **Configuración de usuario**
   ```typescript
   // Permitir desactivar WASM manualmente
   const [wasmEnabled, setWasmEnabled] = useState(
     localStorage.getItem('wasmEnabled') !== 'false'
   );
   
   function toggleWasm() {
     const newValue = !wasmEnabled;
     setWasmEnabled(newValue);
     localStorage.setItem('wasmEnabled', String(newValue));
   }
   ```

---

## 🌐 Cross-Browser Testing

### Reglas Obligatorias

1. **Browsers soportados**
   ```markdown
   - Chrome 90+ (WebAssembly support)
   - Firefox 88+ (WebAssembly support)
   - Safari 14+ (WebAssembly support)
   - Edge 90+ (Chromium-based)
   ```

2. **Feature detection**
   ```typescript
   function isWasmSupported(): boolean {
     try {
       if (typeof WebAssembly === 'object' &&
           typeof WebAssembly.instantiate === 'function') {
         const module = new WebAssembly.Module(
           Uint8Array.of(0x0, 0x61, 0x73, 0x6d, 0x01, 0x00, 0x00, 0x00)
         );
         return module instanceof WebAssembly.Module;
       }
     } catch (e) {
       return false;
     }
     return false;
   }
   
   if (!isWasmSupported()) {
     console.warn('WebAssembly not supported, using backend');
     setWasmEnabled(false);
   }
   ```

3. **Testing manual en CI**
   ```yaml
   # .github/workflows/ci.yml
   - name: Test WASM in multiple browsers
     run: |
       cd frontend/bluemetrics-web
       npm run test:wasm:chrome
       npm run test:wasm:firefox
       npm run test:wasm:safari
   ```

---

## 🚫 Anti-Patrones Prohibidos en Fase 10.1

1. **Compilar EPANET manualmente con Emscripten**
   - Ya existe `epanet-js` compilado y mantenido
   - Compilar manualmente consume 2-3 semanas innecesarias

2. **Usar API antigua de EPA (`ws.loadModule()`)**
   - API de modelcreate/epanet-js es más limpia y moderna
   - `Workspace`, `Project`, `getNodeValue()` son los métodos correctos

3. **Simulaciones en main thread**
   - Bloquea UI por 100-500ms
   - Siempre usar Web Workers

4. **Sin fallback a backend**
   - WASM puede fallar en browsers antiguos
   - Siempre tener fallback automático

5. **Memory leaks**
   - WASM no libera memoria automáticamente
   - Monitorear y limitar uso de memoria

6. **Sin validación de paridad hidráulica**
   - WASM y WNTR pueden tener diferencias menores
   - Validar que delta < 0.5 mca (aceptable) o < 0.1 mca (ideal)

7. **Construir `.inp` manualmente desde SQL**
   - Propenso a errores de formato
   - Usar `wn.write_inpfile()` de WNTR

8. **Sin cache de modelos**
   - Descargar `.inp` en cada simulación es ineficiente
   - Cache en IndexedDB con hash SHA-256

9. **Sin performance monitoring**
   - No saber si hay memory leaks o degradación
   - Performance Monitor visible en UI

10. **Sin cross-browser testing**
    - WASM puede fallar en browsers antiguos
    - Testear en Chrome, Firefox, Safari, Edge

---

## 📊 Métricas de Éxito de Fase 10.1

| Métrica | Objetivo | Medición |
|---------|----------|----------|
| Mean duration | < 100ms | Benchmark (red mediana ~500 nodos) |
| Max duration | < 200ms | Benchmark |
| Memory growth | < 200MB | Después de 50 iteraciones |
| Memory per iteration | < 1MB | Benchmark |
| Paridad hidráulica (ideal) | < 0.1 mca | `validate-wasm-parity.py` |
| Paridad hidráulica (aceptable) | < 0.5 mca | `validate-wasm-parity.py` |
| Cache hit rate | > 70% | IndexedDB |
| Fallback rate | < 5% | Simulaciones que usan backend |
| Cross-browser support | 4/4 browsers | Chrome, Firefox, Safari, Edge |
| User satisfaction | > 4/5 | Encuesta post-implementación |

---

## 🎓 Mentalidad del Agente en Fase 10.1

1. **Usar epanet-js existente:** No compilar desde cero, ya está hecho
2. **Web Workers son obligatorios:** Nunca bloquear UI principal
3. **Paridad hidráulica es crítica:** Validar que WASM y WNTR coinciden
4. **Memory management estricto:** WASM no libera memoria automáticamente
5. **Fallback robusto:** Siempre tener plan B si WASM falla
6. **Performance es feature:** < 100ms hace que simulaciones se sientan instantáneas
7. **Cache inteligente:** IndexedDB para modelos y resultados recientes
8. **Cross-browser testing:** WASM puede fallar en browsers antiguos
9. **Export .inp desde backend:** Usar `wn.write_inpfile()`, no construir manualmente
10. **Monitor visible:** Performance Monitor en UI para detectar problemas

---

## 📚 Referencias

### Guías del Proyecto

- `.agents/rules/fase-9-estabilizacion.md` — Reglas generales
- `.agents/rules/fase-9.5-observabilidad.md` — Observabilidad
- `.agents/workflows/17-fase10.1-wasm-engine.md` — Workflow STEP a STEP
- `BlueMetrics_Guia_Construccion_v2.0.docx` — Sección de producción

### Recursos Externos

- [epanet-js (modelcreate)](https://github.com/modelcreate/epanet-js)
- [WebAssembly Documentation](https://webassembly.org/)
- [Web Workers API](https://developer.mozilla.org/en-US/docs/Web/API/Web_Workers_API)
- [IndexedDB API](https://developer.mozilla.org/en-US/docs/Web/API/IndexedDB_API)
- [Chrome DevTools Memory Profiler](https://developer.chrome.com/docs/devtools/memory-problems/)
- [WNTR Documentation](https://usepa.github.io/WNTR/)