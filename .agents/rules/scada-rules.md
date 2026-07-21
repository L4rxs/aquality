# Rules: Fase 10.4 — HMI SCADA (NO NEGOCIABLES)

## 🚨 Reglas de Arquitectura

### R1: Multi-Repo, NO Monorepo
```
✅ frontend/bluemetrics-scada/    ← Proyecto independiente
❌ NO usar TurboRepo, Nx, ni monorepo
❌ NO modificar frontend/bluemetrics-web/ ni pwa-cuadrillas/
```
**Razón**: Los pipelines CI/CD existentes (Fase 9.2) están optimizados para repos separados. Un monorepo rompería `.github/workflows/ci.yml` y `cd.yml`.

### R2: iTwinUI para Componentes, Tailwind SOLO para Layout
```tsx
// ✅ CORRECTO
<div className="flex h-screen w-screen">           {/* Tailwind: layout */}
  <Button styleType="cta">Simular</Button>          {/* iTwinUI: componente */}
  <Table data={data} columns={columns} />           {/* iTwinUI: componente */}
</div>

// ❌ INCORRECTO
<button className="bg-blue-500 text-white px-4">   {/* Tailwind: componente */}
```

### R3: ECharts con Canvas, NUNCA SVG
```typescript
// ✅ CORRECTO
import { CanvasRenderer } from 'echarts/renderers';
echarts.use([CanvasRenderer]);
<ReactEChartsCore opts={{ renderer: 'canvas' }} />

// ❌ PROHIBIDO
import { SVGRenderer } from 'echarts/renderers';
// Recharts, Nivo, Visx — todos usan SVG, colapsan con 50K puntos
```
**Razón**: STUMPY genera Matrix Profiles con 50,000+ puntos. SVG crea 50K nodos DOM = browser congelado. Canvas renderiza en GPU = 60 FPS.

### R4: NO Deck.gl
```
✅ MapLibre GL + Martin MVT + data-driven styling
❌ Deck.gl (añade 2MB al bundle, duplica funcionalidad)
```
**Razón**: MapLibre ya tiene `fill-extrusion` para 3D, shaders custom para animaciones. Deck.gl es overkill para este caso.

### R5: Zustand, NO Redux
```typescript
// ✅ CORRECTO
import { create } from 'zustand';
export const useScadaStore = create<State>((set) => ({...}));

// ❌ PROHIBIDO
import { configureStore } from '@reduxjs/toolkit';
```
**Razón**: Zustand ya es estándar en `frontend/bluemetrics-web/src/store/uiStore.ts`. Redux añade boilerplate innecesario.

---

## 🚨 Reglas de Rendimiento

### R6: Bundle Size Límites
```
Sprint 1: < 300KB gzip
Sprint 3: < 400KB gzip
Sprint 5: < 500KB gzip (final)
```
**Verificación**: `npm run build && du -sk dist | awk '{print $1}'`

### R7: Virtualización Obligatoria en Tablas
```tsx
// ✅ CORRECTO
import { useReactTable, getCoreRowModel } from '@tanstack/react-table';
// Con virtualización: @tanstack/react-virtual

// ❌ PROHIBIDO
data.map(row => <tr>...</tr>)  // Sin virtualizar
```

### R8: Lazy Loading por Feature
```tsx
// ✅ CORRECTO
const AnomalyDashboard = lazy(() => import('./features/stumpy/AnomalyDashboard'));
const ScenarioBuilder = lazy(() => import('./features/escenarios/ScenarioBuilder'));

// ❌ PROHIBIDO
import AnomalyDashboard from './features/stumpy/AnomalyDashboard';  // Eager
```

---

## 🚨 Reglas de Integración con Backend

### R9: Axios con HttpOnly Cookies
```typescript
// src/lib/api/client.ts
export const apiClient = axios.create({
  baseURL: import.meta.env.VITE_API_URL,
  withCredentials: true,  // CRÍTICO: transmite cookies HttpOnly JWT
  timeout: 30000,
});
```

### R10: Polling Inteligente para Celery
```typescript
// ✅ CORRECTO: Polling adaptativo
refetchInterval: (query) => {
  const estado = query.state.data?.estado;
  if (estado === 'completado' || estado === 'error') return false;
  return 2000;  // 2s mientras simula
}

// ❌ PROHIBIDO: Polling fijo infinito
refetchInterval: 2000  // Nunca para
```

### R11: WebSocket con Fallback
```typescript
// ✅ CORRECTO
useEffect(() => {
  const ws = new WebSocket(url);
  ws.onerror = () => {
    // Fallback a polling HTTP cada 10s
    startPolling();
  };
}, []);
```

---

## 🚨 Regles de UI/UX SCADA

### R12: Modo Oscuro Automático
```tsx
// ✅ CORRECTO
<ThemeProvider theme="os-match">  {/* Respeta OS preference */}

// ❌ PROHIBIDO
<ThemeProvider theme="light">     {/* Forzar light */}
```
**Razón**: Operadores trabajan turnos nocturnos. Modo oscuro reduce fatiga visual.

### R13: Fullscreen Sin Scroll
```css
/* src/styles/globals.css */
html, body, #root {
  width: 100%;
  height: 100%;
  overflow: hidden;  /* CRÍTICO: SCADA no tiene scroll */
}
```

### R14: Confirmación antes de Operar
```typescript
// ✅ CORRECTO
const handleToggle = async () => {
  if (!confirm(`¿Confirmar cambio de estado de ${valveId}?`)) return;
  await apiClient.post(`/scada/control/valvula/${valveId}`, {...});
};

// ❌ PROHIBIDO
const handleToggle = async () => {
  await apiClient.post(...);  // Sin confirmación
};
```

---

## 🚨 Reglas de Testing y CI/CD

### R15: CI Independiente
```yaml
# ✅ CORRECTO
.github/workflows/scada-ci.yml  # Nuevo workflow

# ❌ PROHIBIDO
Modificar .github/workflows/ci.yml
Modificar .github/workflows/cd.yml
```

### R16: Tests E2E Obligatorios
```typescript
// Mínimo 3 flujos críticos:
test('mapa → nodo → propiedades', ...)
test('STUMPY → clic anomalía → mapa centra', ...)
test('crear escenario → simular → resultados', ...)
```

### R17: Docker Image Límite
```
Tamaño máximo: 80MB
Base: nginx:alpine
Sin bind-mounts en producción
```

---

## 🚨 Reglas de Documentación

### R18: Comentarios en Español
```typescript
// ✅ CORRECTO
// Simula el escenario y actualiza el estado en la base de datos

// ❌ PROHIBIDO
// Simulate scenario and update database state
```

### R19: README por Feature
```
src/features/mapa/README.md
src/features/stumpy/README.md
src/features/escenarios/README.md
src/features/telecontrol/README.md
```

---

## ✅ Checklist Pre-Commit

Antes de cada commit, verificar:
- [ ] `npm run lint` sin errores
- [ ] `npx tsc --noEmit` sin errores de tipo
- [ ] `npm run build` exitoso
- [ ] Bundle size dentro del límite del sprint
- [ ] Tests E2E pasando (si aplica)
- [ ] Modo oscuro funciona
- [ ] No se modificaron archivos fuera de `frontend/bluemetrics-scada/`
- [ ] Commits en español con prefijo: `feat(scada):`, `fix(scada):`, `docs(scada):`

---

## 🆘 Cuándo Preguntar al Humano

**Pregunta SI**:
- El backend no tiene un endpoint necesario (ej: WebSocket SCADA)
- Una decisión de diseño afecta a otros frontends (Web Hub, PWA)
- El bundle size excede el límite por >20%
- Un test E2E falla intermitentemente

**NO preguntes SI**:
- Qué librería usar para gráficos (ECharts Canvas, siempre)
- Si usar monorepo (NO, siempre multi-repo)
- Qué design system usar (iTwinUI, siempre)
- Cómo manejar estado global (Zustand, siempre)
```

---

## 📋 Instrucciones de Uso

1. **Copia los 3 archivos** a tu estructura `.agents/`:
   ```bash
   mkdir -p .agents/{personas,workflows,rules}
   # Pega el contenido de cada archivo en su ubicación
   ```

2. **En tu IDE (Google Antigravity)**, cuando inicies una sesión de desarrollo:
   - **Activa la persona**: "Actúa como el Arquitecto SCADA definido en `.agents/personas/scada-architect.md`"
   - **Inicia el workflow**: "Ejecuta el Sprint 1 del workflow `.agents/workflows/fase-10.4-scada-hmi.md`"
   - **Refuerza con rules**: "Sigue estrictamente las reglas en `.agents/rules/scada-rules.md`"

3. **Comando típico para iniciar un sprint**:
   ```
   @scada-architect Ejecuta el Sprint 1 del workflow fase-10.4-scada-hmi.md. 
   Genera todos los archivos listados en "Archivos Clave a Generar" siguiendo 
   las reglas scada-rules.md. Empieza por el package.json y la estructura de 
   carpetas, luego el Shell SCADA, luego el cliente Axios, y finalmente las 
   capas MVT de MapLibre.
