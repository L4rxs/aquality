\# Rule: BlueMetrics Fase 4 Constraints (Escenarios What-If)



\## Context Activation

\*\*Mode:\*\* Always On

\*\*Scope:\*\* Archivos de Fase 4 (`src/api/routers/scenarios.py`, `src/api/tasks/scenarios.py`, `tests/test\_escenarios.py`)



\---



\## 🆕 REGLAS ESPECÍFICAS FASE 4 (ESCENARIOS)



\### 1. LinkStatus Enum (OBLIGATORIO - WNTR)



```python

\# ✅ CORRECTO - Siempre usar enum:

from wntr.network import LinkStatus

link.initial\_status = LinkStatus.Closed

link.status = LinkStatus.Closed



\# ❌ PROHIBIDO - Strings no funcionan:

link.initial\_status = "Closed"  # No actualiza estado interno de WNTR

link.initial\_status = "closed"  # Tampoco funciona

```



\### 2. Archivos Temporales (OBLIGATORIO)



```python

\# ✅ CORRECTO - Nunca modificar .inp original:

import tempfile

import shutil



temp\_dir = tempfile.mkdtemp(prefix=f"escenario\_{id}\_")

temp\_inp = os.path.join(temp\_dir, "escenario.inp")

shutil.copy2(inp\_base\_path, temp\_inp)



\# ... aplicar modificaciones y simular ...



shutil.rmtree(temp\_dir, ignore\_errors=True)  # Limpiar SIEMPRE



\# ❌ PROHIBIDO:

wn.write\_inpfile("/app/epanet/modelos/cerete/red\_activa.inp")  # ¡Corrompe modelo base!

```



\### 3. Simulación Comparativa (OBLIGATORIO)



```python

\# ✅ CORRECTO - Siempre simular AMBOS modelos:

from wntr.network import WaterNetworkModel

from wntr.sim import EpanetSimulator



\# Modelo BASE (sin modificaciones)

wn\_base = WaterNetworkModel(ruta\_base\_original)

res\_base = EpanetSimulator(wn\_base).run\_sim()



\# Modelo MODIFICADO (con cambios)

wn\_mod = WaterNetworkModel(ruta\_temporal)

res\_mod = EpanetSimulator(wn\_mod).run\_sim()



\# Calcular delta

delta = res\_mod.node\['pressure'].iloc\[hora]\[nodo] - res\_base.node\['pressure'].iloc\[hora]\[nodo]



\# ❌ PROHIBIDO - Simular solo el modificado:

\# Sin base no se puede calcular delta

```



\### 4. Delta Presión y Alertas



```python

\# ✅ CORRECTO - Lógica de semáforo:

delta = presion\_modificada - presion\_base



alerta\_generada = delta <= -5  # Caída crítica > 5 mca



\# Guardar en BD:

INSERT INTO resultados\_escenario (..., presion\_delta\_mca, alerta\_generada)

VALUES (..., :delta, :alerta)



\# ❌ PROHIBIDO:

\# Usar umbral variable o "sentimiento"

\# No guardar delta (pierde capacidad de análisis)

```



\### 5. Queue de Simulación (OBLIGATORIO)



```python

\# ✅ CORRECTO - Task va a queue "simulacion" (concurrency=1):

@shared\_task(name="app.tasks.scenarios.run\_scenario\_simulation", queue="simulacion")

def run\_scenario\_simulation(...):

&#x20;   ...



\# ❌ PROHIBIDO - No usar queue "general":

\# WNTR NO es thread-safe, puede causar race conditions

```



\### 6. JSONB para Parámetros (OBLIGATORIO)



```python

\# ✅ CORRECTO - Almacenar parámetros como JSONB:

db.execute(text("""

&#x20;   INSERT INTO modificaciones\_escenario (parametros)

&#x20;   VALUES (:params::jsonb)

"""), {"params": '{"diametro\_mm": 300}'})



\# ❌ PROHIBIDO - Texto plano:

\# Pierde capacidad de query JSON en PostgreSQL

```



\### 7. ON DELETE CASCADE (OBLIGATORIO en SQL)



```sql

\-- ✅ CORRECTO - Cascada automática:

CREATE TABLE modificaciones\_escenario (

&#x20;   ...

&#x20;   escenario\_id INTEGER REFERENCES escenarios(id) ON DELETE CASCADE

);



CREATE TABLE resultados\_escenario (

&#x20;   ...

&#x20;   escenario\_id INTEGER REFERENCES escenarios(id) ON DELETE CASCADE

);



\-- Al borrar escenario, se borran automáticamente sus modificaciones y resultados



\-- ❌ PROHIBIDO - Sin CASCADE:

\-- Hay que borrar manualmente en 3 queries separadas (error-prone)

```



\### 8. Tipos de Modificación Válidos (WHITELIST)



```python

\# ✅ CORRECTO - Solo estos 8 tipos permitidos:

TIPOS\_VALIDOS = \[

&#x20;   "cerrar\_valvula",

&#x20;   "abrir\_valvula",

&#x20;   "cambiar\_diametro",

&#x20;   "cambiar\_rugosidad",

&#x20;   "agregar\_demanda",

&#x20;   "quitar\_demanda",

&#x20;   "cambiar\_elevacion",

&#x20;   "cerrar\_bomba"

]



\# Validar en router ANTES de insertar en BD

for mod in data.modificaciones:

&#x20;   if mod.tipo not in TIPOS\_VALIDOS:

&#x20;       raise HTTPException(400, f"Tipo inválido: {mod.tipo}")



\# ❌ PROHIBIDO:

\# Aceptar cualquier tipo (ej: "eliminar\_todo", "hack\_red")

\# Ejecutar directamente sin validar

```



\---



\## 🛡️ REGLAS HEREDADAS (Fases 1-3)



\### SQLAlchemy 2.x SÍNCRONO

```python

\# ✅ SIEMPRE:

with SessionLocal() as db:

&#x20;   db.execute(text("SQL"), {"param": value})



\# ❌ NUNCA:

\# db.query(Model).filter(...)

\# async with AsyncSession()

```



\### WNTR 1.x API

```python

\# ✅ Demanda:

nodo.demand\_timeseries\_list\[0].base\_value = valor



\# ✅ Guardar:

wn.write\_inpfile(ruta)



\# ❌ No usar:

\# nodo.base\_demand

\# wn.network.write\_inpfile()

```



\---



\## 📊 MÉTRICAS DE REFERENCIA FASE 4



\### Target:

\- \[ ] POST /api/v1/escenarios → 201 Created

\- \[ ] GET /api/v1/escenarios → Lista con estructura correcta

\- \[ ] GET /api/v1/escenarios/{id} → Detalle con modificaciones

\- \[ ] POST /api/v1/escenarios/{id}/simular → 202 Accepted

\- \[ ] DELETE /api/v1/escenarios/{id} → 204 No Content (solo admin)

\- \[ ] Tabla `resultados\_escenario` con delta por nodo

\- \[ ] 22+ tests pytest pasando

\- \[ ] Zero regressions Fases 1-3



\---



\## 📝 ÚLTIMA ACTUALIZACIÓN



\*\*Versión:\*\* v4.0 (Enero 2025)  

\*\*Autor:\*\* BlueMetrics Engineering Team  

\*\*Estado:\*\* Listo para Fase 4 - Escenarios What-If  

\*\*Próximo comando:\*\* `/start-fase4`

