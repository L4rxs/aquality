# Contexto del Proyecto: BlueMetrics v10.3.0

## Estado Actual (Mayo 2026)

**Versión:** v10.3.0  
**Fase completada:** 10.3 (BI Self-Service con vistas materializadas en Grafana)  
**Próxima fase:** 10.4 (HMI SCADA con iTwinUI) ← **TU MISIÓN**

---

## 🏗️ Arquitectura Existente (NO MODIFICAR)

### Backend Stack
```
FastAPI 0.104.1 (puerto 8000)
├── 17 routers REST registrados en src/api/main.py
├── SQLAlchemy 2.x Core (síncrono, psycopg2)
├── Celery 5.3.4 con 2 workers:
│   ├── bm_celery_sim (concurrency=1, WNTR thread-safe)
│   └── bm_celery_general (concurrency=4, tareas generales)
├── Redis 7 Alpine (broker + cache)
└── PostgreSQL 15 + PostGIS 3.3 (puerto 5433 en Docker)
```

### Frontends Existentes (NO TOCAR)
```
frontend/
├── bluemetrics-web/          # Hub & Spoke gerencial (Fase 8.5)
│   ├── React 18 + Vite + TypeScript
│   ├── Tailwind v4 + Mapbox GL JS
│   ├── Zustand (uiStore.ts)
│   ├── TanStack Query (6 hooks custom)
│   └── Puerto: 8085 (Nginx)
│
└── pwa-cuadrillas/           # PWA offline-first (Fase 10.2)
    ├── React 18 + Service Workers
    ├── IndexedDB (idb library)
    ├── Cola de auditoría para sincronización
    └── Puerto: 8090 (Nginx)
```

### Servicios Docker (7 contenedores activos)
```yaml
bm_postgres:    # PostgreSQL 15 + PostGIS 3.3 (puerto 5433)
bm_redis:       # Redis 7 Alpine (puerto 6379)
bm_app:         # FastAPI Uvicorn (puerto 8000)
bm_celery_sim:  # Worker WNTR (concurrency=1)
bm_celery_general:  # Worker general (concurrency=4)
bm_celery_beat: # Scheduler (7 tareas programadas)
bm-grafana:     # Grafana 10.2 (puerto 3000)
```

---

## 🗄️ Esquema de Base de Datos (Tablas Clave)

### Tablas Geográficas (Martin MVT las sirve)
```sql
-- Tabla: nodos
CREATE TABLE nodos (
  id VARCHAR(50) PRIMARY KEY,
  municipio_id INTEGER REFERENCES municipios(id),
  tipo VARCHAR(20) CHECK (tipo IN ('junction','reservoir','tank')),
  elevacion NUMERIC(10,4),
  demanda_base NUMERIC(10,6),
  geom GEOMETRY(Point, 4326) NOT NULL,
  activo BOOLEAN DEFAULT TRUE
);
-- Índice: idx_nodos_geom GIST

-- Tabla: tuberias
CREATE TABLE tuberias (
  id VARCHAR(50) PRIMARY KEY,
  municipio_id INTEGER REFERENCES municipios(id),
  nodo_inicio VARCHAR(50) REFERENCES nodos(id),
  nodo_fin VARCHAR(50) REFERENCES nodos(id),
  longitud_m NUMERIC(10,2),
  diametro_mm NUMERIC(8,2),
  material VARCHAR(50),
  anio_instalacion INTEGER,
  roturas_historicas INTEGER DEFAULT 0,
  geom GEOMETRY(LineString, 4326)
);
-- Índice: idx_tuberias_geom GIST
```

### Martin MVT Configuration (Ya configurado en Fase 8)
```yaml
# Martin sirve tiles vectoriales en puerto 3000
# URL pattern: http://localhost:3000/{tabla}/{z}/{x}/{y}.pbf

# Capas disponibles:
- nodos (Point, campos: id, tipo, elevacion, demanda_base, municipio_id)
- tuberias (LineString, campos: id, diametro_mm, longitud_m, material, municipio_id)
```

---

## 🔌 Endpoints del Backend (Existentes vs Necesarios)

### ✅ Endpoints EXISTENTES (usar en Sprint 1-3)

#### Red Geográfica
```typescript
GET /api/v1/red/nodos?municipio_id=N
// Response: GeoJSON FeatureCollection
// Properties: {id, tipo, elevacion, demanda_base, municipio_id}

GET /api/v1/red/tuberias?municipio_id=N
// Response: GeoJSON FeatureCollection
// Properties: {id, diametro_mm, longitud_m, material, nodo_inicio, nodo_fin}
```

#### Telemetría y Fusión
```typescript
GET /api/v1/telemetria/fusion/{nodo_id}?municipio_id=N
// Response: Array de últimas 24 ventanas (5min)
// {
//   timestamp: string,
//   presion_medida: number | null,
//   presion_simulada: number,
//   desviacion_pct: number,
//   calidad_dato: 'valido' | 'fuera_rango' | 'sin_sensor'
// }
```

#### Alertas y Anomalías
```typescript
GET /api/v1/alertas?tipo=stumpy_anomaly&atendida=false&municipio_id=N
// Response: Array de alertas
// {
//   id: number,
//   nodo_id: string,
//   tipo: 'presion_baja' | 'rotura_probable' | 'demanda_anomala',
//   severidad: 'alta' | 'media' | 'baja',
//   descripcion: string,
//   discord_score: number,  // Score de STUMPY Matrix Profile
//   creada_en: string
// }
```

#### KPIs e IA (N-HiTS)
```typescript
GET /api/v1/kpis/prediccion_demanda?nodo_id=J-42&horas=24
// Response:
// {
//   nodo_id: string,
//   historico: [{timestamp, demanda_ls}],  // Últimas 168h (7 días)
//   prediccion: [{timestamp, demanda_pred_ls, lower_ic, upper_ic}],  // Próximas 24h
//   modelo_version: string,
//   mae_validacion: number
// }
```

#### Escenarios What-If
```typescript
POST /api/v1/escenarios
// Body: {
//   nombre: string,
//   municipio_id: number,
//   modificaciones: [{
//     tipo: 'VALVE_STATUS' | 'PIPE_DIAMETER' | 'PUMP_STATUS' | 'NODE_DEMAND' | 'TANK_LEVEL',
//     elemento_id: string,
//     parametros: object  // {nuevo_estado: 'open'|'closed'} o {diametro_mm: 200}
//   }]
// }
// Response: 201 Created {id, nombre, estado: 'borrador'}

POST /api/v1/escenarios/{id}/simular
// Response: 202 Accepted {task_id: string, status: 'queued'}

GET /api/v1/escenarios/{id}
// Response: {
//   id, nombre, estado: 'borrador'|'simulando'|'completado'|'error',
//   simulado_en: string | null,
//   notas_resultado: string | null,
//   modificaciones: [...],
//   resultados: [{nodo_id, hora_simulacion, presion_mca, presion_delta_mca}]
// }

GET /api/v1/escenarios/{id}/comparacion
// Response: {
//   nodos_mejoran: number,
//   nodos_neutrales: number,
//   nodos_empeoran_leve: number,
//   nodos_empeoran_critico: number,
//   presion_promedio_delta: number
// }
```

#### Calibración
```typescript
GET /api/v1/calibracion/historial?municipio_id=N
// Response: Array de calibraciones
// {
//   id, ejecutada_en, periodo_mes, periodo_anio,
//   nodos_ajustados: number,
//   mae_antes: number,
//   mae_despues: number,
//   estado: 'exitosa' | 'fallida' | 'revertida' | 'sospechosa'
// }
```

---

### ❌ Endpoints QUE FALTAN (necesarios para Sprint 4: Tele-control)

**⚠️ CRÍTICO: Estos endpoints NO existen aún. Debes generarlos en el backend ANTES del Sprint 4.**

```typescript
// NUEVO: Router src/api/routers/scada_control.py
POST /api/v1/scada/control/valvula/{valvula_id}
// Body: {estado: 'open' | 'closed', confirmar: boolean}
// Response: 202 Accepted {
//   comando_id: number,
//   escenario_temporal_id: number,
//   estado: 'pendiente_aprobacion',
//   simulacion_previa: {
//     nodos_afectados: number,
//     presion_delta_max: number,
//     riesgo_alto: boolean
//   }
// }

// NUEVO: WebSocket endpoint
WebSocket /api/v1/scada/ws/{municipio_id}
// Server envía cada 5 segundos:
// {
//   tipo: 'presiones',
//   timestamp: string,
//   payload: {
//     [nodo_id: string]: {
//       presion_actual: number,
//       demanda_actual: number,
//       cloro_residual: number | null
//     }
//   }
// }
//
// O tipo alerta:
// {
//   tipo: 'alerta',
//   payload: {
//     id: number,
//     nodo_id: string,
//     tipo: 'presion_critica' | 'cloro_bajo',
//     severidad: 'alta',
//     descripcion: string
//   }
// }
```

**Acción requerida:**
1. Crear `src/api/routers/scada_control.py` con endpoint POST
2. Crear tarea Celery `simular_antes_de_operar` en `src/api/tasks/scada_tasks.py`
3. Implementar WebSocket en `src/api/main.py` con Redis Pub/Sub
4. Añadir router a `app.include_router(scada_control.router, prefix="/scada", tags=["SCADA"])`

---

## 🌍 Variables de Entorno (Configuración Actual)

```bash
# .env (existente, NO modificar)
DATABASE_URL=postgresql://bmuser:***@postgres:5432/bluemetrics
DATABASE_URL_HOST=postgresql://bmuser:***@127.0.0.1:5433/bluemetrics
REDIS_URL=redis://redis:6379/0
SECRET_KEY=[hex-32-bytes]
JWT_ALGORITHM=HS256
JWT_EXPIRY_HOURS=24
MUNICIPIOS=cerete,cienaga_de_oro,sahagun,san_carlos
INP_DIR=/app/epanet/modelos
INP_BACKUP_DIR=/app/epanet/calibrados

# NUEVAS variables para HMI SCADA (añadir al .env)
VITE_API_URL=http://localhost:8000/api/v1
VITE_MARTIN_URL=http://localhost:3000
VITE_GRAFANA_URL=http://localhost:3000
VITE_SCADA_WS_URL=ws://localhost:8000/api/v1/scada/ws
```

---

## 📦 Estructura de Carpetas del Proyecto

```
gemelo-hidraulico/
├── src/                          # Backend FastAPI (NO TOCAR)
│   ├── api/
│   │   ├── routers/              # 17 routers existentes
│   │   ├── tasks/                # Tareas Celery
│   │   ├── core/                 # database.py, security.py
│   │   └── main.py               # App FastAPI
│   └── epanet/                   # Modelos .inp por municipio
│
├── frontend/
│   ├── bluemetrics-web/          # Hub & Spoke gerencial (Fase 8.5) ← NO TOCAR
│   ├── pwa-cuadrillas/           # PWA offline-first (Fase 10.2) ← NO TOCAR
│   └── bluemetrics-scada/        # 🆕 HMI SCADA (Fase 10.4) ← TU MISIÓN
│       ├── src/
│       ├── public/
│       ├── package.json
│       ├── vite.config.ts
│       ├── Dockerfile.scada
│       └── nginx.conf
│
├── sql/                          # Migraciones SQL (NO TOCAR)
├── tests/                        # Tests backend (NO TOCAR)
├── scripts/                      # Scripts de ops (NO TOCAR)
├── .github/workflows/
│   ├── ci.yml                    # CI existente (NO TOCAR)
│   ├── cd.yml                    # CD existente (NO TOCAR)
│   └── scada-ci.yml              # 🆕 CI independiente para SCADA
│
├── docker-compose.yml            # Desarrollo (NO TOCAR)
├── docker-compose.prod.yml       # Producción (añadir servicio scada)
└── .env                          # Variables de entorno (añadir VITE_*)
```

---

## 🎯 Criterios de Éxito para Fase 10.4

### Sprint 1 (Semanas 1-2)
- [ ] Shell SCADA fullscreen sin scroll
- [ ] Mapa MapLibre carga capas MVT de Martin (nodos + tuberías)
- [ ] Clic en nodo abre panel lateral con propiedades
- [ ] Bundle gzip < 300KB

### Sprint 2 (Semanas 3-4)
- [ ] Dashboard STUMPY con tabla de anomalías (TanStack Table)
- [ ] Gráfico Matrix Profile con ECharts Canvas (50K puntos, FPS > 55)
- [ ] Panel N-HiTS con histórico + predicción + IC 95%
- [ ] Click en anomalía centra mapa en el nodo

### Sprint 3 (Semanas 5-6)
- [ ] Formulario iTwinUI para crear escenarios
- [ ] Integración con Celery (HTTP 202 + polling)
- [ ] Toasts de progreso (encolado → simulando → completado)
- [ ] Vista comparativa (base vs escenario) con gráfico de barras

### Sprint 4 (Semanas 7-8) ⚠️ REQUIERE BACKEND NUEVO
- [ ] WebSocket conecta y recibe updates cada 5s
- [ ] Panel de control de válvulas con ToggleSwitch
- [ ] Simulación previa antes de ejecutar comando
- [ ] Comando queda en estado "pendiente_aprobacion"

### Sprint 5 (Semanas 9-10)
- [ ] 3 tests E2E con Playwright pasando
- [ ] Docker image < 80MB publicada en GHCR
- [ ] Lighthouse Performance > 80
- [ ] Documentación SCADA_USO.md entregada

---

## 🚨 Reglas de Oro (NO NEGOCIABLES)

1. **Multi-repo, NO monorepo**: `frontend/bluemetrics-scada/` es proyecto independiente
2. **NO modificar** `frontend/bluemetrics-web/` ni `pwa-cuadrillas/`
3. **NO modificar** `.github/workflows/ci.yml` ni `cd.yml` (crear `scada-ci.yml` nuevo)
4. **ECharts con Canvas**, NUNCA SVG (Recharts/Nivo prohibidos)
5. **Zustand**, NO Redux
6. **Axios con `withCredentials: true`** para cookies HttpOnly JWT
7. **Modo oscuro automático** (`ThemeProvider theme="os-match"`)
8. **Fullscreen sin scroll** (`overflow: hidden` en root)
9. **Confirmación antes de operar** válvulas/bombas (modal o `confirm()`)
10. **Bundle size límite**: < 500KB gzip al final del Sprint 5

---

## 📚 Recursos de Referencia

### Documentación iTwinUI
- Sitio oficial: https://itwin.github.io/iTwinUI/
- React components: `@itwin/itwinui-react`
- Icons: `@itwin/itwinui-icons-react`

### MapLibre GL JS
- Docs: https://maplibre.org/maplibre-gl-js/docs/
- MVT integration: `addSource({type: 'vector', tiles: [...]})`

### ECharts
- Docs: https://echarts.apache.org/en/option.html
- Canvas renderer: `import {CanvasRenderer} from 'echarts/renderers'`

### TanStack Table
- Docs: https://tanstack.com/table/latest
- Virtualización: `@tanstack/react-virtual`

---

## 🆘 Cuándo Preguntar al Humano

**Pregunta SI:**
- El backend no tiene un endpoint necesario (ej: WebSocket SCADA)
- Una decisión de diseño afecta a otros frontends
- El bundle size excede el límite por >20%
- Un test E2E falla intermitentemente

**NO preguntes SI:**
- Qué librería usar (ECharts Canvas, siempre)
- Si usar monorepo (NO, siempre multi-repo)
- Qué design system (iTwinUI, siempre)
- Cómo manejar estado (Zustand, siempre)

---

**Última actualización:** 2026-05-27  
**Versión del contexto:** 1.0  
**Mantenido por:** BlueMetrics Architecture Team
```

---

## ✅ Ahora SÍ: Setup Completo para tu IDE

Con estos **4 archivos** en `.agents/`, tu IDE (Google Antigravity) tendrá TODO el contexto necesario:

```
.agents/
├── personas/
│   └── scada-architect.md          # Identidad del agente IA
├── workflows/
│   └── fase-10.4-scada-hmi.md      # Plan de 5 sprints detallado
├── rules/
│   └── scada-rules.md              # 19 reglas arquitectónicas
└── context/
    └── project-overview.md         # 🆕 Contexto completo del proyecto
```

### Comando para Iniciar el Sprint 1

```
@scada-architect 

Ejecuta el Sprint 1 del workflow fase-10.4-scada-hmi.md.

Contexto: Revisa .agents/context/project-overview.md para entender el estado actual del proyecto (Fase 10.3 completada, backend con 17 routers, Martin MVT en puerto 3000).

Reglas: Sigue estrictamente las 19 reglas en .agents/rules/scada-rules.md.

Entregables del Sprint 1:
1. package.json con dependencias exactas del workflow
2. Estructura de carpetas src/ completa
3. Shell SCADA fullscreen (ThemeProvider + SCADAShell)
4. SideNavigation con 4 módulos
5. Cliente Axios con withCredentials: true
6. MapViewport con MapLibre GL + capas MVT de Martin (nodos + tuberías)
7. PropertiesPanel que consume GET /api/v1/red/nodos/{id}
8. globals.css con overflow: hidden

Empieza por generar package.json y la estructura de carpetas, luego el Shell, luego el mapa.
