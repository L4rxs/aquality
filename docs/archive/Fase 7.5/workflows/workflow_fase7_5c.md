# 📊 Workflow: Fase 7.5c - Idempotencia & Consolidación DB
## Trigger
`/run-7.5c`
## Contexto
Ejecuta DESPUÉS de validar 7.5b. Este workflow elimina duplicados históricos, garantiza integridad referencial y unifica capa de datos.
## Tareas de Código/Config a Generar (OBLIGATORIO)
### 1. Migración SQL Segura `sql/008_telemetria.sql` (Idempotente)
* ANTES de añadir el CONSTRAINT UNIQUE, ejecutar limpieza de duplicados históricos:
  ```sql
  WITH duplicados AS (
    SELECT id,
           ROW_NUMBER() OVER (
             PARTITION BY municipio_id, nodo_id, tipo_sensor, ventana_inicio
             ORDER BY id DESC  -- Corregido: usa ID serial como proxy de inserción más reciente
           ) as rn
    FROM telemetria_promedios
  )
  DELETE FROM telemetria_promedios WHERE id IN (SELECT id FROM duplicados WHERE rn > 1);
  ```
* Añadir constraint único de forma idempotente:
  ```sql
  DO $$
  BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'uq_telemetria_ventana') THEN
      ALTER TABLE telemetria_promedios
      ADD CONSTRAINT uq_telemetria_ventana UNIQUE (municipio_id, nodo_id, tipo_sensor, ventana_inicio);
    END IF;
  END $$;
  ```
* Añadir FKs compuestas:
  `FOREIGN KEY (municipio_id, nodo_id) REFERENCES nodos(municipio_id, id) ON DELETE CASCADE`
* Añadir índices BTREE si faltan para `(municipio_id, nodo_id, timestamp DESC)`.

### 2. Upsert Idempotente en `src/api/tasks/telemetry_tasks.py`
* Reemplazar `INSERT` por:
  `ON CONFLICT (municipio_id, nodo_id, tipo_sensor, ventana_inicio) DO UPDATE SET valor_prom = EXCLUDED.valor_prom, valor_min = EXCLUDED.valor_min, valor_max = EXCLUDED.valor_max, muestras = EXCLUDED.muestras`
* Asegurar que `ventana_inicio` usa `date_bin('5 minutes', ...)`.

### 3. Consolidar Capa de Datos (Módulo por Módulo)
* Migrar `src/api/routers/municipios.py`, `nodos.py`, `simulaciones.py` de `psycopg2` a `SessionLocal() + text()`.
* Usar patrón: `with SessionLocal() as db: db.execute(text("SQL"), {"key": val})`
* Eliminar sintaxis SQLAlchemy 1.x (`db.query()`, kwargs en `execute()`).
* Forzar filtro por `municipio_id` en todos los JOINs/WHERE.

### 4. Validación
Ejecutar:
```bash
grep 'uq_telemetria_ventana\|UNIQUE.*municipio_id.*nodo_id.*tipo_sensor.*ventana_inicio' sql/008_telemetria.sql && echo "PASS: UNIQUE" || echo "FAIL"
grep -A2 'ON CONFLICT' src/api/tasks/telemetry_tasks.py | head -5
grep -r 'psycopg2.connect' src/api/routers/ src/db_helpers/ && echo "FAIL: psycopg2 legacy" || echo "PASS: Capa consolidada"
docker exec bm_postgres psql -U bmuser -d bluemetrics -c "SELECT COUNT(*) FROM telemetria_promedios;" 
# Debe retornar conteo sin error de constraint
```
## Output Esperado
* Archivos modificados: `sql/008_telemetria.sql`, `src/api/tasks/telemetry_tasks.py`, `src/api/routers/{municipios,nodos,simulaciones}.py`
* Deduplicación histórica segura (ordenada por id), telemetría idempotente, FKs compuestas, routers legacy en SQLAlchemy 2.x.
* Validación bash retorna PASS en los 4 checks.