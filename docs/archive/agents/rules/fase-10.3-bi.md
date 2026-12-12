# Rules: Fase 10.3 — BI Self-Service (Dashboards Personalizables)
**Versión:** 1.0
**Aplica a:** Fase 10.3 exclusivamente
**Última actualización:** 2026-05-26
**Dependencia:** `.agents/rules/fase-9-estabilizacion.md` (reglas generales), Fase 10.2 completada (PWA)

---

## 🎯 Principio Fundamental

**USAR GRAFANA OSS EXISTENTE, NO AÑADIR METABASE/SUPERSET.** Grafana ya está en el stack (`docker-compose.prod.yml`), tiene PostgreSQL como datasource, y soporta dashboards personalizables. Añadir Metabase duplica RAM, divide la atención de usuarios y engorda infraestructura sin beneficio real.

---

## 📊 Arquitectura BI con Grafana OSS

```
┌─────────────────────────────────────────────────────────────┐
│  USUARIO (Gerente / Analista)                               │
│  ┌──────────────────────────────────────────────────────┐  │
│  │  Grafana UI (https://data.empresa.com)              │  │
│  │  ├─ Dashboard Ejecutivo (KPIs SSPD)                 │  │
│  │  ├─ Dashboard Operativo (Presiones, Caudales)       │  │
│  │  ├─ Dashboard Financiero (IANC, ROI)                │  │
│  │  └─ Explorador de Datos (Query Builder)             │  │
│  └──────────────────────────────────────────────────────┘  │
└─────────────────────────────────────────────────────────────┘
                            │
                            ▼
┌─────────────────────────────────────────────────────────────┐
│  GRAFANA OSS (Datasource PostgreSQL Read-Only)              │
│  ┌──────────────────────────────────────────────────────┐  │
│  │  Filtro obligatorio: WHERE municipio_id = $__mid     │  │
│  │  Query timeout: 5s (statement_timeout PostgreSQL)    │  │
│  │  Variables obligatorias sin "All" option             │  │
│  └──────────────────────────────────────────────────────┘  │
└─────────────────────────────────────────────────────────────┘
                            │
                            ▼
┌─────────────────────────────────────────────────────────────┐
│  POSTGRESQL (Read-Only Replica o mismo servidor)            │
│  ┌──────────────────────────────────────────────────────┐  │
│  │  Vistas Materializadas (actualizadas cada hora)      │  │
│  │  ├─ mv_kpis_diarios_por_municipio                    │  │
│  │  ├─ mv_ianc_por_sector_diario                        │  │
│  │  ├─ mv_calidad_agua_resumen                          │  │
│  │  ├─ mv_alertas_por_tipo_semana                       │  │
│  │  └─ mv_consumo_facturado_mensual                     │  │
│  │                                                       │  │
│  │  Índices BTREE + GIST optimizados para BI            │  │
│  └──────────────────────────────────────────────────────┘  │
└─────────────────────────────────────────────────────────────┘
                            │
                            ▼ (refresh matview cada hora via Celery)
┌─────────────────────────────────────────────────────────────┐
│  Tablas Transaccionales (NO consultar directamente)         │
│  ├─ resultados_simulacion (billones de filas)              │
│  ├─ datos_facturacion                                       │
│  ├─ alertas                                                 │
│  └─ balance_hidrico                                         │
└─────────────────────────────────────────────────────────────┘
```

---

## 🗄️ Modelo de Datos Analítico (Vistas Materializadas)

### Reglas Obligatorias

1. **Vistas materializadas, NO consultas directas a tablas transaccionales**

```sql
-- ✅ CORRECTO — Vista materializada con índices
CREATE MATERIALIZED VIEW IF NOT EXISTS mv_kpis_diarios_por_municipio AS
SELECT
    m.id AS municipio_id,
    m.codigo,
    m.nombre,
    DATE(rs.timestamp) AS fecha,
    COUNT(DISTINCT rs.nodo_id) AS nodos_monitoreados,
    AVG(rs.presion) AS presion_promedio_mca,
    PERCENTILE_CONT(0.10) WITHIN GROUP (ORDER BY rs.presion) AS presion_p10,
    PERCENTILE_CONT(0.90) WITHIN GROUP (ORDER BY rs.presion) AS presion_p90,
    COUNT(DISTINCT CASE WHEN rs.presion < 10 THEN rs.nodo_id END) AS nodos_baja_presion,
    SUM(rs.demanda) AS demanda_total_ls
FROM municipios m
LEFT JOIN resultados_simulacion rs
    ON rs.municipio_id = m.id
    AND rs.timestamp > NOW() - INTERVAL '90 days'
WHERE m.activo = TRUE
GROUP BY m.id, m.codigo, m.nombre, DATE(rs.timestamp);

CREATE UNIQUE INDEX IF NOT EXISTS idx_mv_kpis_diarios
    ON mv_kpis_diarios_por_municipio (municipio_id, fecha);

-- ❌ PROHIBIDO — Query directo a tabla transaccional
SELECT * FROM resultados_simulacion
WHERE timestamp > NOW() - INTERVAL '90 days';
```

2. **Índice único obligatorio (para REFRESH CONCURRENTLY)**

```sql
-- ✅ CORRECTO — índice único permite refresh sin bloquear lecturas
CREATE UNIQUE INDEX idx_mv_ianc_sector
    ON mv_ianc_por_sector_diario (sector_id, fecha);

-- ❌ PROHIBIDO — sin índice único, refresh bloquea lecturas
CREATE INDEX idx_mv_ianc_sector
    ON mv_ianc_por_sector_diario (sector_id, fecha);
```

3. **Refresh con Celery Beat cada hora**

```python
# src/api/tasks/bi_refresh_tasks.py
@celery.task(name="app.tasks.bi_refresh_tasks.refrescar_vistas_bi", queue="general")
def refrescar_vistas_bi():
    """Refresca todas las vistas materializadas de BI."""
    VISTAS = [
        "mv_kpis_diarios_por_municipio",
        "mv_ianc_por_sector_diario",
        "mv_calidad_agua_resumen",
        "mv_alertas_por_tipo_semana",
        "mv_consumo_facturado_mensual",
    ]
    resultados = []
    with SessionLocal() as db:
        for vista in VISTAS:
            try:
                db.execute(text(f"REFRESH MATERIALIZED VIEW CONCURRENTLY {vista}"))
                db.commit()
                resultados.append(f"{vista}: OK")
            except Exception as e:
                db.rollback()
                resultados.append(f"{vista}: ERROR - {str(e)}")
    return f"Refresh completado: {' | '.join(resultados)}"
```

```python
# En celery_app.py beat_schedule
"refrescar-vistas-bi": {
    "task": "app.tasks.bi_refresh_tasks.refrescar_vistas_bi",
    "schedule": crontab(minute=30),  # Cada hora, minuto 30
    'options': {'queue': 'general'},
},
```

4. **VACUUM ANALYZE semanal (domingos 3 AM)**

```python
@celery.task(name="app.tasks.bi_maintenance_tasks.vacuum_analyze_bi", queue="general")
def vacuum_analyze_bi():
    """Mantiene estadísticas actualizadas para el query planner."""
    # VACUUM ANALYZE no puede correr dentro de transacción
    # Requiere autocommit
    ...
```

### Vistas Materializadas Obligatorias

| Vista | Propósito | Refresh | Tamaño estimado |
|-------|-----------|---------|-----------------|
| `mv_kpis_diarios_por_municipio` | Presión, demanda diaria | Cada hora | ~50 MB |
| `mv_ianc_por_sector_diario` | Balance hídrico por sector | Cada hora | ~30 MB |
| `mv_calidad_agua_resumen` | Cloro residual semanal | Cada hora | ~20 MB |
| `mv_alertas_por_tipo_semana` | Alertas por categoría | Cada hora | ~15 MB |
| `mv_consumo_facturado_mensual` | Consumo facturado | Cada hora | ~10 MB |
| `mv_riesgo_tuberias` | Score de riesgo snapshot | Cada hora | ~5 MB |

---

## 🔐 Datasource Grafana Read-Only

### Reglas Obligatorias

1. **Usuario PostgreSQL específico para BI (read-only)**

```sql
-- sql/012_bi_readonly_user.sql
CREATE ROLE grafana_bi WITH LOGIN PASSWORD 'CambiarEstaPassword2025!';

-- Solo SELECT en vistas materializadas
GRANT CONNECT ON DATABASE bluemetrics TO grafana_bi;
GRANT USAGE ON SCHEMA public TO grafana_bi;
GRANT SELECT ON mv_kpis_diarios_por_municipio TO grafana_bi;
GRANT SELECT ON mv_ianc_por_sector_diario TO grafana_bi;
GRANT SELECT ON mv_calidad_agua_resumen TO grafana_bi;
GRANT SELECT ON mv_alertas_por_tipo_semana TO grafana_bi;
GRANT SELECT ON mv_consumo_facturado_mensual TO grafana_bi;
GRANT SELECT ON mv_riesgo_tuberias TO grafana_bi;

-- Tablas auxiliares necesarias
GRANT SELECT ON municipios TO grafana_bi;
GRANT SELECT ON sectores_hidraulicos TO grafana_bi;

-- Timeout de statement (5 segundos máximo)
ALTER ROLE grafana_bi SET statement_timeout = '5000';
```

2. **Datasource Grafana provisionado (no UI manual)**

```yaml
# grafana/provisioning/datasources/bi-postgres.yml
apiVersion: 1
datasources:
  - name: BlueMetrics BI (Read-Only)
    type: postgres
    access: proxy
    url: postgres:5432
    database: bluemetrics
    user: grafana_bi
    secureJsonData:
      password: ${BI_POSTGRES_PASSWORD}
    jsonData:
      sslmode: disable
      postgresVersion: 1500
      timescaledb: false
      connMaxLifetime: 300
      maxOpenConns: 5
      maxIdleConns: 2
    isDefault: false
    editable: false
```

3. **NUNCA usar usuario `bmuser` (tiene write access)**

```yaml
# ❌ PROHIBIDO
user: bmuser  # Puede hacer INSERT/UPDATE/DELETE

# ✅ CORRECTO
user: grafana_bi  # Solo SELECT
```

---

## 🎨 Dashboards Pre-Construidos

### Reglas Obligatorias

1. **Tres dashboards base obligatorios**

| Dashboard | Audiencia | Contenido |
|-----------|-----------|-----------|
| **Ejecutivo** | Gerentes, directores | KPIs regulatorios SSPD (IANC, IRCA, continuidad) |
| **Operativo** | Ingenieros, supervisores | Presiones, caudales, alertas en tiempo real |
| **Financiero** | Gerentes, área financiera | Pérdidas económicas, ROI, priorización inversiones |

2. **Variables de dashboard obligatorias (sin "All")**

```json
{
  "templating": {
    "list": [
      {
        "name": "municipio_id",
        "type": "query",
        "query": "SELECT id AS value, nombre AS text FROM municipios WHERE activo = TRUE ORDER BY nombre",
        "hide": 0,
        "includeAll": false,
        "multi": false,
        "current": { "text": "Cereté", "value": 1 }
      },
      {
        "name": "periodo",
        "type": "custom",
        "options": [
          { "text": "Últimos 7 días", "value": "7d" },
          { "text": "Últimos 30 días", "value": "30d" },
          { "text": "Últimos 90 días", "value": "90d" }
        ],
        "includeAll": false
      }
    ]
  }
}
```

3. **TODAS las queries usan `$municipio_id`**

```sql
-- ✅ CORRECTO — filtro obligatorio
SELECT
    codigo AS "Municipio",
    ianc_promedio_pct AS "IANC %"
FROM mv_ianc_por_sector_diario
WHERE municipio_id = $__municipio_id
  AND fecha >= NOW() - INTERVAL '30 days'
ORDER BY ianc_promedio_pct DESC;

-- ❌ PROHIBIDO — sin filtro (fuga de datos entre municipios)
SELECT * FROM mv_ianc_por_sector_diario;
```

4. **Queries optimizadas (< 5s)**

```sql
-- ✅ CORRECTO — con límites y filtros
SELECT creada_en, tipo, severidad
FROM mv_alertas_por_tipo_semana
WHERE municipio_id = $__municipio_id
  AND semana > NOW() - INTERVAL '24 hours'
ORDER BY creada_en DESC
LIMIT 20;

-- ❌ PROHIBIDO — sin límites
SELECT * FROM mv_alertas_por_tipo_semana;
```

5. **Refresh interval apropiado**

| Dashboard | Refresh | Justificación |
|-----------|---------|---------------|
| Ejecutivo | 5 min | Datos agregados, no cambia cada segundo |
| Operativo | 30 s | Necesita datos frescos |
| Financiero | 1 hora | Datos mensuales, no cambia frecuente |

---

## 🔒 Gobernanza Multi-Tenant en Grafana OSS

### Limitaciones Conocidas de Grafana OSS

| Feature | Grafana OSS | Grafana Enterprise |
|---------|-------------|---------------------|
| Row-Level Security | ❌ No | ✅ Sí |
| Team-based folder permissions | ❌ No | ✅ Sí |
| SAML/OIDC SSO | ❌ No | ✅ Sí |
| Reporting (PDF) | ❌ No | ✅ Sí |
| Variables obligatorias | ✅ Sí | ✅ Sí |
| Datasource con filtros | ✅ Sí | ✅ Sí |

### Estrategia de Mitigación (Obligatoria)

1. **Datasource con filtro hardcoded por deployment**

```sql
-- Opción A: Un Grafana por municipio (NO multi-tenant real)
-- Cada deployment tiene su propio Grafana aislado

-- Opción B: Instancia compartida con queries SIEMPRE filtradas
-- Todas las queries llevan WHERE municipio_id = $__municipio_id
```

2. **Variables sin "All" option**

```json
// ❌ PROHIBIDO — permite ver todos los municipios
"includeAll": true

// ✅ CORRECTO — usuario debe elegir un municipio
"includeAll": false
```

3. **Default al municipio del usuario logueado**

```json
{
  "name": "municipio_id",
  "current": {
    "text": "${GRAFANA_DEFAULT_MUNICIPIO}",
    "value": "${GRAFANA_DEFAULT_MUNICIPIO_ID}"
  }
}
```

4. **Documentar limitación**

```markdown
## Limitación Conocida
En Grafana OSS, un usuario avanzado puede modificar queries para ver datos
de otros municipios. Mitigación: dashboards en modo "snapshot" (read-only)
para gerentes. Solo ingenieros con rol Editor pueden modificar queries.
```

---

## 👥 Roles y Permisos Grafana

### Reglas Obligatorias

1. **Tres roles definidos**

| Rol | Permisos | Usuarios |
|-----|----------|----------|
| **Viewer** | Solo ver dashboards pre-construidos | Gerentes, directores |
| **Editor** | Ver + crear/modificar dashboards | Ingenieros, analistas |
| **Admin** | Todo + gestión de usuarios | Soporte BlueMetrics |

2. **Viewer NO puede modificar queries**

```yaml
# Configuración en grafana.ini
[users]
allow_org_create = false
auto_assign_org_role = Viewer

[auth.anonymous]
enabled = false
```

3. **Script de setup de roles**

```bash
#!/bin/bash
# scripts/grafana-setup-rbac.sh

GF_URL="http://localhost:3000"
GF_ADMIN_USER="${GF_ADMIN_USER:-admin}"
GF_ADMIN_PASS="${GF_SECURITY_ADMIN_PASSWORD}"

# Crear usuarios Viewer (gerentes)
curl -s -X POST -u "${GF_ADMIN_USER}:${GF_ADMIN_PASS}" \
  -H "Content-Type: application/json" \
  -d '{"name":"Gerente Cereté","email":"gerente@ejemplo.invalid","login":"gerente_demo","password":"<DEFINIR_AL_INSTALAR>","role":"Viewer"}' \
  "${GF_URL}/api/admin/users"
```

---

## 📚 Capacitación y Documentación

### Reglas Obligatorias

1. **Guía de usuario BI obligatoria**

```markdown
# Guía de Usuario — BI Self-Service
**Audiencia:** Gerentes, analistas, supervisores operativos

## Acceso
1. Ingresa a `https://data.empresa.com`
2. Usa tus credenciales
3. Selecciona tu municipio en el filtro superior (obligatorio)

## Dashboards Disponibles
### 1. Dashboard Ejecutivo
**Para quién:** Gerentes, directores
**Qué muestra:** KPIs regulatorios SSPD
**Cuándo usar:** Reuniones de junta, reportes mensuales

### 2. Dashboard Operativo
**Para quién:** Ingenieros, supervisores
**Qué muestra:** Presiones, caudales, alertas
**Cuándo usar:** Monitoreo diario

### 3. Dashboard Financiero
**Para quién:** Gerentes, área financiera
**Qué muestra:** Pérdidas económicas, ROI
**Cuándo usar:** Planeación de presupuesto
```

2. **Video tutorial (5 minutos)**

```markdown
## Guion Video BI Self-Service

**[0:00 - 0:30] Introducción**
"Hola, bienvenido al BI Self-Service de BlueMetrics..."

**[0:30 - 1:30] Acceso y navegación**
"1. Ingresa a data.empresa.com
2. Selecciona tu municipio (obligatorio)
3. Verás 3 carpetas de dashboards..."

**[1:30 - 3:00] Dashboard Ejecutivo**
"Este dashboard muestra los KPIs regulatorios SSPD..."

**[3:00 - 4:00] Personalización**
"Si quieres personalizar un dashboard..."

**[4:00 - 5:00] Exportar y compartir**
"Para exportar datos..."
```

3. **FAQs y troubleshooting**

```markdown
## Preguntas Frecuentes

### ¿Por qué no puedo ver datos de otros municipios?
Por seguridad y gobernanza, cada usuario solo puede ver datos
de su municipio asignado.

### ¿Los datos están actualizados?
Los datos se actualizan cada hora automáticamente.

### ¿Puedo exportar datos?
Sí, todos los paneles tienen opción de exportar a CSV/Excel.

### ¿Qué hago si un dashboard está lento?
Reporta al administrador. Puede ser una query que necesita optimizarse.
```

---

## ⚡ Performance y Optimización

### Reglas Obligatorias

1. **Query timeout de 5 segundos**

```sql
-- Configurado a nivel de rol PostgreSQL
ALTER ROLE grafana_bi SET statement_timeout = '5000';
```

2. **Índices optimizados para queries BI comunes**

```sql
-- Índice para queries por fecha
CREATE INDEX idx_mv_kpis_fecha
    ON mv_kpis_diarios_por_municipio (fecha DESC);

-- Índice para queries por municipio + fecha
CREATE INDEX idx_mv_ianc_mun_fecha
    ON mv_ianc_por_sector_diario (municipio_id, fecha DESC);

-- Índice para queries de alertas recientes
CREATE INDEX idx_mv_alertas_semana
    ON mv_alertas_por_tipo_semana (semana DESC);
```

3. **Rate limiting de queries (10 queries/min por usuario)**

```yaml
# Configuración en Grafana
[dashboards]
min_refresh_interval = 5s

[alerting]
max_attempts = 3
```

4. **Monitoreo de queries lentas**

```sql
-- Ver queries que superan 5s
SELECT pid, now() - pg_stat_activity.query_start AS duration, query
FROM pg_stat_activity
WHERE (now() - pg_stat_activity.query_start) > interval '5 seconds'
  AND usename = 'grafana_bi';
```

---

## 🚫 Anti-Patrones Prohibidos en Fase 10.3

1. **Añadir Metabase o Superset al stack**
   - Grafana OSS ya está, ya tiene PostgreSQL, ya soporta dashboards
   - Duplicar herramientas = duplicar RAM, dividir atención, engordar infraestructura
   - Costo de mantenimiento doble

2. **Queries directas a tablas transaccionales**
   - `resultados_simulacion` tiene billones de filas
   - Query sin filtro puede tardar minutos o colapsar BD
   - Siempre usar vistas materializadas

3. **Variables de dashboard con "All" option**
   - Permite ver datos de todos los municipios
   - Viola gobernanza multi-tenant
   - Siempre `includeAll: false`

4. **Usuario `bmuser` como datasource**
   - Tiene write access (INSERT/UPDATE/DELETE)
   - Si query maliciosa modifica datos, es catastrófico
   - Siempre usar `grafana_bi` (read-only)

5. **Queries sin `WHERE municipio_id`**
   - Fuga de datos entre municipios
   - Todas las queries deben filtrar por `$__municipio_id`
   - Sin excepción

6. **Queries sin límites (LIMIT)**
   - Puede retornar millones de filas
   - Timeout de 5s no es suficiente
   - Siempre usar `LIMIT` razonable (< 1000 filas)

7. **Refresh interval < 5s**
   - Sobrecarga BD con queries innecesarias
   - Datos BI no cambian cada segundo
   - Mínimo 5s para dashboards operativos

8. **Dashboards sin variables de filtro**
   - Usuario no puede elegir municipio
   - O ve todos (fuga) o ninguno (inútil)
   - Siempre incluir `$municipio_id` y `$periodo`

9. **Viewer con permisos de Editor**
   - Puede modificar queries y ver otros municipios
   - Gerentes deben ser Viewer, no Editor
   - Solo ingenieros tienen Editor

10. **Sin capacitación de usuarios**
    - Usuarios no-técnicos no saben usar Grafana
    - Guías y videos son obligatorios
    - Sin capacitación, BI no se usa

---

## 📊 Métricas de Éxito de Fase 10.3

| Métrica | Objetivo | Medición |
|---------|----------|----------|
| Vistas materializadas creadas | 6 | `\dm+ mv_*` en psql |
| Refresh time total | < 5 min (6 vistas) | Logs de Celery task |
| Query time promedio | < 2s | `pg_stat_statements` |
| Query time P95 | < 5s | `pg_stat_statements` |
| Dashboards pre-construidos | 3 | Grafana UI |
| Usuarios capacitados | 100% gerentes | Encuesta post-capacitación |
| Satisfacción de usuario | > 4/5 | Encuesta NPS |
| Queries sin filtro municipio | 0 | Auditoría de queries |
| Queries > 5s | < 1% del total | `pg_stat_statements` |
| Tickets de soporte BI | < 5/semana | Sistema de tickets |

---

## 🎓 Mentalidad del Agente en Fase 10.3

1. **Grafana OSS es suficiente:** No necesitas Metabase/Superset para BI self-service
2. **Vistas materializadas son obligatorias:** Queries BI pesadas no deben afectar BD transaccional
3. **Variables obligatorias sin "All":** Previenen fugas de datos entre municipios
4. **Usuario read-only:** `grafana_bi` solo puede SELECT, nunca INSERT/UPDATE/DELETE
5. **Queries con filtro `municipio_id`:** Todas, sin excepción
6. **Capacitación es crítica:** Usuarios no-técnicos necesitan guías y videos
7. **Performance es UX:** Query < 2s se siente instantánea, > 5s se siente lenta
8. **Refresh interval razonable:** 5s mínimo, datos BI no cambian cada segundo
9. **Gobernanza documentada:** Limitaciones de Grafana OSS explicadas claramente
10. **Monitoreo de queries lentas:** Detectar y optimizar queries problemáticas

---

## 📚 Referencias

### Guías del Proyecto
- `.agents/rules/fase-9-estabilizacion.md` — Reglas generales
- `.agents/rules/fase-9.5-observabilidad.md` — Observabilidad
- `.agents/workflows/19-fase10.3-bi-self-service.md` — Workflow STEP a STEP
- `BlueMetrics_Guia_Construccion_v2.0.docx` — Sección de producción

### Recursos Externos
- [Grafana Documentation](https://grafana.com/docs/grafana/latest/)
- [Grafana Provisioning](https://grafana.com/docs/grafana/latest/administration/provisioning/)
- [PostgreSQL Materialized Views](https://www.postgresql.org/docs/15/sql-creatematerializedview.html)
- [PostgreSQL REFRESH MATERIALIZED VIEW](https://www.postgresql.org/docs/15/sql-refreshmaterializedview.html)
- [Grafana Variables](https://grafana.com/docs/grafana/latest/variables/)
- [PostgreSQL statement_timeout](https://www.postgresql.org/docs/15/runtime-config-client.html#GUC-STATEMENT-TIMEOUT)
- [Grafana RBAC (Enterprise)](https://grafana.com/docs/grafana/latest/administration/roles-and-permissions/)