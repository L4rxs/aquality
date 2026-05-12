# Rule: BlueMetrics Core Architecture & Phase 6 Constraints

## Context Activation
**Mode:** Always On
**Scope:** Entire Workspace (gemelo-hidraulico/)

---

## 🎯 ESTADO ACTUAL DEL PROYECTO (FASE 5 COMPLETADA)

### Infraestructura Funcional:
✅ Docker Compose (Postgres PostGIS, Redis, API FastAPI, 2 Workers Celery, Grafana)
✅ Base de datos con **26 tablas** (20 base + 3 calibración + 3 escenarios + 6 fase 6 recién creadas)
✅ **JWT/RBAC** funcionando (`require_role` en `src/api/core/security.py`)
✅ **IA Predictiva:** N-HiTS (NeuralForecast) entrenado + STUMPY (Matrix Profiles) para anomalías.
✅ **PK Compuesta:** La tabla `nodos` tiene PK `(municipio_id, id)`. TODO JOIN debe incluir AMBAS columnas.

### Stack Tecnológico Confirmado:
- **Python:** 3.11+ | **FastAPI:** 0.104.1+
- **SQLAlchemy:** 2.0.x (MODO SÍNCRONO OBLIGATORIO - `text()`)
- **WNTR:** 1.2.0 (Motor hidráulico. **NO thread-safe**)
- **Celery:** 5.3.4 + Redis 7
- **ReportLab:** 4.0.7 (En requirements.txt, sin usar hasta hoy)
- **Pandas/NumPy:** Procesamiento de datos

---

## 🛡️ REGLAS TÉCNICAS INQUEBRANTABLES

### 1. SQLAlchemy 2.x SÍNCRONO (CRÍTICO)
```python
# ✅ CORRECTO:
with SessionLocal() as db:
    resultado = db.execute(text("SELECT ... WHERE id = :id"), {"id": val}).fetchall()
# ❌ PROHIBIDO: db.query(Model).filter(...) | db.execute("SQL sin dict")
```

### 2. Primary Key Compuesta en `nodos` (NUEVO FASE 6)
```python
# ✅ CORRECTO (JOIN en Balance/Calidad):
query = text("""
    SELECT rs.demanda, n.tipo 
    FROM resultados_simulacion rs
    JOIN nodos n ON rs.nodo_id = n.id AND rs.municipio_id = n.municipio_id
    WHERE rs.municipio_id = :mun_id
""")
# ❌ PROHIBIDO: JOIN nodos n ON rs.nodo_id = n.id
```

### 3. Colas Celery (OBLIGATORIO)
- **WNTR Tasks (Simulación Hidráulica/Calidad):** Queue `simulacion` (concurrency=1).
- **Tasks de BD/Cálculos/PDFs:** Queue `general` (concurrency=4).

### 4. WNTR 1.x API Quality (NUEVO FASE 6B) - CORREGIDO GUÍA v2.0
```python
# ✅ Activar calidad en WNTR:
wn.options.quality.parameter = 'CHEMICAL'  # NO 'CHLORINE'

# ✅ Fuente CONTINUA de cloro en reservorios (NO initial_quality):
for res_name in wn.reservoir_name_list:
    wn.add_source(
        name=f"src_{res_name}", node_name=res_name,
        source_type="CONCEN", quality=1.0, pattern=None
    )

# ✅ Decaimiento en tuberías (CORRECCIÓN GUÍA v2.0):
pipe.bulk_lcoeff = -0.5  # NEGATIVO. NO .bulk_coeff

# ✅ Extraer resultados cloro:
res = sim.run_sim()
cloro = res.node['quality']  # mg/L

# ✅ Edad del agua (requiere 2da simulación en modo AGE):
wn2 = wntr.network.WaterNetworkModel(inp_path)
wn2.options.quality.parameter = 'AGE'
res_edad = wntr.sim.EpanetSimulator(wn2).run_sim()
edad_horas = res_edad.node['quality'] / 3600  # WNTR devuelve SEGUNDOS
```

### 5. Cálculo IANC sin IoT (NUEVO FASE 6A)
- `Entrada = SUM(ABS(demanda))` para `reservoir` o `tank`.
- `Consumido = SUM(demanda)` para `junction`.
- `IANC% = ((Entrada - Consumido) / Entrada) * 100`.

### 6. ReportLab Basico (NUEVO FASE 6C)
Usar `SimpleDocTemplate`, `Paragraph`, y `Spacer`. Retornar `FileResponse` de FastAPI. Ruta de guardado: `/app/reportes/`.