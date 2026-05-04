# Ejecutar esto en tu terminal:
mkdir -p .agents/rules .agents/personas .agents/workflows

Rule: BlueMetrics Core Architecture & Phase 2 Constraints
Context Activation
Mode: Always On
Scope: Entire Workspace (gemelo-hidraulico/)

🎯 ESTADO ACTUAL DEL PROYECTO (FASE 1 COMPLETADA - ABRIL 2026)
Infraestructura Funcional:
✅ Docker Compose con 4 servicios: postgres (PostGIS), redis, app (FastAPI), celery_worker
✅ Base de datos PostgreSQL con PostGIS activo
✅ Modelo EPANET importado: Cereté (17 nodos, 25 tuberías, 2 bombas)
✅ 10+ simulaciones ejecutadas exitosamente (456 registros c/u)
✅ Celery worker procesando tareas asíncronas (~1.3s por simulación)
✅ API FastAPI respondiendo (<200ms) con 9 endpoints base
Directorio de Código:
gemelo-hidraulico/
├── src/api/app/ ← ⭐ TODO EL CÓDIGO FUENTE VIVE AQUÍ
│ ├── main.py ← Entry point FastAPI (9 endpoints actuales)
│ ├── core/
│ │ ├── database.py ← SQLAlchemy 2.x síncrono + SessionLocal
│ │ └── config.py ← Configuración centralizada
│ ├── routers/
│ │ └── simulation.py ← ✅ Endpoints de simulación (funcionando)
│ │ └── [red.py] ← ❌ POR CREAR (Fase 2)
│ │ └── [alertas.py] ← ❌ POR CREAR (Fase 2)
│ │ └── [auth.py] ← ❌ POR CREAR (Fase 2)
│ ├── tasks/
│ │ └── simulation_tasks.py ← ✅ Tarea Celery funcionando
│ └── models/
│ └── [user.py] ← ❌ POR CREAR (Fase 2)
├── docker-compose.yml ← Orquestación 4 servicios
├── epanet/modelos/cerete/ ← red_activa.inp (importado)
└── .env ← Variables de entorno


### Stack Tecnológico Confirmado:
- **Python:** 3.11 (en contenedor Docker)
- **FastAPI:** 0.104.1 + Uvicorn
- **SQLAlchemy:** 2.0.23 (MODO SÍNCRONO OBLIGATORIO)
- **PostgreSQL:** 15 + PostGIS 3.3
- **WNTR:** 1.2.0 (EPANET Python wrapper)
- **Celery:** 5.3.4 + Redis 7
- **PSQL Driver:** psycopg2-binary 2.9.9 (NUNCA asyncpg)

## 🛡️ REGLAS TÉCNICAS INQUEBRANTABLES

### 1. SQLAlchemy 2.x SÍNCRONO (CRÍTICO)
```python
# ✅ CORRECTO - Siempre usar este patrón:
from sqlalchemy import text
from app.core.database import SessionLocal

with SessionLocal() as db:
    result = db.execute(
        text("SELECT * FROM nodos WHERE id = :nid"),
        {"nid": nodo_id}
    ).fetchone()

# ❌ PROHIBIDO - Nunca usar estos:
# db.query(Model).filter(...)  # API ORM antigua
# db.execute("SQL sin parámetros")  # SQL injection risk
# async with AsyncSession()  # Prohibido asyncpg

Regla: db.execute(text("SQL"), {"param": value}) - Siempre.

2. WNTR 1.x API ESPECÍFICA (CRÍTICO PARA SIMULACIONES)
# ✅ Acceso correcto a demanda en WNTR 1.x:
nodo = wn.get_node("J-100")
demanda = nodo.demand_timeseries_list[0].base_value  # m³/s

# ✅ Guardar modelo correctamente:
wn.write_inpfile("/app/epanet/modelos/cerete/red_calibrada.inp")

# ✅ Coeficiente de decaimiento (calidad agua):
pipe = wn.get_link("P-050")
pipe.bulk_lcoeff = -0.5  # NO usar .bulk_coeff

# ❌ ERRORES COMUNES (no hacer):
# nodo.base_demand  # No existe en WNTR 1.x
# wntr.network.write_inpfile()  # Módulo incorrecto
# pipe.bulk_coeff  # Crea atributo fantasma
3. Concurrencia Celery (OBLIGATORIO)
Worker de simulación (simulacion queue): --concurrency=1
Razón: WNTR NO es thread-safe. Race conditions garantizadas si >1.
Worker general (general queue): --concurrency=4
Para tareas que no usan WNTR (alertas, reportes, etc.)
4. Estructura de Archivos
Todo el código Python debe estar en src/, nunca en scripts/ o raíz.
Routers FastAPI en src/api/app/routers/.
Tareas Celery en src/api/app/tasks/.
Modelos SQLAlchemy en src/api/app/models/.
Configuración core en src/api/app/core/.
5. Conexión a Base de Datos (DOS URLs)
En .env existen DOS URLs (ambas necesarias):
# Para contenedores Docker (comunicación interna):
DATABASE_URL=postgresql://bmuser:pass@postgres:5432/bluemetrics

# Para scripts ejecutándose en el host (cron, imports manuales):
DATABASE_URL_HOST=postgresql://bmuser:pass@127.0.0.1:5432/bluemetrics
Uso:

Código dentro de contenedores → os.getenv("DATABASE_URL")
Scripts en host → os.getenv("DATABASE_URL_HOST")
🚫 ANTI-PATTERNS (PROHIBICIONES ESTRICTAS)
❌ NO modificar docker-compose.yml sin entender impacto en los 4 servicios
❌ NO cambiar psycopg2-binary por asyncpg bajo ninguna circunstancia
❌ NO usar strings para estados WNTR, siempre usar enum LinkStatus:
from wntr.network import LinkStatus

# ✅ Correcto:
wn.get_link("V-08").initial_status = LinkStatus.Closed

# ❌ Incorrecto:
wn.get_link("V-08").initial_status = "closed"  # String no funciona
❌ NO instalar dependencias pesadas sin justificar en artifact (ej: tensorflow)
❌ NO hardcodear passwords o secrets en el código (siempre .env)
❌ NO tocar venv/ (entorno virtual local, no usado en Docker)
❌ NO asumir que tablas existen sin verificar primero con \dt en psql
📊 TABLAS POSTGRESQL EXISTENTES (Confirmado Fase 1)

Ejecutar para verificar:

docker exec bm-postgres psql -U bmuser -d bluemetrics -c "\dt"
Tablas esperadas:

municipios (4 filas: cerete, cienaga_de_oro, sahagun, san_carlos)
nodos (17 filas para Cereté)
tuberias (25 filas para Cereté)
resultados_simulacion (4500+ filas de 10 simulaciones)
alertas (tabla existe, puede estar vacía)

Tablas a crear en Fase 2:

roles (4 roles: admin, gerencia, ingeniero, cuadrilla)
usuarios (usuarios del sistema)
🎯 OBJETIVO DE FASE 2
Meta: Completar REST API + JWT Authentication en 2-3 horas.

Entregables:

Router red.py (endpoints CRUD para nodos/tuberías con GeoJSON)
Router alertas.py (gestión de alertas)
Módulo security.py (JWT creation/validation)
Router auth.py (login/logout/endpoints protegidos)
Modelo user.py (SQLAlchemy model para usuarios)
Seed script (crear usuario admin inicial)
Todos los endpoints nuevos documentados en Swagger (/docs)
Criterio de Éxito:

 GET /red/nodos retorna GeoJSON con 17 nodos
 POST /auth/login retorna JWT válido
 Endpoint protegido rechaza sin token (401)
 Endpoint protegido acepta con token válido (200)
 Zero regressions (simulación sigue funcionando igual)
Última actualización: Abril 2026 - Post Fase 1 completada