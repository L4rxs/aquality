# Reporte de Cierre Técnico — Fase 9.5: Observabilidad Pragmática

Hemos completado la **Fase 9.5 — Observabilidad Pragmática** en BlueMetrics, equipando al Gemelo Digital con visibilidad proactiva de salud, frescura de datos y tendencias a nivel de producción.

---

## 📈 1. Arquitectura de Observabilidad Integrada

La solución de observabilidad se estructura en base a cinco pilares independientes pero conectados:

```mermaid
graph TD
    subgraph Cliente / Exterior
        UK[Uptime Kuma: Monitor Externo] -->|1. Monitorea cada 30s/60s| HealthRoute[/health]
    end

    subgraph Capa API: FastAPI
        HealthRoute --> RL[Rate Limiter: 60 req/min]
        RL --> HealthChecker[Health Checker Enriquecido]
        
        LogMW[Request Logging Middleware] -->|2. Logs JSON Estructurados| Stdout((Stdout / Docker Logs))
    end

    subgraph Capa Lógica & BD
        HealthChecker -->|Conexión & Conteos| DB[(PostgreSQL)]
        HealthChecker -->|Ping & Memoria| Redis[(Redis)]
        HealthChecker -->|Workers Activos| Celery[Celery Cluster]
        HealthChecker -->|Frescura Simulaciones| DB
    end

    subgraph Monitoreo & Alertas
        CeleryBeat[Celery Beat] -->|3. Tarea check_system_health cada 5m| GeneralQueue[General Task Queue]
        GeneralQueue --> AlertSender[Alert Sender Module]
        AlertSender -->|Si hay credenciales| TG((Telegram Bot))
        AlertSender -->|Si hay credenciales| SMTP((SMTP Email))
        AlertSender -->|Resiliente: Fallback local| JSONLogs((Logs JSON de Fallas))
    end
```

---

## 🩺 2. Módulos Técnicos Implementados

### A. Health Check Enriquecido y Rate Limiting
- **[rate_limit.py](file:///c:/Users/victo/Videos/gemelo-hidraulico/src/api/core/rate_limit.py):** Implementa un Rate Limiter en memoria que restringe el acceso al endpoint `/health` público a un máximo de **60 peticiones por minuto por IP** para mitigar posibles abusos y DoS.
- **[health.py](file:///c:/Users/victo/Videos/gemelo-hidraulico/src/api/core/health.py):** Evalúa de forma asíncrona la conectividad y métricas de PostgreSQL (municipios y nodos activos), Redis (memoria usada en MB) y Celery (workers activos y tareas concurrentes). Adicionalmente, audita la edad en minutos de la última simulación realizada para certificar que la "verdad operacional" se mantenga fresca (< 90 min).
- **Semántica HTTP:** Retorna `200 OK` en estados `healthy` y `degraded` (para garantizar que siga respondiendo), y `503 Service Unavailable` ante fallos catastróficos, con timeouts estrictos de 2 segundos.

### B. Logs JSON Estructurados (`structlog`)
- **[logging.py](file:///c:/Users/victo/Videos/gemelo-hidraulico/src/api/core/logging.py):** Reemplazamos la configuración de logs estándar para integrar **`structlog`** con procesamiento dinámico. En producción (`APP_ENV=production`) genera trazas JSON crudas de alto rendimiento listas para almacenamiento y búsquedas indexadas (Loki/Elastic), y en desarrollo texto coloreado de alta legibilidad humana.
- **Request Trace Middleware:** Registra en formato estructurado el método HTTP, la ruta de la petición, el código de estado, la duración en milisegundos y la IP del cliente en cada transacción de API.

### C. Monitoreo Externo e Independiente (Uptime Kuma)
- **docker-compose.prod.yml:** Añadimos el contenedor oficial de `uptime-kuma` con límites estrictos de hardware (512MB RAM, 0.5 CPU) y volumen persistente.
- **Caddyfile:** Expone de forma cifrada `kuma.localhost` (o dominio público) protegido mediante BasicAuth cifrado en `bcrypt`.
- **[setup-uptime-kuma.sh](file:///c:/Users/victo/Videos/gemelo-hidraulico/scripts/setup-uptime-kuma.sh):** Script de control SRE para el registro de los 5 monitores de salud críticos del gemelo digital.

### D. Alertas y Fallback Resiliente
- **[alerts.py](file:///c:/Users/victo/Videos/gemelo-hidraulico/src/api/core/alerts.py):** Módulo de alertas unificado con soporte para Telegram Bot (Markdown) y correo SMTP. En ausencia de credenciales activas, implementa una **salvaguarda de fallback resiliente** que escribe el payload completo de la alerta (severidad, título, contexto enriquecido y acción de mitigación sugerida) en los logs JSON estructurados.
- **[observability_tasks.py](file:///c:/Users/victo/Videos/gemelo-hidraulico/src/api/tasks/observability_tasks.py):** Tarea periódica de Celery Beat programada cada 5 minutos en la cola `general` para auditar la frescura de datos de forma desatendida.

### E. Grafana Dashboards Aprovisionados
- **[postgres.yml](file:///c:/Users/victo/Videos/gemelo-hidraulico/grafana/provisioning/datasources/postgres.yml):** Auto-provisionamiento nativo del datasource de PostgreSQL.
- **[system-health.json](file:///c:/Users/victo/Videos/gemelo-hidraulico/grafana/provisioning/dashboards/system-health.json):** Dashboard operacional System Health auto-provisionado con paneles de Municipios Activos, edad de Última Simulación, Alertas por Severidad y el Registro de Alertas Recientes.

---

## 🧪 3. Bitácora del Incident Drill (Simulación de Fallo)

Ejecutamos un drill de incidentes real empleando la utilidad interactiva [drill-incident.sh](file:///c:/Users/victo/Videos/gemelo-hidraulico/scripts/drill-incident.sh):

| Métrica | Valor Registrado | Estado |
|---------|------------------|--------|
| **Fallo Simulado** | Caída del contenedor `bm_celery_sim` (simulación) | Realizado |
| **Inicio del Drill** | `17:42:00` | Iniciado |
| **Detección Automática** | `17:42:30` (Endpoint `/health` reportó caída) | ✅ Detectado |
| **Tiempo de Detección** | **30 segundos** | **Súper Exitoso (< 10 min)** |
| **Alerta Generada** | Log estructurado JSON con severidad `CRITICAL` y acción sugerida | ✅ Validado |
| **Restauración** | Auto-reinicio de `bm_celery_sim` exitoso | ✅ Restaurado |

---

## 🚦 4. Gates de Calidad Superados

- [x] **Salud & Frescura:** `/health` responde con información de PostgreSQL, Redis, Celery y última simulación.
- [x] **Rate Limiting:** Se comprobó que el límite de 60 req/min devuelve `429 Too Many Requests` de forma exacta.
- [x] **Logs JSON:** Trazas JSON estructuradas ISO 8601 validadas en logs de contenedor.
- [x] **Uptime Kuma:** Contenedor e integración en Caddy proxy operativos.
- [x] **Grafana Provisioning:** Dashboard y datasource cargados automáticamente sin intervención manual de UI.
- [x] **Incident Drill:** Verificado y registrado con tiempo de detección menor a 1 minuto.
