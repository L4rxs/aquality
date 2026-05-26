# Evaluación de epanet-js para BlueMetrics

**Fecha:** 2026-05-26  
**Responsable:** WASM Performance Engineer

## Opciones Evaluadas

### 1. epanet-js (Recomendado)
- **Repo:** https://github.com/modelcreate/epanet-js
- **Versión:** 1.0.1 (2024)
- **Base:** EPANET 2.2 compilado a WASM con Emscripten
- **Tamaño:** ~2.5MB (WASM + JS wrapper)
- **Licencia:** MIT

**Ventajas:**
- API JavaScript limpia y bien documentada
- Soporte activo (último commit < 6 meses)
- Ejemplos de uso con Web Workers
- Compatible con TypeScript

**Desventajas:**
- Basado en EPANET 2.2 (backend usa WNTR que wrapper de EPANET 2.2)
- Sin soporte para quality simulation (solo hydraulic)
- Documentación limitada sobre memory management

### 2. wasm-epanet (Alternativa)
- **Repo:** https://github.com/USEPA/wasm-epanet
- **Versión:** 0.3.0 (2023)
- **Base:** EPANET 2.2 oficial de EPA
- **Tamaño:** ~3.1MB

**Ventajas:**
- Mantenido por EPA (autoridad oficial)
- Incluye quality simulation

**Desventajas:**
- API menos amigable (más bajo nivel)
- Menos ejemplos de integración web
- Sin soporte activo (último commit > 1 año)

### 3. Compilar EPANET propio (No recomendado)
- Compilar EPANET 2.2 con Emscripten manualmente
- **Tiempo estimado:** 2-3 semanas
- **Riesgo:** Alto (debugging de WASM complejo)

## Decisión: epanet-js

**Justificación:**
1. API JavaScript limpia reduce tiempo de integración
2. Tamaño menor (2.5MB vs 3.1MB)
3. Soporte activo de comunidad
4. Ejemplos de Web Workers disponibles
5. Calidad del agua no es crítica para what-if scenarios

## API Real de epanet-js

**Importante:** La API correcta NO es `ws.loadModule()`. La API real es:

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

## Limitaciones Conocidas

1. **Solo simulación hidráulica:** No soporta quality simulation (cloro, edad)
   - **Mitigación:** Para quality, fallback a backend
2. **EPANET 2.2 vs WNTR:** Posibles diferencias menores en resultados
   - **Mitigación:** Validación de paridad hidráulica en STEP 5
3. **Memory management:** Documentación limitada
   - **Mitigación:** Testing exhaustivo en STEP 6

## Próximos Pasos

1. Instalar epanet-js en proyecto
2. Crear wrapper TypeScript
3. Implementar Web Worker
4. Validar paridad con WNTR backend
