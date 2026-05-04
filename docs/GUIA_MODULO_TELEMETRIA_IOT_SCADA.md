# Guía de construcción — Módulo de telemetría (IoT / SCADA) para BlueMetrics

| **Documento** | Guía técnica complementaria a la plataforma BlueMetrics |
| **Versión**   | 1.0 |
| **Audiencia** | Ingeniería de sistemas, automatización industrial (OT), desarrollo backend |
| **Relación**  | Se apoya en [GUIA_COMPLETA_BLUEMETRICS.md](GUIA_COMPLETA_BLUEMETRICS.md) y en el esquema real del repo: [sql/schema.sql](../sql/schema.sql) |

Esta guía explica **cómo añadir** un módulo opcional de **mediciones de campo** (sensores IoT, exportaciones SCADA, OPC UA, MQTT, etc.) **después** de tener operativo el núcleo del gemelo (PostGIS + EPANET/WNTR + API). No sustituye manuales de fabricantes de PLCs ni certificaciones de ciberseguridad OT.

---

## Tabla de contenidos

1. [Propósito y contexto en BlueMetrics](#sección-1--propósito-y-contexto-en-bluemetrics)
2. [Glosario de términos](#sección-2--glosario-de-términos)
3. [Nivel 0 — Decisiones previas](#sección-3--nivel-0--decisiones-previas)
4. [Nivel 1 — Ingestión por lotes (CSV / export SCADA)](#sección-4--nivel-1--ingestión-por-lotes-csv--export-scada)
5. [Nivel 2 — API REST push (FastAPI)](#sección-5--nivel-2--api-rest-push-fastapi)
6. [Nivel 3 — Colas y workers (MQTT, Redis, Celery)](#sección-6--nivel-3--colas-y-workers-mqtt-redis-celery)
7. [Nivel 4 — SCADA industrial (OPC UA, Modbus, gateway)](#sección-7--nivel-4--scada-industrial-opc-ua-modbus-gateway)
8. [Nivel 5 — Escala, series temporales y agregados](#sección-8--nivel-5--escala-series-temporales-y-agregados)
9. [Integración funcional con simulación y alertas](#sección-9--integración-funcional-con-simulación-y-alertas)
10. [Seguridad y operación](#sección-10--seguridad-y-operación)
11. [Roadmap sugerido por fases](#sección-11--roadmap-sugerido-por-fases)
12. [Apéndices](#sección-12--apéndices)

---

## SECCIÓN 1 — Propósito y contexto en BlueMetrics

### Qué se hace

Se define una **capa de datos medidos** (telemetría) que convive con la **capa simulada** que ya persiste en `resultados_simulacion` y que alimenta endpoints como el detalle de nodo en la API.

### Por qué

La [Guía completa](GUIA_COMPLETA_BLUEMETRICS.md) describe un gemelo centrado en simulación periódica EPANET/WNTR y calibración con facturación. Las mediciones físicas **no son obligatorias** para ese diseño, pero muchas acueductos ya tienen SCADA o sensores: reutilizar esas lecturas mejora **situational awareness**, **validación del modelo** y **alertas** basadas en la red real.

### Cómo se relaciona con el código actual

En [src/api/routers/red.py](../src/api/routers/red.py), el endpoint `GET /red/nodos/{nodo_id}` obtiene `ultima_presion` y `ultima_lectura` desde la tabla **`resultados_simulacion`** (presión **simulada** por WNTR), no desde sensores:

```124:139:src/api/routers/red.py
    row = db.execute(text("""
        SELECT 
            n.id, n.tipo, n.elevacion, n.demanda_base,
            ST_AsGeoJSON(n.geom)::json as geometry,
            m.nombre as municipio,
            rs.presion as ultima_presion,
            rs.timestamp as ultima_lectura
        FROM nodos n
        LEFT JOIN municipios m ON n.municipio_id = m.id
        LEFT JOIN LATERAL (
            SELECT presion, timestamp 
            FROM resultados_simulacion 
            WHERE nodo_id = :nid 
            ORDER BY timestamp DESC 
            LIMIT 1
        ) rs ON true
```

El módulo de telemetría añadiría tablas y consultas **paralelas** (p. ej. `telemetria_lecturas`) y, en una evolución de la API, campos explícitos del tipo `ultima_presion_medida` vs `ultima_presion_simulada`.

### Verifica

- Entiendes la diferencia entre filas escritas por el **simulador** (`resultados_simulacion`) y filas que escribirá el **ingestor IoT/SCADA** (nuevas tablas recomendadas en esta guía).

### Si algo falla (conceptual)

- Mezclar medido y simulado en la **misma** fila sin convención clara genera informes incorrectos. Mantén **origen** y **tipo de dato** explícitos en esquema o en columnas.

---

## SECCIÓN 2 — Glosario de términos

| Término | Definición breve |
|--------|-------------------|
| **Acueducto / red de distribución** | Sistema físico de tuberías, nodos, bombas, tanques y reservorios que transporta agua potable. |
| **BlueMetrics** | Plataforma de gemelo digital hidráulico del proyecto; usa PostgreSQL/PostGIS, EPANET/WNTR y FastAPI según documentación. |
| **Calibración** | Ajuste de parámetros del modelo (demandas, rugosidades) para acercar resultados simulados a **facturación** o **mediciones**. |
| **Celery** | Cola de tareas distribuidas en Python; en la guía completa orquesta simulaciones e ingestión. En el MVP del repo puede existir un scheduler distinto; el patrón de ingestión masiva es el mismo conceptualmente. |
| **CSV** | Archivo de valores separados por comas; formato típico de exportación desde SCADA u hojas de cálculo. |
| **DMZ (Zona desmilitarizada)** | Segmento de red intermedio entre OT e IT donde viven gateways y APIs expuestas con reglas de firewall estrictas. |
| **Downsampling** | Reducción de frecuencia de puntos (p. ej. de 1 s a 5 min) guardando agregados (media, min, max). |
| **Edge computing** | Procesamiento cerca del sensor o PLC (en planta) para filtrar, agregar o cifrar antes de enviar a la nube/servidor. |
| **EPANET / WNTR** | Motor de simulación hidráulica y de calidad; WNTR es la interfaz Python usada en el proyecto. |
| **FastAPI** | Framework web del proyecto para REST; ver [src/api/main.py](../src/api/main.py). |
| **Gateway (IoT/SCADA)** | Software o appliance que traduce protocolos industriales o MQTT a HTTP/SQL hacia BlueMetrics. |
| **Gemelo digital** | Representación actualizada del sistema físico; aquí combina **modelo** + **datos operativos** (y opcionalmente **telemetría**). |
| **Idempotencia** | Reenviar el mismo evento no duplica efectos indeseados; en telemetría se logra con claves únicas `(dispositivo_id, metrica, ts)` o upsert controlado. |
| **IoT (Internet de las cosas)** | Dispositivos con conectividad IP o LPWAN que publican telemetría (a menudo vía MQTT). |
| **IT (Tecnologías de información)** | Red corporativa, servidores de aplicación, bases de datos accesibles desde oficina. |
| **JSON** | Formato de intercambio usado típicamente en APIs REST. |
| **JWT** | Token firmado usado en [src/api/routers/auth.py](../src/api/routers/auth.py) para usuarios humanos; para gateways a máquina a menudo se prefieren **API keys** o **mTLS**. |
| **mca (metros de columna de agua)** | Unidad de presión usada en `resultados_simulacion.presion` en [sql/schema.sql](../sql/schema.sql). |
| **MQTT** | Protocolo publicar/suscribir ligero; requiere un **broker** (Mosquitto, HiveMQ, etc.). |
| **mTLS** | TLS mutuo: cliente y servidor se autentican con certificados; muy usado entre gateways y API en entornos críticos. |
| **OPC UA** | Estándar industrial de interoperabilidad con modelo de objetos, seguridad y suscripciones; común en SCADA modernos. |
| **OT (Tecnologías operativas)** | Red de planta: PLCs, RTU, variadores, instrumentación. |
| **PLC** | Controlador lógico programable que ejecuta la lógica de automatización en planta. |
| **PostGIS** | Extensión geoespacial de PostgreSQL; almacena geometrías de `nodos` y `tuberias`. |
| **RTU** | Unidad remota de telemetría, frecuente en pozos o remotos sin PLC completo. |
| **SCADA** | Software de supervisión, control y adquisición de datos sobre PLCs/RTU. |
| **Serie temporal** | Secuencia ordenada por tiempo `(timestamp, valor[, calidad])` por tag o por nodo. |
| **Simulación** | Resultados generados por WNTR guardados en `resultados_simulacion` ligados a `simulaciones`. |
| **Tag** | Identificador lógico de una señal en SCADA (p. ej. `PT_SECTOR_NORTE_PRES`). |
| **Telemetría** | Transmisión automática de mediciones hacia un sistema central. |
| **TimescaleDB** | Extensión PostgreSQL para datos de series temporales (hipertablas, compresión, retención). |
| **UTC** | Hora estándar recomendada para almacenar timestamps; convierte a zona local solo en UI. |

---

## SECCIÓN 3 — Nivel 0 — Decisiones previas

### Qué se hace

Antes de escribir código o abrir puertos, se documenta: **variables**, **frecuencia**, **retención**, **dueño del dato**, **mapeo a la red EPANET** y **nivel de criticidad** (solo lectura vs. acciones automáticas).

### Por qué

Sin `tag → nodo_epanet_id` (campo `nodos.id` en el esquema actual) las presiones medidas **no se pueden comparar** con las simuladas ni ubicar en el mapa GeoJSON.

### Cómo

1. **Lista de métricas** (ejemplos): presión en nodo, caudal en tramo crítico, nivel de tanque, estado bomba ON/OFF, cloro si existe analizador en línea.
2. **Granularidad**: si el SCADA muestrea cada 500 ms pero el gemelo actualiza mapas cada hora, define **raw** (almacén) vs **operacional** (agregado 1 min / 5 min / 1 h).
3. **Retención**: legal/contractual (años) vs operativo (meses). Afecta particionado y backups.
4. **Mapeo**: tabla de configuración (en BD o YAML versionado) con columnas mínimas:

| tag_scada | municipio_id | nodo_id (FK lógico) | metrica | unidad_origen | factor_escala |
|-----------|--------------|---------------------|---------|----------------|-----------------|
| PT_J12 | 1 | J-12 | presion | bar | 10.197... → mca |

5. **Diagrama de arquitectura lógica**:

```mermaid
flowchart LR
  subgraph ot [OT_planta]
    PLC[PLC_RTU]
    SCADA[SCADA_servidor]
  end
  subgraph dmz [DMZ_opcional]
    GW[Gateway_MQTT_HTTP]
  end
  subgraph it [IT_BlueMetrics]
    API[FastAPI]
    DB[(PostgreSQL_PostGIS)]
    SIM[WNTR_simulador]
  end
  PLC --> SCADA
  SCADA --> GW
  GW --> API
  API --> DB
  SIM --> DB
```

### Verifica

- Existe un documento interno (aunque sea una hoja) con **todos los tags** y su `nodos.id` validado por hidráulica/GIS.
- Se acordó si la fuente de tiempo es **GPS/NTP** del SCADA (desfases corregidos).

### Si algo falla

- **IDs de nodo distintos** entre modelo EPANET y SCADA: alinear nombres en `.inp` / PostGIS antes de ingestión.
- **Unidades distintas** (psi, bar, kPa): convertir siempre a **mca** para presión si se quiere comparar con `resultados_simulacion.presion`.

---

## SECCIÓN 4 — Nivel 1 — Ingestión por lotes (CSV / export SCADA)

### Qué se hace

Export periódico (diario/horario) desde el SCADA u hoja de cálculo → validación → carga masiva en **nuevas tablas** de telemetría (recomendado), sin mezclar con `resultados_simulacion`.

### Por qué

Es el camino **menor resistencia**: no requiere abrir puertos en tiempo real ni protocolos industriales hacia el servidor BlueMetrics; solo archivos o SFTP.

### Cómo (modelo de datos sugerido)

Las siguientes tablas **no existen** hoy en [sql/schema.sql](../sql/schema.sql); son una **migración recomendada**. Ajusta nombres y tipos según políticas internas.

```sql
-- Catálogo de fuentes de medición (sensor, PLC, export SCADA manual)
CREATE TABLE IF NOT EXISTS telemetria_fuentes (
    id SERIAL PRIMARY KEY,
    municipio_id INTEGER NOT NULL REFERENCES municipios(id) ON DELETE CASCADE,
    nombre VARCHAR(100) NOT NULL,
    tipo VARCHAR(30) NOT NULL CHECK (tipo IN ('scada_export', 'plc_gateway', 'iot_device', 'manual_csv')),
    descripcion TEXT,
    activo BOOLEAN DEFAULT TRUE,
    creado_en TIMESTAMPTZ DEFAULT NOW()
);

-- Mapeo tag / canal → nodo de la red (clave operativa)
CREATE TABLE IF NOT EXISTS telemetria_mapeos (
    id SERIAL PRIMARY KEY,
    fuente_id INTEGER NOT NULL REFERENCES telemetria_fuentes(id) ON DELETE CASCADE,
    tag_externo VARCHAR(200) NOT NULL,
    nodo_id VARCHAR(50) NOT NULL REFERENCES nodos(id) ON DELETE CASCADE,
    metrica VARCHAR(40) NOT NULL CHECK (metrica IN ('presion', 'caudal', 'nivel', 'cloro', 'estado_digital', 'otro')),
    unidad_almacenada VARCHAR(20) NOT NULL DEFAULT 'mca',
    UNIQUE (fuente_id, tag_externo)
);

-- Lecturas normalizadas (serie temporal)
CREATE TABLE IF NOT EXISTS telemetria_lecturas (
    id BIGSERIAL PRIMARY KEY,
    municipio_id INTEGER NOT NULL REFERENCES municipios(id) ON DELETE CASCADE,
    fuente_id INTEGER NOT NULL REFERENCES telemetria_fuentes(id) ON DELETE CASCADE,
    mapeo_id INTEGER REFERENCES telemetria_mapeos(id) ON DELETE SET NULL,
    nodo_id VARCHAR(50) NOT NULL REFERENCES nodos(id) ON DELETE CASCADE,
    metrica VARCHAR(40) NOT NULL,
    ts TIMESTAMPTZ NOT NULL,
    valor DOUBLE PRECISION NOT NULL,
    calidad SMALLINT DEFAULT 192,
    payload_raw JSONB,
    UNIQUE (fuente_id, nodo_id, metrica, ts)
);

CREATE INDEX IF NOT EXISTS idx_tel_lect_nodo_ts ON telemetria_lecturas (nodo_id, ts DESC);
CREATE INDEX IF NOT EXISTS idx_tel_lect_mun_ts ON telemetria_lecturas (municipio_id, ts DESC);
```

**Formato CSV sugerido** (cabecera literal):

```text
timestamp_utc,nodo_id,metrica,valor,calidad,tag_externo_opcional
2026-04-22T14:00:00Z,J-12,presion,32.4,192,PT_SECTOR_NORTE
```

### Cómo (carga)

**Opción A — PostgreSQL `COPY`** (rápido para millones de filas):

1. Cargar a una tabla `staging_telemetria` sin FKs.
2. Validar rangos y JOIN con `telemetria_mapeos` / `nodos`.
3. `INSERT INTO telemetria_lecturas ... SELECT ...` con `ON CONFLICT DO NOTHING` según `UNIQUE`.

**Opción B — Script Python** (misma lógica que el pipeline CSV de facturación de la guía completa: validar, transformar, insertar por lotes con transacción).

### Verifica

```sql
SELECT nodo_id, metrica, MAX(ts) AS ultima_ts, COUNT(*) AS n
FROM telemetria_lecturas
GROUP BY nodo_id, metrica
ORDER BY ultima_ts DESC
LIMIT 20;
```

### Si algo falla

| Síntoma | Causa probable |
|--------|----------------|
| FK violation en `nodo_id` | Typo en ID respecto a tabla `nodos`. |
| Duplicados | Reejecución del mismo archivo; usar `ON CONFLICT` o staging con `DISTINCT`. |
| Timestamps desordenados | Mezcla de zona local sin conversión; normalizar a UTC antes de insertar. |

---

## SECCIÓN 5 — Nivel 2 — API REST push (FastAPI)

### Qué se hace

Exponer endpoints que reciban **lotes de lecturas** desde un gateway confiable y las persistan en `telemetria_lecturas`, siguiendo el patrón de routers en [src/api/main.py](../src/api/main.py).

### Por qué

Muchos sistemas y plataformas IoT saben hablar **HTTPS + JSON** nativamente. Desacopla el protocolo OT del código BlueMetrics: el gateway traduce, la API valida y escribe.

### Cómo (diseño de endpoints sugerido)

| Método | Ruta sugerida | Rol |
|--------|---------------|-----|
| `POST` | `/api/v1/telemetria/lecturas` | Inserción batch (cuerpo JSON con array de lecturas). |
| `GET` | `/api/v1/telemetria/nodos/{nodo_id}/serie` | Consulta histórica `desde`/`hasta` (solo lectura; puede ser público interno o autenticado). |

**Ejemplo de cuerpo JSON** (ver también [Apéndice A](#apéndice-a--json-mínimo-para-post-telemetríalecturas)):

Autenticación:

- **Usuarios humanos**: flujo JWT documentado en [src/api/routers/auth.py](../src/api/routers/auth.py) (`POST /api/v1/auth/login`, header `Authorization: Bearer ...`).
- **Gateways máquina**: se recomienda **API key** en header (`X-API-Key`) o **mTLS** delante de Nginx; la guía completa menciona rate limiting como recomendación en producción para auth.

### Verifica

```bash
curl -sS -X POST "http://localhost:8000/api/v1/telemetria/lecturas" \
  -H "Content-Type: application/json" \
  -H "X-API-Key: SECRETO" \
  -d @payload.json
```

Luego consulta SQL o `GET` de serie.

### Si algo falla

- **401/403**: clave rotada o IP no permitida en firewall.
- **413 Payload Too Large**: reducir tamaño de batch o subir límite en reverse proxy.
- **Timeouts**: insertar en lotes más pequeños o usar Nivel 3 (cola).

---

## SECCIÓN 6 — Nivel 3 — Colas y workers (MQTT, Redis, Celery)

### Qué se hace

Los dispositivos o el SCADA publican a un **broker MQTT**; un **consumidor** (servicio Python dedicado o Celery worker) suscribe, valida y escribe en PostgreSQL.

### Por qué

- Picos de tráfico no tumbarán la API síncrona.
- Reintentos y **dead-letter** más sencillos.
- Alineado con la arquitectura **Celery + Redis** descrita en la guía completa (aunque el repo en algunas ramas use [src/orchestrator/scheduler.py](../src/orchestrator/scheduler.py) para simulaciones).

### Cómo (flujo)

```mermaid
sequenceDiagram
  participant Dev as Sensor_o_PLC
  participant Brk as MQTT_broker
  participant Sub as Suscriptor_Python
  participant DB as PostgreSQL
  Dev->>Brk: publish tele/acueducto/nodo/J-12/presion
  Brk->>Sub: deliver
  Sub->>DB: INSERT telemetria_lecturas
```

**Temas MQTT recomendados** (convención):

`telemetria/{municipio_codigo}/{nodo_id}/{metrica}` con payload JSON `{"ts":"...","valor":32.4,"calidad":192}`.

### Consideraciones

- **QoS 1** si necesitas entrega al menos una vez; entonces la BD debe ser **idempotente** (`UNIQUE` + `ON CONFLICT`).
- **Reconexión exponencial** en el cliente.
- **Backpressure**: si la BD va lenta, acumular en cola Redis con límite y alertar.

### Verifica

- Lag medible: `now() - max(ts)` por fuente por debajo del umbral acordado (p. ej. 2× el periodo de muestreo).

### Si algo falla

- Broca de mensajes sin persistencia en broker: pérdida ante caídas; valorar persistencia en broker o buffer en edge.

---

## SECCIÓN 7 — Nivel 4 — SCADA industrial (OPC UA, Modbus, gateway)

### Qué se hace

Conectar el mundo **OPC UA / Modbus** a BlueMetrics **solo a través de un gateway**, no exponiendo el puerto OPC al DMZ sin controles.

### Por qué

Implementar un cliente OPC UA completo dentro de BlueMetrics es posible en Python (p. ej. librerías `asyncua`), pero la **complejidad operativa** (certificados, trust store, modelos de objetos del servidor OPC) suele ser mayor que usar un producto maduro (Ignition, Kepware, Node-RED con nodo OPC) ya aprobado por la planta.

### Cómo

1. El gateway OPC se suscribe a **tags** seleccionados.
2. Cada cambio o tick periódico → **HTTP POST** (Nivel 2) o **MQTT publish** (Nivel 3).
3. Mapeo `NodeId` OPC → `tag_externo` → fila en `telemetria_mapeos`.

**Calidad del tag**: OPC y muchos SCADA exponen Good/Bad/Uncertain. Reglas sugeridas:

- `Good` → insertar `valor`.
- `Uncertain` → insertar con `calidad` reducida o solo a tabla de auditoría.
- `Bad` → no insertar `valor` numérico; opcionalmente registrar evento de fallo.

### Verifica

- En laboratorio, comparar 24 h de **una** presión OPC vs **export manual** del mismo tag (debe coincidir salvo redondeo).

### Si algo falla

- Certificados OPC rechazados: revisar cadena, SAN, reloj del servidor (skew invalida TLS).
- Modbus: endianness y offset de registro incorrectos (muy común).

---

## SECCIÓN 8 — Nivel 5 — Escala, series temporales y agregados

### Qué se hace

Cuando `telemetria_lecturas` crece por encima de decenas de millones de filas o la escritura satura I/O, se introduce **TimescaleDB** (hipertabla) o **particionado nativo** por rango de `ts`, más tablas de **agregados** (`telemetria_lecturas_5m`, etc.).

### Por qué

La API de mapas y GeoJSON no necesita 10 Hz de raw; necesita **último valor** y tendencias suavizadas.

### Cómo

- **Raw** retención corta (días/semanas).
- **Agregados** (5 min, 1 h) retención larga; jobs nocturnos vía Celery o `pg_cron`.
- Consultas del dashboard leen agregados; hidráulica avanzada puede leer raw en ventana acotada.

### Verifica

- Tamaño de tabla y tiempo de `SELECT ... ORDER BY ts DESC LIMIT 1` dentro de presupuesto (p. ej. < 50 ms en nodo caliente con índice adecuado).

### Si algo falla

- Índice mal elegido → full scans; revisar `EXPLAIN ANALYZE`.

---

## SECCIÓN 9 — Integración funcional con simulación y alertas

### Qué se hace

1. **API de detalle de nodo**: extender la respuesta para incluir lectura medida más reciente (consulta LATERAL similar a la ya usada con `resultados_simulacion`).
2. **KPIs**: diferencia `presion_medida - presion_simulada` en la misma ventana temporal (requiere alinear timestamps por interpolación o ventana horaria).
3. **Alertas**: la tabla `alertas` en [sql/schema.sql](../sql/schema.sql) tiene `tipo` con `CHECK` acotado; añadir nuevos tipos implica **alterar el constraint** (p. ej. `desviacion_presion_sim_med`) o usar `descripcion` + convención hasta migrar esquema.

### Por qué

Mantiene la **trazabilidad**: lo simulado sigue viniendo de WNTR; lo medido de `telemetria_lecturas`.

### Cómo (consulta ilustrativa de comparación)

> Nota: ejemplo educativo; ajusta nombres de tablas si los cambias.

```sql
SELECT
  n.id AS nodo_id,
  rs.presion AS presion_simulada,
  rs.timestamp AS ts_simulacion,
  tl.valor AS presion_medida,
  tl.ts AS ts_medida
FROM nodos n
LEFT JOIN LATERAL (
  SELECT presion, timestamp
  FROM resultados_simulacion
  WHERE nodo_id = n.id
  ORDER BY timestamp DESC
  LIMIT 1
) rs ON true
LEFT JOIN LATERAL (
  SELECT valor, ts
  FROM telemetria_lecturas
  WHERE nodo_id = n.id AND metrica = 'presion'
  ORDER BY ts DESC
  LIMIT 1
) tl ON true
WHERE n.activo = true
LIMIT 50;
```

### Verifica

- Para un nodo instrumentado, ambas columnas no nulas y diferencia dentro de umbral ingenieril esperado.

### Si algo falla

- Comparar **instantes distintos** (simulación horaria vs telemetría cada minuto): comparar por **ventana** (p. ej. misma hora civil) o re-muestrear simulación.

---

## SECCIÓN 10 — Seguridad y operación

### Qué se hace

Definir políticas de red, identidad, auditoría y recuperación antes de producción.

### Por qué

La telemetría conecta **OT** con el servidor de gemelo; un error puede abrir lateral movement hacia planta o filtrar datos sensibles.

### Cómo (lista mínima)

| Control | Descripción |
|--------|-------------|
| Segmentación | Gateway solo en DMZ; solo hacia API/DB permitidos. |
| Autenticación | API keys rotativas o mTLS; no reutilizar passwords humanos. |
| Autorización | Rol de servicio solo `INSERT` en tablas de telemetría y `SELECT` en `nodos`/`mapeos`. |
| Integridad | TLS extremo a extremo; firmar webhooks si aplica. |
| Auditoría | Tabla `telemetria_ingesta_log` (opcional) con conteos por lote y errores. |
| Observabilidad | Métricas: lag, tasa insert, errores 4xx/5xx; alertas si el lag supera umbral. |

### Verifica

- Pentest o checklist interno OWASP ASVS adaptado a APIs B2B.
- Plan de **revocación** de clave en menos de 15 minutos.

### Si algo falla

- Incidente de credencial filtrada: rotar clave, revisar logs de acceso, invalidar tokens si compartían canal.

---

## SECCIÓN 11 — Roadmap sugerido por fases

| Fase | Objetivo | Hito de validación |
|------|----------|---------------------|
| 1 | DDL + `telemetria_mapeos` poblados + CSV histórico cargado | Consultas SQL de última lectura correctas por `nodo_id`. |
| 2 | `POST` batch + autenticación de gateway | `curl` inserta y `GET` serie devuelve puntos. |
| 3 | MQTT + worker con idempotencia | Corte/reconexión del broker sin duplicados incorrectos. |
| 4 | Gateway OPC en DMZ + políticas de calidad | Paridad 24 h vs export SCADA en tag piloto. |
| 5 | Agregados / Timescale + dashboards | Tiempos de consulta dentro de SLA con volumen real. |

---

## SECCIÓN 12 — Apéndices

### Apéndice A — JSON mínimo para `POST /telemetria/lecturas`

```json
{
  "fuente_id": 1,
  "lecturas": [
    {
      "nodo_id": "J-12",
      "metrica": "presion",
      "ts": "2026-04-22T14:00:00Z",
      "valor": 32.4,
      "calidad": 192
    },
    {
      "nodo_id": "J-12",
      "metrica": "presion",
      "ts": "2026-04-22T14:01:00Z",
      "valor": 32.1,
      "calidad": 192
    }
  ]
}
```

### Apéndice B — Checklist pre-producción

- [ ] Todos los `nodo_id` existen en `nodos` y `activo = true`.
- [ ] Relojes NTP en planta y servidor.
- [ ] Claves y certificados en vault, no en git.
- [ ] Límites de tamaño de body y rate limit en reverse proxy.
- [ ] Backups incluyen nuevas tablas de telemetría.
- [ ] Runbook: cómo pausar ingestión sin detener simulaciones.

### Apéndice C — Referencias externas (consulta oficial)

- OPC Foundation: documentación OPC UA.
- OASIS MQTT v5 / v3.1.1.
- PostgreSQL: particionado declarativo; Timescale: documentación de hipertablas.

### Apéndice D — Tablas existentes del repo citadas

| Tabla | Uso en telemetría |
|-------|-------------------|
| `nodos` | FK y clave de unión con modelo EPANET (`id`). |
| `municipios` | Multi-municipio; filtrado y permisos. |
| `resultados_simulacion` | Presión **simulada**; no sobrescribir con medidos. |
| `alertas` | Posible destino de reglas sobre brecha sim vs medido. |

---

## Nota final

Esta guía describe **qué construir** y en **qué orden**. La implementación concreta de routers FastAPI, migraciones Alembic/sql y tests queda como trabajo de desarrollo sobre el repositorio, manteniendo la convención de rutas bajo `src/api/` y el esquema en `sql/` alineado con [sql/schema.sql](../sql/schema.sql).
