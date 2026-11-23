# Workflow: Construcción de Blue360 Platform

> **Histórico.** Las partes de este flujo que usan `epanet-js`/WASM o un modo offline ya no aplican: desde F4 todo cálculo hidráulico vive en el backend y no hay PWA (`docs/proximos-pasos/PLAN_MAESTRO.md` §1.2, `docs/archive/wasm-pwa/`). La fuente de verdad es el plan maestro.

## Objetivo

Construir **Blue360 Platform**, un gemelo digital hidráulico de nueva generación basado en epanet-js/Placemark, que conecta al backend BlueMetrics existente y explota el 100% de sus capacidades (Fases 1-10) + análisis de impacto de cierres (Watermain Shutdown).

## Ubicación del Proyecto

```
frontend/blue360platform/    ← Proyecto NUEVO e independiente
```

## Stack Tecnológico

```
NextJS 14+ (App Router)
React 18+ + TypeScript (strict mode)
Tailwind CSS v4 (CSS-first config)
MapLibre GL JS + Martin MVT (vector tiles)
ECharts Canvas (NO SVG)
Zustand (estado global)
TanStack Query (data fetching)
Axios (HTTP client con withCredentials)
Framer Motion (animaciones)
Lucide React (iconos)
epanet-js (WASM para simulación local)
Watermain Shutdown (análisis de cierres)
```

---

## 🎯 FASE 1: Setup del Proyecto (2 horas)

### Objetivo
Crear la estructura base del proyecto con todas las dependencias instaladas y configuradas.

### Entregables
1. Proyecto NextJS inicializado en `frontend/blue360platform/`
2. Dependencias instaladas (Tailwind, shadcn/ui, MapLibre, ECharts, etc.)
3. Configuración de Tailwind con paleta de colores epanet-js
4. Estructura de carpetas creada
5. Variables de entorno configuradas
6. Cliente Axios con HttpOnly cookies

### Acciones Detalladas

#### 1.1 Inicializar proyecto NextJS
- Crear carpeta `frontend/blue360platform/`
- Ejecutar `npx create-next-app@latest` con TypeScript + Tailwind + App Router
- Configurar `tsconfig.json` con strict mode y alias `@/`

#### 1.2 Instalar dependencias core
- Tailwind CSS v4: `tailwindcss`, `@tailwindcss/vite`
- UI components: Instalar shadcn/ui CLI y componentes base (button, card, badge, input, label, switch, slider, select, dialog, sheet, tooltip, separator, scroll-area, dropdown-menu, command, tabs, table, avatar, skeleton, toast)
- Mapas: `maplibre-gl`, `@types/maplibre-gl`
- Gráficos: `echarts`, `echarts-for-react`
- Estado: `zustand`
- Data fetching: `@tanstack/react-query`, `axios`
- Animaciones: `framer-motion`
- Iconos: `lucide-react`
- Utilidades: `clsx`, `tailwind-merge`, `class-variance-authority`, `date-fns`
- epanet-js: Clonar desde https://github.com/epanet-js/epanet-js y extraer el paquete WASM
- Watermain Shutdown: Clonar desde https://github.com/modelcreate/watermain-shutdown y extraer lógica de análisis

#### 1.3 Configurar Tailwind CSS v4 (CSS-first)
- Crear `src/styles/globals.css` con `@import 'tailwindcss'`
- Definir paleta de colores epanet-js/Placemark usando `@theme`:
  - Fondos: `--bg-base: #0A0E1A`, `--bg-surface: #111827`, `--bg-elevated: #1F2937`
  - Bordes: `--border-subtle: rgba(255,255,255,0.08)`, `--border-default: rgba(255,255,255,0.12)`
  - Estados SCADA: `--status-normal: #10B981`, `--status-warning: #F59E0B`, `--status-alarm: #EF4444`, `--status-info: #3B82F6`
  - Acentos: `--accent-water: #06B6D4`, `--accent-pressure: #8B5CF6`
  - Texto: `--text-primary: #F9FAFB`, `--text-secondary: #9CA3AF`
- Configurar fuentes: Inter (sans), JetBrains Mono (mono)
- Reset fullscreen: `html, body, #root { overflow: hidden; width: 100vw; height: 100vh }`

#### 1.4 Configurar variables de entorno
- Crear `.env.local` con:
  - `NEXT_PUBLIC_API_URL=http://localhost:8000`
  - `NEXT_PUBLIC_MARTIN_URL=http://localhost:3001`
  - `NEXT_PUBLIC_DEFAULT_MUNICIPIO_ID=1`

#### 1.5 Crear cliente Axios
- Archivo: `src/lib/api/client.ts`
- Configurar `baseURL` desde `NEXT_PUBLIC_API_URL`
- Habilitar `withCredentials: true` (HttpOnly JWT cookies)
- Timeout: 30 segundos
- Interceptor para refresh de token automático
- Logging con prefijo `[BLUE360]`

#### 1.6 Crear utilidad `cn()`
- Archivo: `src/lib/utils.ts`
- Implementar función `cn()` usando `clsx` + `tailwind-merge` para combinar clases de Tailwind

#### 1.7 Crear estructura de carpetas
```
src/
├── app/                      # NextJS App Router
│   ├── layout.tsx            # Root layout con ThemeProvider
│   ├── page.tsx              # Página principal (mapa)
│   ├── mapa/page.tsx         # Vista de mapa
│   ├── stumpy/page.tsx       # Dashboard anomalías
│   ├── nhits/page.tsx        # Predicción demanda
│   ├── escenarios/page.tsx   # What-if
│   ├── watermain/page.tsx    # Análisis cierres
│   ├── telecontrol/page.tsx  # Control virtual
│   ├── balance/page.tsx      # Balance hídrico
│   ├── calidad/page.tsx      # Calidad agua
│   └── reportes/page.tsx     # Reportes SSPD
├── components/
│   ├── layout/               # Shell, Sidebar, StatusBar
│   ├── scada/                # Componentes SCADA custom
│   └── ui/                   # Componentes base (shadcn-style)
├── features/
│   ├── mapa/                 # Mapa + capas MVT
│   ├── stumpy/               # Dashboard anomalías
│   ├── nhits/                # Predicción
│   ├── escenarios/           # What-if
│   ├── watermain/            # Shutdown analysis
│   ├── telecontrol/          # Control virtual
│   ├── balance/              # Balance hídrico
│   ├── calidad/              # Calidad agua
│   └── reportes/             # Reportes SSPD
├── lib/
│   ├── api/                  # Cliente Axios + endpoints
│   ├── maplibre/             # Estilos capas
│   ├── epanet/               # Wrapper epanet-js WASM
│   ├── watermain/            # Lógica shutdown analysis
│   └── utils/                # Helpers
├── store/                    # Zustand stores
└── types/                    # Tipos TypeScript
```

### Criterios de Aceptación
- [ ] `npm run build` sin errores
- [ ] `npm run dev` inicia sin errores
- [ ] Tailwind reconoce la paleta de colores custom
- [ ] Cliente Axios conecta al backend (probar con `/health`)
- [ ] Estructura de carpetas creada según especificación

---

## 🎯 FASE 2: Componentes Base y Shell SCADA (4 horas)

### Objetivo
Crear los componentes UI base y el shell principal de la aplicación con diseño pixel-perfect de epanet-js/Placemark.

### Entregables
1. Componentes SCADA custom (PressureGauge, StatusIndicator, ValveControl, TankLevel, MetricTile, FloatingPanel)
2. Shell SCADA (layout mapa-first)
3. Sidebar compacto (48px, solo iconos, expandible)
4. StatusBar inferior (coordenadas, zoom, estado)
5. ThemeProvider con modo oscuro automático

### Acciones Detalladas

#### 2.1 Crear componentes SCADA custom
Ubicación: `src/components/scada/`

**PressureGauge.tsx**
- Gauge circular SVG minimalista
- Colores semáforo: <10 mca rojo, 10-20 ámbar, >20 verde
- Tipografía Inter con tabular-nums
- Animación suave al cambiar valor

**StatusIndicator.tsx**
- LED circular de 8px
- Animación pulse cuando está en alarma
- Estados: normal (verde), warning (ámbar), alarm (rojo pulsante), offline (gris)

**ValveControl.tsx**
- Switch horizontal con icono de válvula SVG
- Indicador de flujo animado (partículas moviéndose cuando está abierta)
- Tooltip con estado actual

**TankLevel.tsx**
- Barra vertical 200px × 24px
- Gradiente cyan→violet según nivel
- Porcentaje numérico al lado
- Marcas de nivel mínimo/máximo

**MetricTile.tsx**
- Card con número grande (text-3xl font-bold)
- Delta porcentual (verde si mejora, rojo si empeora)
- Mini sparkline SVG integrado
- Icono contextual

**FloatingPanel.tsx**
- Contenedor universal con backdrop-blur-md
- bg-bg-surface/85 border border-border-subtle
- Bordes redondeados (rounded-lg)
- Sombra sutil (shadow-xl)
- Props: title, children, onClose, position

#### 2.2 Crear ThemeProvider
Archivo: `src/components/ThemeProvider.tsx`
- Detectar preferencia del sistema operativo (prefers-color-scheme)
- Persistir en localStorage
- Aplicar clase `dark` al root element
- Proveer hook `useTheme()` para cambiar tema manualmente

#### 2.3 Crear Shell SCADA
Archivo: `src/components/layout/Blue360Shell.tsx`
- Layout mapa-first: el mapa ocupa 100% del viewport
- Grid CSS: `[sidebar 48px] [main 1fr]`
- Slot para contenido principal (Outlet de NextJS)
- Paneles flotan encima con posición absoluta

#### 2.4 Crear AppSidebar
Archivo: `src/components/layout/AppSidebar.tsx`
- Ancho colapsado: 48px (solo iconos Lucide)
- Ancho expandido: 220px (iconos + texto)
- Animación con Framer Motion (hover para expandir)
- 9 módulos: Mapa, STUMPY, N-HiTS, Escenarios, Watermain, Telecontrol, Balance, Calidad, Reportes
- Indicador de módulo activo
- Logo en la parte superior

#### 2.5 Crear StatusBar
Archivo: `src/components/layout/StatusBar.tsx`
- Posición: bottom-4 left-1/2 -translate-x-1/2
- Fondo: backdrop-blur-md bg-bg-surface/85
- Bordes: rounded-full border border-border-subtle
- Contenido:
  - Coordenadas del cursor (lat, lon)
  - Nivel de zoom del mapa
  - Municipio activo
  - Contador de alarmas activas
  - Estado de conexión al backend
  - Reloj en tiempo real

#### 2.6 Actualizar layout.tsx
Archivo: `src/app/layout.tsx`
- Envolver app con ThemeProvider
- Aplicar fuentes Inter y JetBrains Mono
- Configurar metadata (title, description)

### Criterios de Aceptación
- [ ] Todos los componentes SCADA renderizan sin errores
- [ ] Shell SCADA ocupa 100% del viewport sin scroll
- [ ] Sidebar colapsa a 48px y expande a 220px con animación
- [ ] StatusBar muestra coordenadas del cursor al mover el mouse
- [ ] Modo oscuro automático funciona según preferencia del OS
- [ ] Paleta de colores epanet-js aplicada correctamente

---

## 🎯 FASE 3: Mapa Hidráulico con Capas MVT (3 horas)

### Objetivo
Implementar el mapa interactivo con MapLibre GL JS, cargando capas MVT de Martin (nodos + tuberías) con data-driven styling.

### Entregables
1. Componente HydraulicMap con MapLibre GL
2. Capas MVT de nodos y tuberías desde Martin
3. Data-driven styling por presión y diámetro
4. Toolbar flotante sobre el mapa
5. PropertiesPanel (Sheet lateral con propiedades del elemento seleccionado)
6. Click handlers para seleccionar nodos/tuberías

### Acciones Detalladas

#### 3.1 Crear componente HydraulicMap
Archivo: `src/features/mapa/HydraulicMap.tsx`
- Inicializar MapLibre GL en un contenedor div
- Configurar estilo base: `mapbox://styles/mapbox/dark-v11` (o equivalente open-source)
- Centro inicial: Cereté, Córdoba (-75.79, 8.88)
- Zoom inicial: 13
- maxZoom: 16
- pitchWithRotate: false
- Añadir NavigationControl (top-right)

#### 3.2 Configurar capas MVT de Martin
- Fuente `nodos`: `${NEXT_PUBLIC_MARTIN_URL}/nodos/{z}/{x}/{y}.pbf`
- Fuente `tuberias`: `${NEXT_PUBLIC_MARTIN_URL}/tuberias/{z}/{x}/{y}.pbf`
- Capa `nodos-circle`:
  - Tipo: circle
  - Radio: interpolate por zoom (4px en zoom 10, 8px en zoom 16)
  - Color: interpolate por `presion_actual` (rojo <10, ámbar 10-20, verde >20)
  - Stroke: blanco 2px
- Capa `tuberias-line`:
  - Tipo: line
  - Grosor: interpolate por `diametro_mm` (2px en 50mm, 8px en 400mm)
  - Color: interpolate por `presion_prom` (mismo semáforo que nodos)
  - Opacidad: 0.85

#### 3.3 Implementar click handlers
- Click en nodo → abrir PropertiesPanel con datos del nodo
- Click en tubería → abrir PropertiesPanel con datos de la tubería
- Hover → cambiar cursor a pointer
- Actualizar StatusBar con coordenadas del cursor

#### 3.4 Crear toolbar flotante
Archivo: `src/features/mapa/MapToolbar.tsx`
- Posición: top-4 left-1/2 -translate-x-1/2
- Botones: Select, Measure, Layers, Export
- Iconos Lucide: MousePointer2, Ruler, Layers, Download
- Fondo: backdrop-blur-md bg-bg-surface/85
- Funcionalidad:
  - Select: modo selección de elementos
  - Measure: medir distancias en el mapa
  - Layers: toggle de capas (nodos, tuberías, sectores)
  - Export: exportar vista como PNG

#### 3.5 Crear PropertiesPanel
Archivo: `src/features/mapa/PropertiesPanel.tsx`
- Sheet lateral derecho (shadcn/ui Sheet)
- backdrop-blur-md en el overlay
- Slide-in animation con Framer Motion
- Contenido según tipo de elemento:
  - **Nodo:** ID, tipo, elevación, demanda base, presión actual, cloro residual
  - **Tubería:** ID, diámetro, longitud, material, año instalación, roturas históricas
- Botones de acción:
  - Ver historial (abre modal con gráficos)
  - Crear escenario (navega a /escenarios con elemento preseleccionado)
  - Analizar impacto (navega a /watermain con elemento preseleccionado)

#### 3.6 Crear store de mapa
Archivo: `src/store/mapStore.ts`
- Estado: selectedElement (nodo o tubería), hoveredElement, activeLayers
- Acciones: selectElement, clearSelection, toggleLayer
- Persistencia en sessionStorage (para mantener selección al cambiar de página)

### Criterios de Aceptación
- [ ] Mapa carga sin errores en http://localhost:3000/mapa
- [ ] Capas MVT de Martin se renderizan (nodos como círculos, tuberías como líneas)
- [ ] Colores data-driven funcionan (nodos rojos <10 mca, verdes >20 mca)
- [ ] Click en nodo abre PropertiesPanel con datos correctos
- [ ] Toolbar flotante aparece sobre el mapa
- [ ] StatusBar actualiza coordenadas al mover el mouse
- [ ] FPS > 55 al hacer zoom/pan con 1000+ nodos visibles

---

## 🎯 FASE 4: Dashboard STUMPY (Anomalías) (3 horas)

### Objetivo
Implementar el dashboard de anomalías detectadas por STUMPY (Matrix Profiles) con tabla virtualizada y gráfico interactivo.

### Entregables
1. Dashboard STUMPY con tabla de anomalías (TanStack Table virtualizada)
2. Gráfico Matrix Profile con ECharts Canvas (50K+ puntos)
3. Click-to-focus: clic en anomalía → mapa vuela al nodo
4. Refresco automático cada 60 segundos

### Acciones Detalladas

#### 4.1 Crear hook useAnomalias
Archivo: `src/hooks/useAnomalias.ts`
- Consumir `GET /api/v1/alertas?tipo=stumpy_anomaly&atendida=false&municipio_id=N`
- Retornar array de anomalías con: id, nodo_id, tipo, severidad, descripcion, discord_score, creada_en
- refetchInterval: 60000 (refrescar cada minuto)
- Manejo de errores con toast

#### 4.2 Crear componente AnomalyTable
Archivo: `src/features/stumpy/AnomalyTable.tsx`
- TanStack Table con virtualización (@tanstack/react-virtual)
- Columnas: Tipo, Nodo, Score, Detectada, Acciones
- Badge de severidad (alta=rojo, media=ámbar, baja=gris)
- Click en fila → centrar mapa en el nodo (map.flyTo)
- Sorting por discord_score (descendente por defecto)
- Filtro por severidad

#### 4.3 Crear componente MatrixProfileChart
Archivo: `src/features/stumpy/MatrixProfileChart.tsx`
- ECharts Canvas (NO SVG)
- Serie de tiempo con 50K+ puntos (Matrix Profile de 24h)
- MarkLine en umbrales de anomalía (score 3 y 6)
- VisualMap con 3 rangos: normal (verde), warning (ámbar), alarm (rojo)
- Tooltip con timestamp y score
- Zoom/pan interactivo
- Click en punto → abrir PropertiesPanel del nodo

#### 4.4 Crear componente AnomalyDashboard
Archivo: `src/features/stumpy/AnomalyDashboard.tsx`
- Layout: 2 columnas (tabla izquierda, gráfico derecha)
- Header con contadores: Alta, Media, Baja
- FloatingPanel como contenedor
- Loading state con Skeleton
- Empty state cuando no hay anomalías

#### 4.5 Integrar con mapa
- Click en fila de tabla → `map.flyTo([lon, lat], 16)`
- Resaltar nodo en el mapa (cambiar color temporalmente)
- Abrir PropertiesPanel automáticamente

### Criterios de Aceptación
- [ ] Dashboard carga en http://localhost:3000/stumpy
- [ ] Tabla virtualiza 1000+ anomalías sin scroll nativo del browser
- [ ] ECharts renderiza 50K puntos con FPS > 55
- [ ] Click en anomalía centra el mapa en el nodo correspondiente
- [ ] Refresco automático cada 60 segundos funciona
- [ ] Badge de severidad muestra colores correctos

---

## 🎯 FASE 5: Predicción N-HiTS (2 horas)

### Objetivo
Implementar el panel de predicción de demanda con N-HiTS (histórico 7 días + predicción 24h + intervalo de confianza 95%).

### Entregables
1. Selector de nodo (dropdown con búsqueda)
2. Gráfico de predicción con ECharts Canvas
3. Métricas de calidad del modelo (MAE, RMSE, cobertura)
4. Refresco automático cada hora

### Acciones Detalladas

#### 5.1 Crear hook useForecast
Archivo: `src/hooks/useForecast.ts`
- Consumir `GET /api/v1/kpis/prediccion_demanda?nodo_id=X&horas=24`
- Retornar: historico (168h), prediccion (24h), modelo_version, mae_validacion
- refetchInterval: 3600000 (refrescar cada hora)

#### 5.2 Crear componente NodeSelector
Archivo: `src/features/nhits/NodeSelector.tsx`
- Dropdown con búsqueda (shadcn/ui Command)
- Mostrar ID del nodo + tipo
- Al seleccionar nodo → actualizar gráfico

#### 5.3 Crear componente ForecastChart
Archivo: `src/features/nhits/ForecastChart.tsx`
- ECharts Canvas
- 3 series:
  - Histórico (línea sólida azul, últimas 168h)
  - Predicción N-HiTS (línea punteada naranja, próximas 24h)
  - Intervalo de confianza 95% (área sombreada naranja transparente)
- Tooltip con timestamp, demanda real, demanda predicha
- Zoom/pan interactivo
- MarkLine en timestamp actual (separación histórico/predicción)

#### 5.4 Crear componente ForecastPanel
Archivo: `src/features/nhits/ForecastPanel.tsx`
- Header con NodeSelector
- ForecastChart ocupando la mayor parte del espacio
- 3 MetricTile en la parte inferior:
  - MAE (Mean Absolute Error)
  - RMSE (Root Mean Squared Error)
  - Cobertura del IC 95%
- Versión del modelo en el footer

### Criterios de Aceptación
- [ ] Panel carga en http://localhost:3000/nhits
- [ ] NodeSelector lista todos los nodos del municipio
- [ ] Gráfico muestra histórico + predicción + intervalo de confianza
- [ ] Métricas (MAE, RMSE, cobertura) se actualizan al cambiar de nodo
- [ ] Refresco automático cada hora funciona

---

## 🎯 FASE 6: Generador de Escenarios What-If (4 horas)

### Objetivo
Implementar el generador de escenarios hipotéticos con formulario interactivo, simulación asíncrona vía Celery, y vista comparativa.

### Entregables
1. Formulario para crear escenarios (8 tipos de modificaciones)
2. Integración con Celery (HTTP 202 + polling adaptativo)
3. Toasts de progreso (encolado → simulando → completado)
4. Vista comparativa (base vs escenario) con gráfico de barras
5. Capa delta en mapa con semáforo de 5 colores

### Acciones Detalladas

#### 6.1 Crear hook useSimulacion
Archivo: `src/hooks/useSimulacion.ts`
- `crearEscenario(payload)` → POST `/api/v1/escenarios` → retorna escenario con estado 'borrador'
- `simularEscenario(id)` → POST `/api/v1/escenarios/{id}/simular` → retorna task_id
- `getEstadoEscenario(id)` → GET `/api/v1/escenarios/{id}` con polling adaptativo (2s mientras simula)
- `getComparacion(id)` → GET `/api/v1/escenarios/{id}/comparacion`

#### 6.2 Crear componente ModificationForm
Archivo: `src/features/escenarios/ModificationForm.tsx`
- Select para tipo de modificación (8 tipos):
  - VALVE_STATUS, PIPE_STATUS, PUMP_STATUS (toggle open/closed)
  - PIPE_DIAMETER (slider 50-400mm)
  - NODE_DEMAND (input numérico L/s)
  - TANK_LEVEL (slider 0-5m)
  - PIPE_ADD (formulario con nodo_inicio, nodo_fin, diametro, longitud)
  - PUMP_SPEED (slider 0-1)
- Input para elemento_id (con autocompletado desde mapa)
- Botón "Añadir modificación" (agrega a lista)
- Lista de modificaciones añadidas (con botón eliminar)

#### 6.3 Crear componente ScenarioBuilder
Archivo: `src/features/escenarios/ScenarioBuilder.tsx`
- Input para nombre del escenario
- ModificationForm
- Botón "Crear escenario" → POST `/api/v1/escenarios`
- Botón "Simular" → POST `/api/v1/escenarios/{id}/simular`
- ProgressIndicator con estados:
  - Borrador (gris)
  - Simulando (ámbar, spinner)
  - Completado (verde, checkmark)
  - Error (rojo, X)
- Toasts en cada transición de estado

#### 6.4 Crear componente ComparisonView
Archivo: `src/features/escenarios/ComparisonView.tsx`
- Gráfico de barras ECharts Canvas con 4 categorías:
  - Nodos que mejoran (verde)
  - Nodos neutrales (gris)
  - Nodos que empeoran leve (ámbar)
  - Nodos que empeoran crítico (rojo)
- 4 MetricTile con contadores exactos
- Botón "Ver en mapa" → navegar a /mapa con capa delta activada

#### 6.5 Crear capa delta en mapa
Archivo: `src/features/escenarios/DeltaLayer.tsx`
- Capa adicional en MapLibre con resultados del escenario
- Color por `presion_delta_mca`:
  - > +5 mca: verde oscuro (#00C853)
  - +1 a +5 mca: verde claro (#A5D6A7)
  - -1 a +1 mca: gris (#9E9E9E)
  - -1 a -5 mca: naranja (#FF6D00)
  - < -5 mca: rojo (#D50000)
- Toggle para mostrar/ocultar capa delta

### Criterios de Aceptación
- [ ] Formulario permite crear escenarios con 8 tipos de modificaciones
- [ ] POST `/api/v1/escenarios` retorna 201 con ID
- [ ] POST `/api/v1/escenarios/{id}/simular` retorna 202 + task_id
- [ ] Polling detecta estado 'completado' en < 30 segundos
- [ ] Toasts aparecen en cada transición de estado
- [ ] Gráfico comparativo muestra 4 categorías correctas
- [ ] Capa delta se renderiza en el mapa con semáforo de 5 colores

---

## 🎯 FASE 7: Watermain Shutdown (Análisis de Cierres) (4 horas)

### Objetivo
Integrar análisis de impacto de cierres de válvulas/tuberías usando lógica de Watermain Shutdown + epanet-js WASM para preview local.

### Entregables
1. Selector de tubería para analizar
2. Identificación de válvulas de aislamiento
3. Cálculo de clientes afectados (nodos aguas abajo)
4. Simulación de impacto con epanet-js WASM (preview local)
5. Visualización de resultados en mapa

### Acciones Detalladas

#### 7.1 Extraer lógica de Watermain Shutdown
- Clonar https://github.com/modelcreate/watermain-shutdown
- Extraer funciones clave:
  - `findIsolationValves(pipeId, network)` → identifica válvulas para aislar la tubería
  - `findAffectedCustomers(valves, network)` → nodos sin servicio aguas abajo
  - `simulateShutdown(valves, network)` → simula impacto en presiones
- Adaptar a TypeScript y integrar en `src/lib/watermain/`

#### 7.2 Crear hook useShutdownAnalysis
Archivo: `src/hooks/useShutdownAnalysis.ts`
- `analyzeShutdown(pipeId)` → ejecuta análisis completo
- Retornar: isolationValves, affectedNodes, pressureDeltas
- Usar epanet-js WASM para simulación local (preview instantáneo)

#### 7.3 Crear componente ShutdownSelector
Archivo: `src/features/watermain/ShutdownSelector.tsx`
- Dropdown con búsqueda de tuberías
- Al seleccionar tubería → ejecutar análisis automáticamente
- Mostrar resumen: X válvulas a cerrar, Y nodos afectados

#### 7.4 Crear componente ShutdownResults
Archivo: `src/features/watermain/ShutdownResults.tsx`
- Lista de válvulas de aislamiento (con checkbox para confirmar)
- Lista de nodos afectados (con presión antes/después)
- Mapa con:
  - Tubería seleccionada (resaltada en rojo)
  - Válvulas a cerrar (iconos de válvula cerrada)
  - Nodos afectados (círculos rojos)
  - Nodos con presión crítica después del cierre (círculos rojos pulsantes)

#### 7.5 Crear componente ShutdownPanel
Archivo: `src/features/watermain/ShutdownPanel.tsx`
- ShutdownSelector en la parte superior
- ShutdownResults en el medio
- Botón "Simular impacto completo" → usa backend WNTR para simulación más precisa
- Botón "Generar orden de trabajo" → exporta PDF con plan de cierre

### Criterios de Aceptación
- [ ] Selector lista todas las tuberías del municipio
- [ ] Análisis identifica válvulas de aislamiento correctamente
- [ ] Cálculo de nodos afectados es preciso
- [ ] epanet-js WASM simula impacto en < 2 segundos
- [ ] Mapa muestra tubería, válvulas y nodos afectados
- [ ] Botón "Simular impacto completo" ejecuta simulación en backend

---

## 🎯 FASE 8: Tele-Control Virtual (3 horas)

### Objetivo
Implementar panel de tele-control virtual para operar válvulas y bombas en el MODELO (no en campo), con simulación previa obligatoria.

### Entregables
1. Lista de válvulas y bombas con estado actual
2. Toggle switch para cambiar estado virtual
3. Simulación previa obligatoria (backend)
4. Confirmación antes de aplicar cambio
5. Rollback automático si impacto es crítico

### Acciones Detalladas

#### 8.1 Crear hook useTelecontrol
Archivo: `src/hooks/useTelecontrol.ts`
- `getDispositivos(municipioId)` → lista válvulas y bombas
- `operarValvula(valvulaId, estado)` → POST `/api/v1/escenarios` con modificación VALVE_STATUS
- `simularImpacto(escenarioId)` → POST `/api/v1/escenarios/{id}/simular`
- `aplicarCambio(escenarioId)` → confirma el cambio en el modelo base

#### 8.2 Crear componente DeviceList
Archivo: `src/features/telecontrol/DeviceList.tsx`
- Tabla con columnas: ID, Tipo, Estado Actual, Presión, Acciones
- Badge de estado (abierta=verde, cerrada=rojo)
- Filtro por tipo (válvulas, bombas)
- Búsqueda por ID

#### 8.3 Crear componente ValveControl
Archivo: `src/features/telecontrol/ValveControl.tsx`
- Toggle switch con indicador LED
- Al cambiar estado → ejecutar simulación previa automáticamente
- Mostrar resultados de simulación:
  - Nodos afectados
  - Delta de presión máximo
  - Riesgo (bajo/medio/alto)
- Botón "Confirmar cambio" (solo si riesgo es bajo/medio)
- Botón "Cancelar" (rollback)

#### 8.4 Crear componente ControlPanel
Archivo: `src/features/telecontrol/ControlPanel.tsx`
- DeviceList en la parte superior
- ValveControl en la parte inferior (aparece al seleccionar dispositivo)
- Historial de cambios aplicados (últimos 10)
- Botón "Revertir último cambio"

### Criterios de Aceptación
- [ ] DeviceList muestra todas las válvulas y bombas
- [ ] Toggle switch ejecuta simulación previa automáticamente
- [ ] Resultados de simulación muestran nodos afectados y delta de presión
- [ ] Botón "Confirmar cambio" solo está habilitado si riesgo es bajo/medio
- [ ] Cambio se aplica al modelo base después de confirmación
- [ ] Historial muestra últimos 10 cambios

---

## 🎯 FASE 9: Balance Hídrico y Calidad del Agua (3 horas)

### Objetivo
Implementar dashboards de balance hídrico (IANC por sector) y calidad del agua (cloro residual + edad).

### Entregables
1. Dashboard de balance hídrico con IANC por sector
2. Dashboard de calidad del agua con cloro residual y edad
3. Mapa con sectores coloreados por IANC
4. Alertas regulatorias (IANC > 30%, cloro < 0.2 mg/L)

### Acciones Detalladas

#### 9.1 Crear hook useBalanceHidrico
Archivo: `src/hooks/useBalanceHidrico.ts`
- Consumir `GET /api/v1/balance/ianc?municipio_id=N`
- Retornar array de sectores con: id, nombre, caudal_entrada, caudal_facturado, caudal_perdido, ianc_pct
- refetchInterval: 1800000 (refrescar cada 30 minutos)

#### 9.2 Crear hook useCalidadAgua
Archivo: `src/hooks/useCalidadAgua.ts`
- Consumir `GET /api/v1/calidad/cloro?municipio_id=N`
- Retornar array de nodos con: nodo_id, cloro_residual, edad_agua_horas, cumple_norma
- refetchInterval: 14400000 (refrescar cada 4 horas)

#### 9.3 Crear componente BalanceDashboard
Archivo: `src/features/balance/BalanceDashboard.tsx`
- Tabla de sectores con columnas: Nombre, Caudal Entrada, Caudal Facturado, Pérdidas, IANC
- Badge de IANC (verde <30%, rojo >30%)
- Gráfico de barras ECharts Canvas con IANC por sector
- Mapa con sectores coloreados por IANC (capa de polígonos)

#### 9.4 Crear componente CalidadDashboard
Archivo: `src/features/calidad/CalidadDashboard.tsx`
- Tabla de nodos con columnas: Nodo, Cloro Residual, Edad Agua, Cumple Norma
- Badge de cumplimiento (verde=sí, rojo=no)
- Gráfico de dispersión ECharts Canvas (cloro vs edad)
- Mapa con nodos coloreados por cloro residual

### Criterios de Aceptación
- [ ] BalanceDashboard carga en http://localhost:3000/balance
- [ ] Tabla muestra IANC por sector con badge de cumplimiento
- [ ] Gráfico de barras renderiza correctamente
- [ ] CalidadDashboard carga en http://localhost:3000/calidad
- [ ] Tabla muestra cloro residual y edad del agua
- [ ] Gráfico de dispersión renderiza correctamente
- [ ] Mapa muestra sectores/nodos coloreados según métricas

---

## 🎯 FASE 10: Reportes Regulatorios SSPD (2 horas)

### Objetivo
Implementar interfaz para generar y descargar reportes regulatorios en PDF.

### Entregables
1. Selector de tipo de reporte (semanal, mensual, trimestral, anual)
2. Selector de período (rango de fechas)
3. Botón de generar reporte
4. Lista de reportes generados con botón de descarga
5. Preview del reporte (iframe con PDF)

### Acciones Detalladas

#### 10.1 Crear hook useReportes
Archivo: `src/hooks/useReportes.ts`
- `getReportes(municipioId)` → GET `/api/v1/reportes?municipio_id=N`
- `generarReporte(payload)` → POST `/api/v1/reportes/generar`
- `descargarReporte(id)` → GET `/api/v1/reportes/descargar/{id}` (retorna blob)

#### 10.2 Crear componente ReporteGenerator
Archivo: `src/features/reportes/ReporteGenerator.tsx`
- Select para tipo de reporte (semanal, mensual, trimestral, anual)
- DateRangePicker para período
- Botón "Generar reporte" → POST `/api/v1/reportes/generar`
- ProgressIndicator mientras se genera
- Toast de éxito con link de descarga

#### 10.3 Crear componente ReporteList
Archivo: `src/features/reportes/ReporteList.tsx`
- Tabla con columnas: Tipo, Período, Generado, Acciones
- Botón "Descargar PDF" en cada fila
- Botón "Ver preview" → abre modal con iframe del PDF

### Criterios de Aceptación
- [ ] ReporteGenerator permite seleccionar tipo y período
- [ ] POST `/api/v1/reportes/generar` crea reporte correctamente
- [ ] ReporteList muestra todos los reportes generados
- [ ] Botón "Descargar PDF" descarga el archivo correctamente
- [ ] Preview del PDF funciona en modal

---

## 🎯 FASE 11: Testing y Optimización (3 horas)

### Objetivo
Implementar tests E2E, optimizar bundle size, y crear documentación.

### Entregables
1. Tests E2E con Playwright (5 flujos críticos)
2. Optimización de bundle size (< 500KB gzip)
3. Documentación de usuario (BLUE360_USO.md)
4. README.md del proyecto

### Acciones Detalladas

#### 11.1 Instalar Playwright
- Ejecutar `npm install -D @playwright/test`
- Ejecutar `npx playwright install`

#### 11.2 Crear tests E2E
Archivo: `e2e/blue360.spec.ts`
- Flujo 1: Carga del mapa y cockpit
  - Navegar a http://localhost:3000/mapa
  - Verificar que el mapa carga
  - Verificar que el sidebar está visible
  - Verificar que el StatusBar muestra coordenadas
- Flujo 2: Navegación por STUMPY
  - Navegar a http://localhost:3000/stumpy
  - Verificar que la tabla de anomalías carga
  - Click en una anomalía
  - Verificar que el mapa centra en el nodo
- Flujo 3: Crear escenario what-if
  - Navegar a http://localhost:3000/escenarios
  - Seleccionar tipo de modificación
  - Crear escenario
  - Simular escenario
  - Verificar que el estado cambia a 'completado'
- Flujo 4: Análisis de cierre
  - Navegar a http://localhost:3000/watermain
  - Seleccionar tubería
  - Verificar que se identifican válvulas de aislamiento
  - Verificar que se calculan nodos afectados
- Flujo 5: Tele-control virtual
  - Navegar a http://localhost:3000/telecontrol
  - Seleccionar válvula
  - Cambiar estado
  - Verificar que se ejecuta simulación previa
  - Confirmar cambio

#### 11.3 Optimizar bundle size
- Ejecutar `npm run build` y analizar output
- Implementar lazy loading para features pesadas:
  - ECharts Canvas (solo cargar cuando se necesita)
  - epanet-js WASM (solo cargar en /watermain y /telecontrol)
- Verificar que bundle total < 500KB gzip

#### 11.4 Crear documentación
Archivo: `docs/BLUE360_USO.md`
- Introducción a Blue360 Platform
- Guía de instalación (desarrollo y producción)
- Guía de usuario por módulo:
  - Mapa hidráulico
  - Dashboard STUMPY
  - Predicción N-HiTS
  - Escenarios what-if
  - Watermain Shutdown
  - Tele-control virtual
  - Balance hídrico
  - Calidad del agua
  - Reportes SSPD
- FAQ y troubleshooting

Archivo: `README.md`
- Descripción del proyecto
- Stack tecnológico
- Requisitos (Node.js 20+, Docker)
- Instalación (npm install, npm run dev)
- Variables de entorno
- Scripts disponibles (dev, build, test, lint)
- Estructura de carpetas
- Contributing
- Licencia

### Criterios de Aceptación
- [ ] 5 tests E2E pasan en CI
- [ ] Bundle size total < 500KB gzip
- [ ] Documentación BLUE360_USO.md completa
- [ ] README.md completo
- [ ] Lighthouse Performance > 80

---

## 📊 Resumen de Entregables por Fase

| Fase | Duración | Entregables Clave |
|------|----------|-------------------|
| 1. Setup | 2h | Proyecto NextJS, dependencias, Tailwind, Axios |
| 2. Shell SCADA | 4h | Componentes base, Shell, Sidebar, StatusBar |
| 3. Mapa | 3h | MapLibre, capas MVT, PropertiesPanel |
| 4. STUMPY | 3h | Dashboard anomalías, Matrix Profile chart |
| 5. N-HiTS | 2h | Predicción demanda, ForecastChart |
| 6. Escenarios | 4h | Generador what-if, simulación, comparación |
| 7. Watermain | 4h | Análisis cierres, epanet-js WASM |
| 8. Tele-control | 3h | Control virtual, simulación previa |
| 9. Balance/Calidad | 3h | IANC, cloro residual, edad agua |
| 10. Reportes | 2h | Generador PDF, descargas |
| 11. Testing | 3h | Tests E2E, optimización, documentación |
| **TOTAL** | **33h** | **Plataforma completa** |

---

## 🚀 Comando de Inicio

Para iniciar la construcción de Blue360 Platform, usa este comando:

```
@blue360-architect

Ejecuta la FASE 1 del workflow blue360platform-build.md.

CONTEXTO:
- Proyecto: Blue360 Platform (gemelo digital hidráulico)
- Ubicación: frontend/blue360platform/
- Basado en: epanet-js/Placemark (diseño pixel-perfect)
- Backend: BlueMetrics existente (puerto 8000)
- Alcance: Gemelo digital puro (sin telemetría IoT)

REGLAS:
- NO tocar frontend/bluemetrics-web/ ni pwa-cuadrillas/
- NO modificar el backend (src/)
- Usar MapLibre GL (NO Mapbox)
- Usar ECharts Canvas (NO SVG)
- Usar Zustand (NO Redux)
- Mantener diseño pixel-perfect de epanet-js/Placemark

ORDEN DE EJECUCIÓN:
1. Inicializar proyecto NextJS
2. Instalar dependencias
3. Configurar Tailwind CSS v4 con paleta epanet-js
4. Configurar variables de entorno
5. Crear cliente Axios
6. Crear utilidad cn()
7. Crear estructura de carpetas

CRITERIOS DE ACEPTACIÓN:
- npm run build sin errores
- npm run dev inicia sin errores
- Tailwind reconoce paleta de colores custom
- Cliente Axios conecta al backend

Empieza ahora.
```

Después de completar cada fase, ejecuta:

```
@blue360-architect

Continúa con la FASE [N] del workflow blue360platform-build.md.
```

---

## ✅ Checklist Final de Verificación

Al completar todas las fases, verificar:

### Funcionalidad
- [ ] Mapa carga con capas MVT de Martin
- [ ] Dashboard STUMPY muestra anomalías
- [ ] Predicción N-HiTS funciona
- [ ] Generador de escenarios crea y simula escenarios
- [ ] Watermain Shutdown analiza cierres
- [ ] Tele-control virtual opera válvulas
- [ ] Balance hídrico muestra IANC por sector
- [ ] Calidad del agua muestra cloro residual
- [ ] Reportes SSPD se generan y descargan

### Diseño
- [ ] Layout mapa-first (mapa 100% del viewport)
- [ ] Paneles flotantes con backdrop-blur-md
- [ ] Sidebar compacto (48px) con hover expand
- [ ] StatusBar inferior con información contextual
- [ ] Paleta oscura sofisticada (azul-negro profundo)
- [ ] Tipografía Inter con tabular-nums

### Rendimiento
- [ ] Bundle size < 500KB gzip
- [ ] FPS > 55 en mapa con 1000+ nodos
- [ ] ECharts Canvas renderiza 50K puntos sin lag
- [ ] Lighthouse Performance > 80

### Testing
- [ ] 5 tests E2E pasan
- [ ] 0 errores TypeScript
- [ ] 0 warnings de lint

### Documentación
- [ ] README.md completo
- [ ] BLUE360_USO.md completo
- [ ] Comentarios en español en todo el código
