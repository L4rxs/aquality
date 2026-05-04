# Rule: BlueMetrics Core Architecture & Phase 3 Constraints

Context Activation
Mode: Always On
Scope: Entire Workspace (gemelo-hidraulico/)

---

## 🎯 ESTADO ACTUAL DEL PROYECTO (FASE 2 COMPLETADA - ENERO 2025)

### Infraestructura Funcional:
✅ Docker Compose con 4 servicios: postgres (PostGIS), redis, app (FastAPI), celery_worker
✅ Base de datos PostgreSQL con PostGIS activo (**23 tablas**)
✅ Modelo EPANET importado: Cereté (17 nodos, 25 tuberías, 2 bombas)
✅ **JWT Authentication funcionando** (login, token, perfil, cambio password)
✅ **RBAC implementado** (4 roles: admin, gerencia, ingeniero, cuadrilla)
✅ **Rutas GeoJSON activas** (/red/nodos → FeatureCollection, /red/tuberías → LineString)
✅ **Sistema Alertas CRUD** (protección JWT en escrituras, audit trail creado_por)
✅ Celery worker procesando tareas asíncronas (~1.3s por simulación)
✅ API FastAPI respondiendo (<200ms) con **15+ endpoints** (9 base + 6 nuevos Fase2)

### Directorio de Código:
```
gemelo-hidraulico/
├── src/api/app/ ← ⭐ TODO EL CÓDIGO FUENTE VIVE AQUÍ
│   ├── main.py ← Entry point FastAPI (15+ endpoints actuales)
│   ├── core/
│   │   ├── database.py ← SQLAlchemy 2.x síncrono + SessionLocal ✅
│   │   ├── security.py ← JWT/bcrypt/RBAC/require_role ✅ (Fase 2B)
│   │   └── config.py ← Configuración centralizada
│   ├── routers/
│   │   ├── simulation.py ← Endpoints simulación EPANET ✅
│   │   ├── red.py ← GeoJSON nodos/tuberías/estadísticas ✅ (Fase 2A)
│   │   ├── alertas.py ← CRUD alertas (GET/PATCH/POST) ✅ (Fase 2A)
│   │   ├── auth.py ← Login/perfil/cambio password ✅ (Fase 2C)
│   │   └── [calibration.py] ← ❌ POR CREAR (Fase 3A - Upload CSV + Historial)
│   ├── tasks/
│   │   ├── simulation_tasks.py ← Tarea Celery WNTR ✅
│   │   ├── [calibration.py] ← ❌ POR CREAR (Fase 3B - Pipeline 5 etapas)
│   │   └── [maintenance.py] ← Opcional (limpieza histórica)
│   └── models/
│       └── (No usamos ORM models, SessionLocal directo en routers/tasks)
├── docker-compose.yml ← Orquestación 4 servicios
├── epanet/modelos/cerete/ 
│   ├── red_activa.inp ← Modelo base (se modificará con backup previo)
│   └── backups/        ← Directorio para backups .inp (crear si no existe)
├── sql/
│   └── schema.sql      ← 23 tablas actuales (faltan +5 para Fase 3)
├── .env                ← Variables de entorno (DATABASE_URL, SECRET_KEY, etc.)
└── tests/              ← Directorio de tests (crear si no existe)
```

### Stack Tecnológico Confirmado:
- **Python:** 3.11+ (en contenedor Docker)
- **FastAPI:** 0.104.1+ Uvicorn
- **SQLAlchemy:** 2.0.x (MODO SÍNCRONO OBLIGATORIO - Core, no ORM)
- **PostgreSQL:** 15 + PostGIS 3.3
- **WNTR:** 1.2.0 (EPANET Python wrapper) - **NO thread-safe**
- **Celery:** 5.3.4 + Redis 7
- **PSQL Driver:** psycopg2-binary 2.9.9 (NUNCA asyncpg)
- **Pandas:** 2.x (para CSV processing en calibración)
- **python-jose:** 3.3.0 (JWT tokens)
- **passlib:** 1.7.4 (bcrypt hashing)

---

## 📊 TABLAS POSTGRESQL EXISTENTES (Confirmado Post-Fase 2)

Ejecutar para verificar:
```bash
docker exec bm-postgres psql -U bmuser -d bluemetrics -c "\dt"
```

**Tablas Core (12):**
| Tabla | Filas | Estado | Uso |
|-------|------|--------|-----|
| municipios | 4 | ✅ Activo | Cerete, Ciénaga de Oro, Sahagún, San Carlos |
| roles | 4 | ✅ Semilla | admin, gerencia, ingeniero, cuadrilla |
| usuarios | 1 | ✅ Seed | Usuario admin (ID=1) |
| nodos | 17 | ✅ Activo | Cerete (con geometría PostGIS) |
| tuberías | 25 | ✅ Activas | Cerete (con atributos hidráulicos) |
| resultados_simulacion | 4500+ | ✅ Histórico | 10+ simulaciones ejecutadas |
| alertas | N+1 | ✅ Con datos | Sistema operativo |
| patrones_demanda | N | ✅ Existe | Patrones consumo horario |
| ordenes | 0 | ✅ Vacía | Para PWA cuadrillas (futuro) |
| cuadrillas | 0 | ✅ Vacía | Equipos campo (futuro) |
| sectores_hidraulicos | 0 | ✅ Vacía | Para balance hídrico (futuro) |

**Tablas a Crear en Fase 3 (5 nuevas):**
| Tabla | Propósito | Cuándo |
|-------|-----------|--------|
| `datos_facturacion` | CSV ingestado (conexion_id, consumo_m3, coords) | Inicio Fase 3A |
| `calibraciones` | Header pipeline (MAE, estado, backup_path) | Inicio Fase 3B |
| `nodos_ajustados` | Detalle cambios demanda (antes/despues/factor) | Inicio Fase 3B |
| `escenarios` | Definición hipótesis what-if | Fase 4 (posterior) |
| `modifications_escenario` | 8 tipos de cambios válidos | Fase 4 (posterior) |

---

## 🎯 OBJETIVO DE FASE 3 (PRÓXIMO INMEDIATO)

**Meta:** Pipeline de Calibración Automática en **1 semana**.

**Qué resuelve:**
- El modelo EPANET actualmente simula demandas **ficticias** (patrones genéricos).
- Sin calibración, presiones simuladas **no confiables** para decisiones operativas.
- Este módulo conecta **datos reales de facturación** (CSV operador) con el modelo hidráulico.

**Entregables Fase 3:**
1. **Router** `calibration.py` (3 endpoints):
   - `POST /calibracion/upload` → Recibir CSV, validar, disparar tarea Celery
   - `GET /calibracion/historial` → Listar calibraciones pasadas (paginado)
   - `GET /calibracion/{id}` → Detalle completo (top nodos cambiados, MAE)

2. **Tarea Celery** `calibration.py` (pipeline 5 etapas):
   - Etapa 1: **Ingesta** CSV → Validar columnas → Limpiar datos
   - Etapa 2: **Asignación Espacial** ST_DWithin(100m) → nodo_epanet_id
   - Etapa 3: **Agregación** SUM consumo m³ → Demanda objetivo L/s
   - Etapa 4: **Ajuste WNTR** Factor [0.3x - 3.0x] → Modificar .inp
   - Etapa 5: **Validación** MAE < 5mca → Guardar o Rechazar (rollback)

3. **SQL Schema** (3 tablas nuevas):
   - `datos_facturacion` (entrada pipeline)
   - `calibraciones` (resultado header)
   - `nodos_ajustados` (detalle auditoría)

4. **Infraestructura**:
   - Directorio `epanet/modelos/cerete/backups/` (para .inp backups)
   - Config `INP_BACKUP_DIR` en config.py / .env

**Criterio de Éxito Fase 3:**
- [ ] `POST /calibracion/upload` acepta CSV válido → retorna 201 + tarea iniciada
- [ ] Logs Celery muestran 5 etapas secuenciales sin error
- [ ] MAE calculado correctamente (o null si no hay histórico)
- [ ] Backup `.inp` generado automáticamente antes de modificación
- [ ] Registro insertado en tabla `calibraciones` (estado exitoso/pechoso)
- [ ] Zero regressions: Fase 1 y Fase 2 siguen intactas

---

## 🛡️ REGLAS TÉCNICAS INQUEBRANTABLES (Herencia Fase 1-2)

### 1. SQLAlchemy 2.x SÍNCRONO (CRÍTICO)

```python
# ✅ CORRECTO - Siempre usar este patrón:
from sqlalchemy import text
from app.core.database import SessionLocal

with SessionLocal() as db:
    result = db.execute(
        text("SELECT * FROM nodos WHERE id = :nid"),
        {"nid": nodo_id}  # ← Parámetros dict (kwarg=val)
    ).fetchone()

# ❌ PROHIBIDO - Nunca usar estos:
# db.query(Model).filter(...)           # API ORM antigua
# db.execute("SQL sin parámetros")     # SQL injection risk
# async with AsyncSession()            # Prohibido asyncpg
# db.execute("SQL", param)            # Falta kwarg=valor

Regla: `db.execute(text("SQL"), {"param": value})` - Siempre.
```

### 2. WNTR 1.x API ESPECÍFICA (CRÍTICO PARA SIMULACIONES)

```python
# ✅ Acceso correcto a demanda en WNTR 1.x:
nodo = wn.get_node("J-100")
demanda_base = nodo.demand_timeseries_list[0].base_value  # Público ✅

# ✅ Setter correcto (modificar demanda):
nodo.demand_timeseries_list[0].base_value = nueva_demanda_ls  # ✅

# ✅ Guardar modelo correctamente:
wn.write_inpfile("/ruta/salida.inp")  # Método de instancia wn ✅

# ✅ Coeficiente de decaimiento (calidad agua):
pipe = wn.get_link("P-050")
pipe.bulk_lcoeff = -0.5  # NO usar .bulk_coeff (fantasma) ✅

# ❌ ERRORES COMUNES (no hacer):
# nodo.base_demand                    # No existe en WNTR 1.x
# wntr.network.write_inpfile()         # Módulo incorrecto
# pipe.bulk_coeff                     # Crea atributo fantasma
# nodo.demand_timeseries_list[0]._base_value  # Privado, AttributeError
```

### 3. Concurrencia Celery (OBLIGATORIO)

```yaml
# docker-compose.yml:
celery-worker-sim:          # Worker de SIMULACIÓN (usa WNTR)
  command: >
    celery -A app.celery_app worker 
    --loglevel=info 
    --concurrency=1        # ← OBLIGATORIO: WNTR NO es thread-safe
    -Q simulacion          # Queue dedicada

celery-worker-general:      # Worker GENERAL (sin WNTR)
  command: >
    celery -A app.celery_app worker 
    --loglevel=info 
    --concurrency=4        # Safe para tareas sin WNTR
    -Q general             # Cola para calibración, alertas, reportes
```

**Razón:** WNTR modifica estado global del objeto Python. Race conditions garantizadas si concurrency > 1.

### 4. Estructura de Archivos (Obligatoria)

```
Todo el código Python debe estar en src/, nunca en scripts/ o raíz.
Routers FastAPI en src/api/app/routers/.
Tareas Celery en src/api/app/tasks/.
Configuración core en src/api/app/core/.
Conexión BD: src/api/app/core/database.py (SessionLocal factory).
```

### 5. Conexión a Base de Datos (DOS URLs)

En `.env` existen DOS URLs (ambas necesarias):

```bash
# Para contenedores Docker (comunicación interna entre servicios):
DATABASE_URL=postgresql://bmuser:pass@postgres:5432/bluemetrics

# Para scripts ejecutándose en el host (cron, imports manuales, CLI):
DATABASE_URL_HOST=postgresql://bmuser:pass@127.0.0.1:5432/bluemetrics
```

**Uso:**
- Código dentro de contenedores → `os.getenv("DATABASE_URL")`
- Scripts en host → `os.getenv("DATABASE_URL_HOST")`

---

## 🆕 REGLAS ESPECÍFICAS FASE 3 (CALIBRACIÓN AUTOMÁTICA)

### 6. Pandas CSV Processing (Nuevo - Crítico para Upload)

```python
# ✅ CORRECTO:
import pandas as pd
import io

content = await file.read()  # UploadFile FastAPI
df = pd.read_csv(io.BytesIO(content), encoding='utf-8')

# Validar columnas obligatorias
required = ['conexion_id', 'periodo_mes', 'periodo_ano', 'consumo_m3']
missing = [c for c in required if c not in df.columns]
if missing:
    raise HTTPException(400, f"Faltan columnas: {missing}")

# Limpiar datos (remover negativos/nulos)
df_clean = df.dropna(subset=['consumo_m3'])
df_clean = df_clean[df_clean['consumo_m3'] >= 0]

# ❌ PROHIBIDO:
# Asumir encoding latin-1 (siempre forzar UTF-8 con error handling)
# Saltar validación de columnas (aceptar cualquier CSV roto)
# Usar read_csv sin encoding explícito (depende de locale del OS)
```

### 7. PostGIS ST_DWithin (Nuevo - Asignación Espacial)

```python
# ✅ CORRECTO (asignar conexión a nodo más cercano dentro de 100m):
from sqlalchemy import text

query = text("""
    SELECT id, 
           ST_Distance(
               geometry, 
               ST_SetSRID(ST_MakePoint(:lon, :lat), 4326)::geography
           ) as distancia_metros
    FROM nodos
    WHERE municipio_id = :mun_id
      AND geometry IS NOT NULL
      AND ST_DWithin(
          geometry::geography, 
          ST_SetSRID(ST_MakePoint(:lon, :lat), 4326)::geography, 
          100  # Radio máximo 100 metros
      )
    ORDER BY distancia_metros
    LIMIT 1
""")

result = db.execute(query, {
    "lon": float(row['longitud']),
    "lat": float(row['latitud']),
    "mun_id": municipio_id
}).fetchone()

if result:
    nodo_id_asignado = result[0]  # Asignar este nodo a la conexión

# ❌ PROHIBIDO:
# Usar distancia euclidiana plana ST_Distance (sin ::geography cast)
# Radio > 200m (máximo permitido es 100m para conexiones domiciliarias)
# Asignar nodo sin verificar que existe en municipio_id correcto
# Olvidar índice espacial en columna geometry (queries lentos en redes grandes)
```

### 8. Factor Limitante WNTR (Nuevo - Estabilidad Hidráulica)

```python
# ✅ CORRECTO (evitar cambios brutales en demanda):
demanda_base_ls = float(nodo.demand_timeseries_list[0].base_value)
demanda_nueva_ls = calcular_desde_csv(...)  # L/s desde facturación

factor = demanda_nueva_ls / demanda_base_ls
factor_limitado = max(0.3, min(factor, 3.0))  # ← SIEMPRE LIMITAR

demanda_ajustada_ls = demanda_base_ls * factor_limitado
nodo.demand_timeseries_list[0].base_value = demanda_ajustada_ls

# Justificación técnica:
# - 0.3x mínimo: Evita dejar nodos sin demanda (muerto)
# - 3.0x máximo: Evita picos irreales que rompen tuberías viejas
# - Sin límite: Un error en CSV (coma por punto) podría multiplicar x10

# ❌ PROHIBIDO:
# Aplicar factor sin límite (puede causar inestabilidad hidráulica grave)
# Usar _base_value (atributo privado) en lugar de .base_value (público)
# Multiplicar directamente demanda_nueva sin convertir a factor primero
```

### 9. Backup Obligatorio Antes de Modificar .inp (Nuevo - Seguridad)

```python
import shutil
from datetime import datetime

# ✅ OBLIGATORIO (SIEMPRE antes de wn.write_inpfile):
ruta_inp = "/gemelo-hidraulico/epanet/modelos/cerete/red_activa.inp"
timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
backup_nombre = f"red_activa.inp.backup_{timestamp}"
backup_path = f"/gemelo-hidraulico/epanet/modelos/cerete/backups/{backup_nombre}"

# Asegurar directorio backups existe
os.makedirs(os.path.dirname(backup_path), exist_ok=True)

# 1. COPIAR ANTES DE MODIFICAR
shutil.copy2(ruta_inp, backup_path)  # ✅ Backup creado

# 2. LUEGO MODIFICAR
wn.write_inpfile(ruta_inp)  # ✅ Ahora sí es seguro sobrescribir

print(f"[BACKUP] Guardado en: {backup_path}")
print(f"[INFO] Modelo modificado: {ruta_inp}")

# En caso de error posterior (MAE > 5mca), restaurar:
# shutil.copy2(backup_path, ruta_inp)  # Rollback seguro

# ❌ PROHIBIDO (bajo cualquier circunstancia):
# Modificar .inp via wn.write_inpfile() SIN hacer backup previo
# Sobrescribir único archivo de modelo sin copia de seguridad
# Assumir que write_inpfile nunca falla (puede corromper archivo si crash)
```

### 10. MAE Validation Threshold (Nuevo - Criterio de Éxito)

```python
# ✅ CORRECTO (validar calidad del ajuste):
mae = sum(abs(presion_real - presion_sim)) / n_mediciones

if mae < 5.0:
    estado = "exitoso"
    print(f"[OK] MAE={mae:.2f}mca < 5mca. Calibración aceptada.")
else:
    estado = "pechoso"
    print(f"[RECHAZADO] MAE={mae:.2f}mca >= 5mca. Restaurando backup...")
    shutil.copy2(backup_path, ruta_inp)  # Rollback

# Umbral 5mca justificación:
# - Resolución SSPD 2155/2007: presión mínima 15-30 mca (buen servicio)
# - Error < 5mca es < 17% de error en peor caso (aceptable para ingeniería)
# - Permite detectar claramente calibraciones mal hechas (error > 10mca)

# ❌ PROHIBIDO:
# Aceptar calibración sin validar MAE (modelo puede ser PEOR que anterior)
# Usar umbral variable dependiendo de "sentimiento" del ingeniero
# Ignorar MAE si "el gráfica se ve bien" (subjetivo, no reproducible)
```

---

## 🚫 ANTI-PATTERNS (PROHIBICIONES ESTRICTAS)

❌ **NO** modificar `docker-compose.yml` sin entender impacto en los 4 servicios  
❌ **NO** cambiar `psycopg2-binary` por `asyncpg` bajo ninguna circunstancia  
❌ **NO** usar strings para estados WNTR, siempre usar enum `LinkStatus`:  
   ```python
   from wntr.network import LinkStatus
   wn.get_link("V-08").initial_status = LinkStatus.Closed  # ✅
   # wn.get_link("V-08").initial_status = "closed"  # ❌ String no funciona
   ```  
❌ **NO** instalar dependencias pesadas sin justificar en artifact (ej: tensorflow, torch)  
❌ **NO** hardcodear passwords o secrets en el código (siempre `.env`)  
❌ **NO** tocar `venv/` (entorno virtual local, no usado en Docker)  
❌ **NO** asumir que tablas existen sin verificar primero con `\dt` en psql  
❌ **NO** usar `async def` en endpoints o tareas (FastAPI sync mode)  
❌ **NO** mezclar Fases en un mismo workflow (cada fase tiene su orquestador propio)  

---

## 📈 MÉTRICAS DE REFERENCIA (Para validar progreso)

### Fase 2 Completada (Estado Actual):
- [x] 28/28 tests pasando (auth, red, alertas, swagger)
- [x] Zero regressions (simulación WNTR intacta post-seguridad)
- [x] JWT tokens expiran en 24h (configurable)
- [x] RBAC funciona (403 si rol no autorizado)
- [x] GeoJSON FeatureCollection con 17 nodos (EPSG:4326)
- [x] Alertas CRUD con audit trail (creado_por FK usuarios.id)

### Fase 3 Target (Próxima Semana):
- [ ] POST /calibracion/upload → 201 Created
- [ ] GET /calibracion/historial → Lista (inicialmente vacía)
- [ ] Celery task `run_calibration_pipeline` registrada en inspect
- [ ] Pipeline 5 etapas visible en logs (Ingesta→Spatial→Aggregate→Adjust→Validate)
- [ ] Backup .inp generado en `epanet/backups/`
- [ ] Tabla `calibraciones` con primer registro (estado=exitoso/pechoso)
- [ ] MAE calculado (float, no null) si hay histórico de presiones

---

## 🔗 DEPENDENCIAS ENTRE FASES

```
Fase 0 (Base Docker) 
  └─→ Fase 1 (API Básica + WNTR) 
       └─→ Fase 2 (Auth JWT + GeoJSON + Alertas) ✅ AQUÍ ESTAMOS
            ├─→ Fase 3 (Calibración Automática) ← PRÓXIMO
            │    └─→ Requiere: Fase 2 completa (auth para proteger upload)
            │    └─→ Requiere: Datos CSV (mock inicial, reales después)
            │
            ├─→ Fase 4 (Escenarios What-If)
            │    └─→ Requiere: Fase 3 (modelo calibrado como base)
            │
            ├─→ Fase 5 (App PWA Cuadrillas)
            │    └─→ Requiere: Fase 2 (alertas, órdenes ya existen)
            │
            └─→ Fase 6 (Producción: HTTPS, Backups, Monitoring)
                 └─→ Requiere: Todo lo anterior establecido
```

---

## 📝 ÚLTIMA ACTUALIZACIÓN

**Versión:** v3.0 (Enero 2025)  
**Autor:** BlueMetrics Engineering Team  
**Estado:** Listo para Fase 3 - Calibración Automática  
**Próximo comando:** `/start-fase3`  




