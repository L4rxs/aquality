# Reglas de Blue360 Platform (NO NEGOCIABLES)

Estas reglas son **obligatorias** para todo el código generado en Blue360 Platform.

---

## 🚨 Reglas de Arquitectura

### R1: Proyecto Independiente
**NUNCA** modificar archivos fuera de `frontend/blue360platform/`.

```
✅ frontend/blue360platform/src/features/mapa/HydraulicMap.tsx
❌ frontend/bluemetrics-web/src/App.tsx
❌ pwa-cuadrillas/src/main.tsx
❌ src/api/routers/red.py
```

**Razón:** Los frontends existentes (Web Hub, PWA Cuadrillas, HMI SCADA) están en producción. Cualquier cambio puede romper funcionalidad crítica.

---

### R2: Multi-Repo, NO Monorepo
Blue360 Platform es un proyecto **independiente**, NO parte de un monorepo.

```
✅ frontend/blue360platform/    ← Proyecto independiente
❌ NO usar TurboRepo, Nx, ni monorepo
❌ NO compartir código con otros frontends
```

**Razón:** Los pipelines CI/CD existentes están optimizados para repos separados. Un monorepo rompería `.github/workflows/ci.yml` y `cd.yml`.

---

### R3: Backend Intocable
**NUNCA** modificar el backend (`src/`) sin aprobación explícita del humano.

```
✅ Consumir endpoints existentes (GET /api/v1/red/nodos)
❌ Crear nuevos endpoints (POST /api/v1/scada/control)
❌ Modificar routers existentes
❌ Cambiar schemas de base de datos
```

**Razón:** El backend está en producción con 105 tests pasando. Cambios no autorizados pueden romper la API.

---

### R4: TypeScript Strict
Todo archivo `.ts` / `.tsx` debe compilar con `strict: true`. No usar `any` excepto en tipos de terceros sin definiciones.

```typescript
// ❌ MAL
const data: any = await fetchNodos();

// ✅ BIEN
const data: NodoFeatureCollection = await fetchNodos();
```

**Razón:** TypeScript strict previene errores en runtime y mejora la mantenibilidad.

---

### R5: ECharts Canvas, NUNCA SVG
ECharts SIEMPRE en modo Canvas. Nunca SVG renderer.

```typescript
// ✅ CORRECTO
import { CanvasRenderer } from 'echarts/renderers';
echarts.use([CanvasRenderer]);
<ReactEChartsCore opts={{ renderer: 'canvas' }} />

// ❌ PROHIBIDO
import { SVGRenderer } from 'echarts/renderers';
// Recharts, Nivo, Visx — todos usan SVG, colapsan con 50K puntos
```

**Razón:** STUMPY genera Matrix Profiles con 50,000+ puntos. SVG crea 50K nodos DOM = browser congelado. Canvas renderiza en GPU = 60 FPS.

---

### R6: MapLibre GL, NO Mapbox
Usar MapLibre GL JS para mapas, NO Mapbox GL.

```typescript
// ✅ CORRECTO
import maplibregl from 'maplibre-gl';
import 'maplibre-gl/dist/maplibre-gl.css';

// ❌ PROHIBIDO
import mapboxgl from 'mapbox-gl';
```

**Razón:** MapLibre es open-source y no requiere token. Mapbox requiere cuenta y tiene costos.

---

### R7: Zustand, NO Redux
Usar Zustand para estado global, NO Redux.

```typescript
// ✅ CORRECTO
import { create } from 'zustand';
export const useScadaStore = create<State>((set) => ({...}));

// ❌ PROHIBIDO
import { configureStore } from '@reduxjs/toolkit';
```

**Razón:** Zustand ya es estándar en `frontend/bluemetrics-web/src/store/uiStore.ts`. Redux añade boilerplate innecesario.

---

### R8: Axios con HttpOnly Cookies
Toda llamada a API debe usar Axios con `withCredentials: true`.

```typescript
// src/lib/api/client.ts
export const apiClient = axios.create({
  baseURL: import.meta.env.NEXT_PUBLIC_API_URL,
  withCredentials: true,  // CRÍTICO: transmite cookies HttpOnly JWT
  timeout: 30000,
});
```

**Razón:** Las cookies HttpOnly previenen ataques XSS. El backend ya está configurado para esto.

---

## 🚨 Reglas de Rendimiento

### R9: Bundle Size Límites
El bundle total debe ser menor a 500KB gzip.

| Fase | Límite (gzip) |
|------|--------------|
| Fase 1-3 | < 300KB |
| Fase 4-6 | < 400KB |
| Fase 7-11 | < 500KB (final) |

**Verificación:** `npm run build && du -sk .next | awk '{print $1}'`

---

### R10: Virtualización Obligatoria en Tablas
Toda tabla con más de 100 filas debe usar virtualización.

```typescript
// ✅ CORRECTO
import { useReactTable, getCoreRowModel } from '@tanstack/react-table';
import { useVirtualizer } from '@tanstack/react-virtual';

// ❌ PROHIBIDO
data.map(row => <tr>...</tr>)  // Sin virtualizar
```

**Razón:** Tablas con 1000+ filas sin virtualización congelan el browser.

---

### R11: Lazy Loading por Feature
Features pesadas deben usar lazy loading.

```typescript
// ✅ CORRECTO
const AnomalyDashboard = lazy(() => import('./features/stumpy/AnomalyDashboard'));
const ScenarioBuilder = lazy(() => import('./features/escenarios/ScenarioBuilder'));

// ❌ PROHIBIDO
import AnomalyDashboard from './features/stumpy/AnomalyDashboard';  // Eager
```

**Razón:** Lazy loading reduce el bundle inicial y mejora el tiempo de carga.

---

### R12: Polling Inteligente para Celery
Usar polling adaptativo, NO polling fijo infinito.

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

**Razón:** Polling fijo desperdicia recursos y satura el backend.

---

## 🚨 Reglas de UI/UX

### R13: Diseño Pixel-Perfect de epanet-js/Placemark
El diseño visual debe ser **idéntico** a epanet-js/Placemark, no "parecido".

```
✅ Layout mapa-first (mapa 100% del viewport)
✅ Paneles flotantes con backdrop-blur-md
✅ Sidebar compacto 48px con solo iconos
✅ Toolbars flotantes sobre el mapa
✅ Bottom bar con información contextual
✅ Paleta oscura sofisticada (azul-negro profundo #0A0E1A)
✅ Tipografía Inter con tabular-nums para datos
```

**Razón:** epanet-js/Placemark es el gold standard de interfaces GIS profesionales. Copiar su diseño garantiza una UI de clase mundial.

---

### R14: Modo Oscuro Automático
Usar ThemeProvider que respeta la preferencia del sistema operativo.

```typescript
// ✅ CORRECTO
<ThemeProvider attribute="class" defaultTheme="system" enableSystem>
  <Blue360Shell />
</ThemeProvider>

// ❌ PROHIBIDO
<ThemeProvider theme="light">     {/* Forzar light */}
```

**Razón:** Los operadores trabajan en turnos nocturnos. El modo oscuro reduce la fatiga visual.

---

### R15: Fullscreen Sin Scroll
El layout principal DEBE ocupar 100% del viewport sin scroll.

```css
/* src/styles/globals.css */
html, body, #root {
  margin: 0;
  padding: 0;
  width: 100vw;
  height: 100vh;
  overflow: hidden;  /* CRÍTICO: SCADA no tiene scroll */
}
```

**Razón:** Las interfaces SCADA/GIS profesionales son fullscreen. El scroll rompe la inmersión.

---

### R16: Confirmación antes de Operar
Toda operación que modifique el modelo debe pedir confirmación.

```typescript
// ✅ CORRECTO
const handleToggle = async () => {
  if (!confirm(`¿Confirmar cambio de estado de ${valveId}?`)) return;
  await apiClient.post(`/escenarios`, {...});
};

// ❌ PROHIBIDO
const handleToggle = async () => {
  await apiClient.post(...);  // Sin confirmación
};
```

**Razón:** Operaciones sin confirmación pueden causar cambios accidentales en el modelo.

---

## 🚨 Reglas de Integración

### R17: Gemelo Digital Puro (Sin Telemetría IoT)
Blue360 Platform es un **gemelo digital puro**, NO incluye telemetría IoT.

```
✅ INCLUIR:
- Simulación hidráulica (EPANET/WNTR solo en el backend; el motor WASM se retiró en F4)
- IA predictiva (N-HiTS demanda 24h, STUMPY anomalías)
- Escenarios what-if (8 tipos de modificaciones)
- Watermain Shutdown (análisis de impacto de cierres)
- Tele-control virtual (operar válvulas en el MODELO, no en campo)

❌ EXCLUIR:
- Telemetría IoT/SCADA (Fase 7 completa)
- Sensores físicos
- Fusión gemelo-sensor
- WebSocket en tiempo real
- PWA o modo offline (descartado: plan maestro §1.2)
```

**Razón:** El alcance es gemelo digital puro. La telemetría IoT ya está implementada en el HMI SCADA (Fase 10.4).

---

### R18: Variables de Entorno
Todas las URLs externas vienen de `import.meta.env.NEXT_PUBLIC_*`. Nunca hardcodear URLs.

```typescript
// ✅ CORRECTO
const API_URL = import.meta.env.NEXT_PUBLIC_API_URL;

// ❌ PROHIBIDO
const API_URL = 'http://localhost:8000';
```

**Razón:** Hardcodear URLs dificulta el despliegue en diferentes entornos (desarrollo, staging, producción).

---

### R19: Manejo de Errores API
Toda llamada a API debe tener manejo de error con feedback visual al usuario.

```typescript
try {
  const nodos = await fetchNodos(municipioId);
  setNodos(nodos);
} catch (error) {
  toast.error('Error al cargar nodos de la red');
  console.error('[BLUE360] fetchNodos failed:', error);
}
```

**Razón:** Errores sin feedback confunden al usuario y dificultan el debugging.

---

## 🚨 Reglas de Testing y CI/CD

### R20: CI Independiente
Crear workflow de CI independiente, NO modificar workflows existentes.

```yaml
# ✅ CORRECTO
.github/workflows/blue360-ci.yml  # Nuevo workflow

# ❌ PROHIBIDO
Modificar .github/workflows/ci.yml
Modificar .github/workflows/cd.yml
```

**Razón:** Los workflows existentes están optimizados para otros frontends. Un workflow independiente permite configuración específica para Blue360.

---

### R21: Tests E2E Obligatorios
Mínimo 5 flujos críticos deben tener tests E2E con Playwright.

```typescript
// Flujos obligatorios:
test('mapa → nodo → propiedades', ...)
test('STUMPY → clic anomalía → mapa centra', ...)
test('crear escenario → simular → resultados', ...)
test('watermain → seleccionar tubería → análisis', ...)
test('telecontrol → seleccionar válvula → simular → confirmar', ...)
```

**Razón:** Tests E2E garantizan que los flujos críticos funcionan end-to-end.

---

### R22: Docker Image Límite
La imagen Docker debe ser menor a 80MB.

```dockerfile
# ✅ CORRECTO
FROM node:20-alpine AS builder
# ... build stage ...
FROM nginx:alpine
COPY --from=builder /app/dist /usr/share/nginx/html

# ❌ PROHIBIDO
FROM node:20  # Imagen completa ~1GB
```

**Razón:** Imágenes grandes aumentan el tiempo de despliegue y el costo de almacenamiento.

---

## 🚨 Reglas de Documentación

### R23: Comentarios en Español
Todos los comentarios de código en **español**. Variables y funciones en **inglés**.

```typescript
// ✅ CORRECTO
// Carga los nodos de la red hidráulica del municipio seleccionado
export async function fetchNodos(municipioId: number): Promise<NodoFeatureCollection> {
  // ...
}

// ❌ PROHIBIDO
// Load hydraulic network nodes for the selected municipality
```

**Razón:** El equipo de desarrollo y los usuarios finales son hispanohablantes. Comentarios en español mejoran la mantenibilidad.

---

### R24: README por Feature
Cada carpeta en `src/features/` DEBE tener un `README.md` con:

1. Descripción del feature
2. Componentes incluidos
3. Endpoints consumidos
4. Screenshot o diagrama (si aplica)

```
src/features/mapa/README.md
src/features/stumpy/README.md
src/features/nhits/README.md
src/features/escenarios/README.md
src/features/watermain/README.md
src/features/telecontrol/README.md
src/features/balance/README.md
src/features/calidad/README.md
src/features/reportes/README.md
```

**Razón:** READMEs por feature facilitan el onboarding de nuevos desarrolladores.

---

### R25: Logging Estructurado
Prefijo `[BLUE360]` en todos los console.log del frontend.

```typescript
console.log('[BLUE360] Mapa inicializado', { center, zoom });
console.error('[BLUE360] Error cargando tiles MVT:', error);
```

**Razón:** Logs con prefijo facilitan el filtrado y debugging.

---

## ✅ Checklist Pre-Commit

Antes de cada commit, verificar:

- [ ] `npm run build` sin errores
- [ ] `npm run lint` sin warnings
- [ ] Todos los tipos explícitos (no `any`)
- [ ] Variables de entorno via `import.meta.env`
- [ ] Comentarios en español
- [ ] Logging con prefijo `[BLUE360]`
- [ ] Bundle size dentro del límite de la fase actual
- [ ] Tests E2E pasando (si aplica)
- [ ] Modo oscuro funciona
- [ ] No se modificaron archivos fuera de `frontend/blue360platform/`
- [ ] Commits en español con prefijo: `feat(blue360):`, `fix(blue360):`, `docs(blue360):`

---

## 🆘 Cuándo Preguntar al Humano

### Pregunta SI
- El backend no tiene un endpoint necesario (ej: WebSocket SCADA)
- Una decisión de diseño afecta a otros frontends (Web Hub, PWA)
- El bundle size excede el límite por >20%
- Un test E2E falla intermitentemente
- No está claro cómo integrar una feature del backend
- Se requiere crear un nuevo endpoint en el backend

### NO preguntes SI
- Qué librería usar para gráficos (ECharts Canvas, siempre)
- Si usar monorepo (NO, siempre multi-repo)
- Qué motor de mapas usar (MapLibre GL, siempre)
- Cómo manejar estado global (Zustand, siempre)
- Qué diseño visual seguir (epanet-js/Placemark, siempre)
- Si incluir telemetría IoT (NO, siempre gemelo digital puro)

---

## 📚 Recursos de Referencia

### epanet-js/Placemark
- Repo: https://github.com/epanet-js/epanet-js
- Demo: https://app.epanet-js.org
- Licencia: FSL-1.1-MIT (tienes licencia especial para uso comercial)

### Watermain Shutdown
- Repo: https://github.com/modelcreate/watermain-shutdown
- Demo: https://shutdown.modelcreate.com/
- Licencia: AGPL-3.0 (tienes licencia especial para uso comercial)

### BlueMetrics Backend
- Documentación: `docs/` en el repo
- API: http://localhost:8000/docs (Swagger UI)
- Fases completadas: 1-10.3

### MapLibre GL JS
- Docs: https://maplibre.org/maplibre-gl-js/docs/
- MVT integration: `addSource({type: 'vector', tiles: [...]})`

### ECharts
- Docs: https://echarts.apache.org/en/option.html
- Canvas renderer: `import {CanvasRenderer} from 'echarts/renderers'`

### TanStack Table
- Docs: https://tanstack.com/table/latest
- Virtualización: `@tanstack/react-virtual`

### shadcn/ui
- Docs: https://ui.shadcn.com/
- Componentes: Button, Card, Badge, Input, Label, Switch, Slider, Select, Dialog, Sheet, Tooltip, Separator, ScrollArea, DropdownMenu, Command, Tabs, Table, Avatar, Skeleton, Toast

---

**Última actualización:** 2026-05-29  
**Versión:** 1.0  
**Mantenido por:** Blue360 Architecture Team
