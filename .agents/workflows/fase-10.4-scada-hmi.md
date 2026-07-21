# Workflow: Fase 10.4 — HMI SCADA con iTwinUI

## Objetivo
Construir el "Cockpit del Ingeniero": una plataforma HMI/SCADA independiente para que ingenieros hidráulicos operen la red, simulen escenarios y diagnostiquen anomalías en tiempo real.

## Ubicación del Proyecto
```
frontend/bluemetrics-scada/    ← NUEVO (multi-repo, NO monorepo)
```

## Stack Confirmado
```
React 18 + Vite 6 + TypeScript 5.6
@itwin/itwinui-react ^3.15.0 (componentes)
@itwin/itwinui-variables ^3.2.0 (design tokens)
maplibre-gl ^4.7.1 (mapas)
echarts ^5.5.1 + echarts-for-react ^3.0.2 (Canvas renderer)
@tanstack/react-table ^8.20.5 (tablas virtuales)
zustand ^5.0.2 (estado global)
axios ^1.7.7 (con withCredentials: true)
react-router-dom ^6.28.0
date-fns ^4.1.0
```

---

## 🎯 SPRINT 1 (Semanas 1-2): Mapa Completo + Panel de Propiedades

### Entregables
1. **Shell SCADA fullscreen** sin scroll (`overflow: hidden` en root)
2. **ThemeProvider** con `theme="os-match"` (modo oscuro automático)
3. **SideNavigation** iTwinUI con 4 módulos: Mapa, STUMPY, Escenarios, Tele-control
4. **MapLibre GL** conectado a Martin MVT (`http://localhost:3000`)
5. **Capas MVT**:
   - `tuberias` (líneas, grosor por `diametro_mm`, color por `presion_prom`)
   - `nodos` (círculos, tamaño por `tipo`, color por `presion_actual`)
6. **Panel lateral iTwinUI** que muestra propiedades al hacer clic en nodo/tubería
7. **Cliente Axios** con `withCredentials: true` (cookies HttpOnly JWT)

### Criterios de Aceptación
- [ ] `npm run dev` abre shell fullscreen sin scrollbars
- [ ] DevTools → Network muestra requests a `/tuberias/{z}/{x}/{y}.pbf`
- [ ] Clic en nodo rojo (<10 mca) abre panel lateral con ID, tipo, elevación, presión
- [ ] Bundle gzip < 300KB (`npm run build` → verificar)
- [ ] Modo oscuro activo cuando el OS está en dark mode

### Archivos Clave a Generar
```
src/
├── main.tsx
├── App.tsx                    # ThemeProvider wrapper
├── app/
│   └── layout.tsx             # SCADAShell
├── components/
│   └── layout/
│       ├── SCADAShell.tsx
│       ├── SideNavigation.tsx
│       └── TopBar.tsx
├── features/
│   └── mapa/
│       ├── HydraulicMap.tsx   # MapLibre + MVT layers
│       └── PropertiesPanel.tsx
├── lib/
│   ├── api/
│   │   ├── client.ts          # Axios con HttpOnly
│   │   └── endpoints.ts
│   └── maplibre/
│       └── styles.ts          # TUBERIAS_LAYER, NODOS_LAYER
└── store/
    ├── uiStore.ts
    └── scadaStore.ts
```

---

## 🎯 SPRINT 2 (Semanas 3-4): Dashboard STUMPY + N-HiTS

### Entregables
1. **Dashboard de anomalías** con TanStack Table (virtualizada)
2. **Gráfico Matrix Profile** con ECharts Canvas (50K+ puntos sin lag)
3. **Panel de predicción N-HiTS** (histórico 7d + predicción 24h + IC 95%)
4. **Click-to-focus**: clic en anomalía → mapa vuela al nodo (`map.flyTo()`)
5. **Refresco automático** cada 60s con `refetchInterval`

### Endpoints del Backend a Consumir
```typescript
GET /api/v1/alertas?tipo=stumpy_anomaly&atendida=false&municipio_id=1
GET /api/v1/kpis/prediccion_demanda?nodo_id=J-42&horas=24
GET /api/v1/telemetria/fusion/{nodo_id}?municipio_id=1
```

### Criterios de Aceptación
- [ ] ECharts renderiza 50K puntos con FPS > 55 en zoom/pan
- [ ] Tabla virtualiza 1000+ anomalías sin scroll nativo del browser
- [ ] Gráfico N-HiTS muestra 3 series: histórico, predicción, intervalo confianza
- [ ] Clic en fila de tabla centra el mapa en el nodo correspondiente

### Archivos Clave a Generar
```
src/features/
├── stumpy/
│   ├── AnomalyDashboard.tsx
│   ├── MatrixProfileChart.tsx    # ECharts Canvas
│   └── AnomalyTable.tsx          # TanStack Table
└── nhits/
    ├── ForecastPanel.tsx
    └── ForecastChart.tsx         # ECharts Canvas
```

---

## 🎯 SPRINT 3 (Semanas 5-6): Generador de Escenarios What-If

### Entregables
1. **Formulario iTwinUI** con Slider, ToggleSwitch, Select, LabeledInput
2. **Integración con Celery**:
   - POST `/api/v1/escenarios` → crea escenario (HTTP 201)
   - POST `/api/v1/escenarios/{id}/simular` → encola tarea (HTTP 202 + task_id)
   - GET `/api/v1/escenarios/{id}` con polling cada 2s hasta `estado='completado'`
3. **Toasts de progreso** iTwinUI: "Simulación encolada..." → "Modelo convergido"
4. **Vista comparativa** (base vs escenario) con gráfico de barras ECharts
5. **Mapa delta**: capa adicional coloreada por `presion_delta_mca` (semáforo)

### Tipos de Modificación Soportados
```typescript
type ModificacionTipo =
  | 'VALVE_STATUS'    // {nuevo_estado: 'open'|'closed'}
  | 'PIPE_DIAMETER'   // {diametro_mm: 200}
  | 'PUMP_STATUS'     // {nuevo_estado: 'open'|'closed'}
  | 'NODE_DEMAND'     // {nueva_demanda_ls: 4.5}
  | 'TANK_LEVEL'      // {nivel_inicial_m: 2.5}
```

### Criterios de Aceptación
- [ ] Crear escenario devuelve 201 con ID
- [ ] Simular devuelve 202 + task_id, polling detecta 'completado' en < 30s
- [ ] Toasts aparecen en cada transición de estado
- [ ] Gráfico comparativo muestra 4 categorías: mejoran, neutrales, empeoran leve, crítico
- [ ] Mapa renderiza capa delta con semáforo de 5 colores

### Archivos Clave a Generar
```
src/
├── features/
│   └── escenarios/
│       ├── ScenarioBuilder.tsx
│       ├── ModificationForm.tsx
│       ├── ComparisonView.tsx
│       └── DeltaLayer.tsx        # Capa MapLibre con semáforo
└── hooks/
    └── useSimulacion.ts          # create + simulate + poll
```

---

## 🎯 SPRINT 4 (Semanas 7-8): Tele-Control SCADA Bidireccional

### ⚠️ DEPENDENCIA CRÍTICA
Este sprint requiere que el backend tenga el endpoint:
```
POST /api/v1/scada/control/valvula/{valvula_id}
WebSocket /api/v1/scada/ws/{municipio_id}
```

**Si el backend NO tiene estos endpoints, genera primero**:
- `src/api/routers/scada_control.py` con WebSocket + operación virtual de válvulas
- Tarea Celery `simular_antes_de_operar` que valida impacto antes de commit

### Entregables
1. **Hook useWebSocket** con reconexión automática y fallback a polling
2. **Panel de control de válvulas** con ToggleSwitch + confirmación modal
3. **Actualización en tiempo real** del mapa (colores cambian cada 5s vía WS)
4. **Simulación previa obligatoria**: antes de ejecutar, simular impacto
5. **Rollback automático** si delta > 10 mca negativo en nodos críticos

### Criterios de Aceptación
- [ ] WebSocket conecta y recibe updates cada 5s
- [ ] Si WS falla, fallback a polling HTTP cada 10s
- [ ] Operar válvula muestra modal de confirmación
- [ ] Simulación previa se ejecuta antes de persistir comando
- [ ] Comando queda en tabla `comandos_scada` con estado `pendiente_aprobacion`

### Archivos Clave a Generar
```
src/
├── features/
│   └── telecontrol/
│       ├── ValveControl.tsx
│       ├── PumpControl.tsx
│       └── ControlPanel.tsx
└── hooks/
    └── useWebSocket.ts
```

---

## 🎯 SPRINT 5 (Semanas 9-10): Testing, Optimización y Producción

### Entregables
1. **Tests E2E con Playwright** (3 flujos críticos):
   - Mapa → nodo → propiedades
   - STUMPY → clic anomalía → mapa centra
   - Crear escenario → simular → ver resultados
2. **Dockerfile.scada** multi-stage (Nginx Alpine, < 80MB)
3. **nginx.conf** con proxy a API y Martin MVT, soporte WebSocket
4. **Workflow CI independiente** `.github/workflows/scada-ci.yml`:
   - NO modifica `ci.yml` ni `cd.yml` existentes
   - Build, lint, type-check, tests, bundle size check (< 2MB)
   - Publica imagen a `ghcr.io/{repo}/scada:latest`
5. **Documentación** `docs/SCADA_USO.md` para ingenieros beta

### Criterios de Aceptación
- [ ] 3 tests E2E pasando en CI
- [ ] Bundle gzip < 500KB
- [ ] Docker image < 80MB publicada en GHCR
- [ ] CI existente (`ci.yml`, `cd.yml`) sin modificaciones
- [ ] Lighthouse Performance > 80
- [ ] 3 ingenieros beta usando la plataforma 1 semana

### Archivos Clave a Generar
```
frontend/bluemetrics-scada/
├── e2e/
│   └── scada.spec.ts
├── Dockerfile.scada
├── nginx.conf
└── docs/
    └── SCADA_USO.md

.github/workflows/
└── scada-ci.yml                # NUEVO (independiente)
```

---

## 📊 Matriz de Endpoints del Backend a Consumir

| Módulo | Endpoint | Método | Sprint |
|--------|----------|--------|--------|
| Mapa | `/red/nodos` (GeoJSON) | GET | 1 |
| Mapa | `/red/tuberias` (GeoJSON) | GET | 1 |
| Mapa | `/telemetria/fusion/{nodo_id}` | GET | 1 |
| STUMPY | `/alertas?tipo=stumpy_anomaly` | GET | 2 |
| N-HiTS | `/kpis/prediccion_demanda` | GET | 2 |
| Escenarios | `/escenarios` | POST/GET | 3 |
| Escenarios | `/escenarios/{id}/simular` | POST | 3 |
| Escenarios | `/escenarios/{id}/comparacion` | GET | 3 |
| Tele-control | `/scada/control/valvula/{id}` | POST | 4 |
| Tele-control | `/scada/ws/{municipio_id}` | WS | 4 |

## 🚀 Comando Inicial
```bash
cd frontend/bluemetrics-scada
npm create vite@latest . -- --template react-ts
npm install @itwin/itwinui-react @itwin/itwinui-variables @itwin/itwinui-icons-react
npm install maplibre-gl echarts echarts-for-react
npm install @tanstack/react-table zustand axios react-router-dom date-fns
npm install -D @types/react @types/react-dom @types/geojson
npm install -D typescript vite vitest @playwright/test
npx playwright install --with-deps chromium
```
