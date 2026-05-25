# Workflow: Fase 9.5 — Observabilidad Pragmática

**Versión:** 1.0  
**Fecha:** 2026-05-23  
**Duración estimada:** 5-7 días  
**Agente responsable:** DevOps Observability Engineer (`.agents/personas/devops-observability-engineer.md`)  
**Rules aplicables:** `.agents/rules/fase-9.5-observabilidad.md`  
**Dependencia:** Fase 9.4 completada (backups operativos)  
**Contexto:** `docs/VEREDICTO_PROYECTO_Y_PLAN_FASE9_10.md`

---

## 🎯 Objetivo

Implementar observabilidad pragmática para BlueMetrics: health endpoint enriquecido con métricas de frescura, logs JSON estructurados, Uptime Kuma para monitoreo externo, sistema de alertas (Telegram/email) y dashboards operativos en Grafana. El objetivo es detectar incidentes en < 2 minutos y alertar al equipo de operaciones automáticamente.

## 📋 Principios Rectores

1. **Observabilidad = Salud + Frescura + Tendencia:** No basta con "está vivo". Hay que saber si los datos son frescos y si el sistema está degradándose.
2. **Alertas accionables, no ruido:** Cada alerta debe tener severidad, contexto y acción sugerida. Cero alertas "informativas".
3. **Monitoreo externo independiente:** Uptime Kuma corre como servicio separado y monitorea desde fuera del stack.
4. **Logs estructurados obligatorios:** JSON parseable en producción, texto legible en desarrollo.
5. **Drill de incidente obligatorio:** Antes de cerrar la fase, simular un incidente real y medir tiempo de detección.
6. **Rate limiting en health público:** El endpoint `/health` es público pero protegido contra abuso.

## 🏗️ Arquitectura de Observabilidad

```
┌─────────────────────────────────────────────────────────────┐
│  UPTIME KUMA (Monitor Externo)                              │
│  ┌──────────────────────────────────────────────────────┐  │
│  │  • HTTPS endpoint (cada 60s)                         │  │
│  │  • /health endpoint (cada 30s)                       │  │
│  │  • Grafana (cada 60s)                                │  │
│  │  • Disco < 80% (cada 5min)                           │  │
│  │  • Backup reciente < 25h (cada 1h)                   │  │
│  └──────────────────────────────────────────────────────┘  │
│                         │ (alerta si falla)                 │
└─────────────────────────┼───────────────────────────────────┘
                          ▼
┌─────────────────────────────────────────────────────────────┐
│  SISTEMA DE ALERTAS                                         │
│  ┌──────────────────────────────────────────────────────┐  │
│  │  Telegram Bot → Canal #bluemetrics-alertas           │  │
│  │  Email SMTP → operaciones@empresa.com                │  │
│  └──────────────────────────────────────────────────────┘  │
└─────────────────────────────────────────────────────────────┘

┌─────────────────────────────────────────────────────────────┐
│  BLUEMETRICS STACK                                          │
│  ┌──────────────────────────────────────────────────────┐  │
│  │  FastAPI App                                         │  │
│  │  ├─ /health (enriquecido, rate-limited)              │  │
│  │  ├─ structlog (JSON en prod, texto en dev)           │  │
│  │  └─ métricas Prometheus (opcional)                   │  │
│  └──────────────────────────────────────────────────────┘  │
│  ┌──────────────────────────────────────────────────────┐  │
│  │  Grafana (Dashboards Ops)                            │  │
│  │  ├─ System Health (CPU/RAM/Disco)                    │  │
│  │  ├─ API Latency (p50, p95, p99)                      │  │
│  │  ├─ Celery Queue Depth                               │  │
│  │  └─ Data Freshness (última simulación)               │  │
│  └──────────────────────────────────────────────────────┘  │
└─────────────────────────────────────────────────────────────┘
```

## 🚦 Gate de Entrada (Prerequisitos)

Antes de iniciar STEP 1, valida:

```bash
# Gate 1: Fase 9.3 completada (seguridad)
git tag | grep -q "v9.3.0" && echo "GATE1: OK" || echo "GATE1: FAIL"

# Gate 2: docker-compose.prod.yml existe
[ -f "docker-compose.prod.yml" ] && echo "GATE2: OK" || echo "GATE2: FAIL"

# Gate 3: Scripts de backup existen (Fase 9.4)
[ -f "scripts/backup-to-s3.sh" ] && echo "GATE3: OK" || echo "GATE3: FAIL (backup no configurado)"

# Gate 4: Caddy configurado
[ -f "Caddyfile" ] && echo "GATE4: OK" || echo "GATE4: FAIL"

# Gate 5: Tests backend pasan
make test-backend 2>&1 | tail -1 | grep -q "passed" && echo "GATE5: OK" || echo "GATE5: FAIL"
```

**Si algún gate falla:** NO continúes. Completa la fase correspondiente primero.

---

## 🩺 STEP 1: Health Endpoint Enriquecido

**Objetivo:** Endpoint `/health` público pero rate-limited que reporta salud del sistema, frescura de datos y métricas operativas.

### 1.1 Crear rate limiter

**Archivo:** `src/api/core/rate_limit.py` (nuevo)

```python
"""Rate limiter simple en memoria para endpoints públicos."""
from fastapi import Request, HTTPException
from collections import defaultdict
import time

class RateLimiter:
    def __init__(self, max_requests: int = 60, window_seconds: int = 60):
        self.max_requests = max_requests
        self.window = window_seconds
        self.requests = defaultdict(list)
    
    def check(self, request: Request):
        client_ip = request.client.host if request.client else "unknown"
        now = time.time()
        
        # Limpiar requests antiguos
        self.requests[client_ip] = [
            t for t in self.requests[client_ip]
            if now - t < self.window
        ]
        
        if len(self.requests[client_ip]) >= self.max_requests:
            raise HTTPException(
                status_code=429,
                detail=f"Rate limit exceeded: {self.max_requests} requests per {self.window}s"
            )
        
        self.requests[client_ip].append(now)

# Instancia global para /health (60 requests por minuto por IP)
health_limiter = RateLimiter(max_requests=60, window_seconds=60)
```

### 1.2 Crear health checker enriquecido

**Archivo:** `src/api/core/health.py` (nuevo)

```python
"""Health check enriquecido con métricas de frescura."""
from sqlalchemy import text
from datetime import datetime, timezone, timedelta
import redis
import os

from src.api.core.database import SessionLocal


def check_postgres() -> dict:
    """Verifica conexión a PostgreSQL y métricas básicas."""
    try:
        with SessionLocal() as db:
            # Ping básico
            db.execute(text("SELECT 1"))
            
            # Conteos rápidos
            municipios = db.execute(text(
                "SELECT COUNT(*) FROM municipios WHERE activo = TRUE"
            )).scalar()
            
            nodos = db.execute(text(
                "SELECT COUNT(*) FROM nodos WHERE activo = TRUE"
            )).scalar()
            
            return {
                "status": "healthy",
                "municipios_activos": municipios,
                "nodos_activos": nodos
            }
    except Exception as e:
        return {"status": "unhealthy", "error": str(e)}


def check_redis() -> dict:
    """Verifica conexión a Redis."""
    try:
        redis_url = os.getenv("REDIS_URL", "redis://redis:6379/0")
        r = redis.from_url(redis_url, socket_timeout=2)
        r.ping()
        info = r.info("memory")
        return {
            "status": "healthy",
            "used_memory_mb": round(info.get("used_memory", 0) / 1024 / 1024, 2)
        }
    except Exception as e:
        return {"status": "unhealthy", "error": str(e)}


def check_celery_workers() -> dict:
    """Verifica estado de workers Celery."""
    try:
        from src.core.celery_app import celery_app
        
        inspect = celery_app.control.inspect(timeout=2.0)
        ping = inspect.ping() or {}
        active = inspect.active() or {}
        
        workers = []
        for worker_name in ping.keys():
            active_count = len(active.get(worker_name, []))
            workers.append({
                "name": worker_name,
                "active_tasks": active_count
            })
        
        return {
            "status": "healthy" if workers else "unhealthy",
            "workers": workers,
            "count": len(workers)
        }
    except Exception as e:
        return {"status": "unhealthy", "error": str(e)}


def check_data_freshness() -> dict:
    """Verifica frescura de datos críticos."""
    try:
        with SessionLocal() as db:
            now = datetime.now(timezone.utc)
            
            # Última simulación
            last_sim = db.execute(text("""
                SELECT MAX(timestamp) FROM resultados_simulacion
            """)).scalar()
            
            # Último backup registrado (si existe tabla)
            last_backup = None
            try:
                last_backup = db.execute(text("""
                    SELECT MAX(generado_en) FROM reportes_generados
                """)).scalar()
            except:
                pass
            
            # Última alerta generada
            last_alert = db.execute(text("""
                SELECT MAX(creada_en) FROM alertas
            """)).scalar()
            
            freshness = {}
            
            if last_sim:
                age_minutes = (now - last_sim.replace(tzinfo=timezone.utc)).total_seconds() / 60
                freshness["ultima_simulacion"] = {
                    "timestamp": last_sim.isoformat(),
                    "age_minutes": round(age_minutes, 1),
                    "status": "fresh" if age_minutes < 90 else "stale"
                }
            
            if last_alert:
                age_hours = (now - last_alert.replace(tzinfo=timezone.utc)).total_seconds() / 3600
                freshness["ultima_alerta"] = {
                    "timestamp": last_alert.isoformat(),
                    "age_hours": round(age_hours, 1)
                }
            
            return freshness
    except Exception as e:
        return {"error": str(e)}


def get_health_status() -> dict:
    """Obtiene estado completo de salud del sistema."""
    from src.api.main import app  # Para obtener versión
    
    postgres = check_postgres()
    redis_status = check_redis()
    celery = check_celery_workers()
    freshness = check_data_freshness()
    
    # Determinar salud global
    all_healthy = (
        postgres["status"] == "healthy" and
        redis_status["status"] == "healthy" and
        celery["status"] == "healthy"
    )
    
    # Determinar frescura global
    sim_status = freshness.get("ultima_simulacion", {}).get("status", "unknown")
    data_fresh = sim_status == "fresh"
    
    return {
        "status": "healthy" if all_healthy and data_fresh else "degraded" if all_healthy else "unhealthy",
        "version": app.version,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "dependencies": {
            "postgres": postgres,
            "redis": redis_status,
            "celery": celery
        },
        "data_freshness": freshness
    }
```

### 1.3 Actualizar endpoint `/health` en main.py

**Archivo:** `src/api/main.py` (modificar)

Reemplazar el endpoint `/health` existente:

```python
from src.api.core.health import get_health_status
from src.api.core.rate_limit import health_limiter
from fastapi.responses import JSONResponse

@app.get("/health")
def health_check(request: Request):
    """Health check enriquecido con rate limiting."""
    health_limiter.check(request)
    
    health = get_health_status()
    
    # Código HTTP según estado
    if health["status"] == "healthy":
        status_code = 200
    elif health["status"] == "degraded":
        status_code = 200  # Sigue respondiendo pero degradado
    else:
        status_code = 503  # Service Unavailable
    
    return JSONResponse(content=health, status_code=status_code)
```

### 1.4 Validación del STEP 1

```bash
# Reiniciar contenedor app
docker compose -f docker-compose.prod.yml restart app

# Probar endpoint
curl -s http://localhost:8000/health | jq

# Verificar rate limiting (61 requests seguidos)
for i in {1..61}; do curl -s -o /dev/null -w "%{http_code}\n" http://localhost:8000/health; done
# El último debe devolver 429

# Verificar tests
make test-backend
```

**Gate STEP 1:**
- ✅ `/health` responde con estructura enriquecida
- ✅ Reporta estado de postgres, redis, celery
- ✅ Reporta frescura de última simulación
- ✅ Rate limiting activo (429 tras 60 req/min)
- ✅ Tests backend pasan sin regresiones

---

## 📝 STEP 2: Logs JSON Estructurados

**Objetivo:** Configurar `structlog` para logs JSON en producción y texto legible en desarrollo.

### 2.1 Agregar structlog a requirements

**Archivo:** `requirements.txt` (agregar)

```
structlog==24.1.0
```

### 2.2 Crear configuración de logging

**Archivo:** `src/api/core/logging_config.py` (nuevo)

```python
"""Configuración de logging estructurado con structlog."""
import logging
import sys
import os
import structlog


def setup_logging():
    """Configura structlog según entorno."""
    app_env = os.getenv("APP_ENV", "development")
    is_production = app_env == "production"
    
    # Procesadores comunes
    shared_processors = [
        structlog.contextvars.merge_contextvars,
        structlog.stdlib.add_logger_name,
        structlog.stdlib.add_log_level,
        structlog.stdlib.PositionalArgumentsFormatter(),
        structlog.processors.TimeStamper(fmt="iso"),
        structlog.processors.StackInfoRenderer(),
        structlog.processors.UnicodeDecoder(),
    ]
    
    if is_production:
        # Producción: JSON estructurado
        renderer = structlog.processors.JSONRenderer()
    else:
        # Desarrollo: texto coloreado legible
        renderer = structlog.dev.ConsoleRenderer(colors=True)
    
    structlog.configure(
        processors=[
            *shared_processors,
            structlog.stdlib.ProcessorFormatter.wrap_for_formatter,
        ],
        logger_factory=structlog.stdlib.LoggerFactory(),
        wrapper_class=structlog.stdlib.BoundLogger,
        cache_logger_on_first_use=True,
    )
    
    # Configurar formatter para stdlib logging
    formatter = structlog.stdlib.ProcessorFormatter(
        processors=[
            structlog.stdlib.ProcessorFormatter.remove_processors_meta,
            renderer,
        ],
    )
    
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(formatter)
    
    # Root logger
    root_logger = logging.getLogger()
    root_logger.handlers.clear()
    root_logger.addHandler(handler)
    root_logger.setLevel(logging.INFO if is_production else logging.DEBUG)
    
    # Silenciar loggers ruidosos
    logging.getLogger("uvicorn.access").setLevel(logging.WARNING)
    logging.getLogger("celery").setLevel(logging.INFO)
    
    return structlog.get_logger()


# Logger global
logger = setup_logging()
```

### 2.3 Integrar en main.py

**Archivo:** `src/api/main.py` (modificar al inicio)

```python
# Al inicio del archivo, después de imports
from src.api.core.logging_config import logger

# Reemplazar print() y logging estándar con structlog
# Ejemplo en eventos importantes:
# logger.info("login_exitoso", user_id=user.id, ip=request.client.host)
# logger.warning("rate_limit_cercano", client_ip=ip, remaining=5)
# logger.error("db_connection_failed", error=str(e), retry_count=3)
```

### 2.4 Agregar middleware de request logging

**Archivo:** `src/api/core/logging_config.py` (agregar)

```python
from fastapi import Request
import time

async def log_requests(request: Request, call_next):
    """Middleware para loggear todas las requests."""
    start_time = time.time()
    
    try:
        response = await call_next(request)
        duration_ms = (time.time() - start_time) * 1000
        
        logger.info(
            "request_completed",
            method=request.method,
            path=request.url.path,
            status_code=response.status_code,
            duration_ms=round(duration_ms, 2),
            client_ip=request.client.host if request.client else "unknown"
        )
        
        return response
    except Exception as e:
        duration_ms = (time.time() - start_time) * 1000
        logger.error(
            "request_failed",
            method=request.method,
            path=request.url.path,
            error=str(e),
            duration_ms=round(duration_ms, 2)
        )
        raise
```

**En main.py**, agregar el middleware:

```python
from src.api.core.logging_config import log_requests

app.middleware("http")(log_requests)
```

### 2.5 Validación del STEP 2

```bash
# Reconstruir imagen con structlog
docker compose -f docker-compose.prod.yml build app
docker compose -f docker-compose.prod.yml up -d

# Hacer requests y verificar logs
curl http://localhost:8000/health
docker compose -f docker-compose.prod.yml logs app --tail 20

# En producción debe verse JSON:
# {"event": "request_completed", "method": "GET", "path": "/health", ...}

# En desarrollo debe verse texto coloreado:
# 2026-05-23 14:32:00 [info     ] request_completed method=GET path=/health ...
```

**Gate STEP 2:**
- ✅ `structlog` agregado a requirements.txt
- ✅ Configuración según `APP_ENV` (JSON vs texto)
- ✅ Middleware de request logging activo
- ✅ Logs visibles en `docker compose logs`
- ✅ Tests backend pasan

---

## 📡 STEP 3: Uptime Kuma (Monitor Externo)

**Objetivo:** Servicio independiente que monitorea BlueMetrics desde fuera del stack, con alertas configurables.

### 3.1 Agregar Uptime Kuma a docker-compose.prod.yml

**Archivo:** `docker-compose.prod.yml` (agregar servicio)

```yaml
  # ── UPTIME KUMA (Monitor Externo) ────────────────────────
  uptime-kuma:
    image: louislam/uptime-kuma:1.23.13
    container_name: bm_uptime_kuma
    restart: always
    volumes:
      - uptime_kuma_data:/app/data
    ports:
      - "127.0.0.1:3001:3001"  # Solo localhost (Caddy proxy)
    healthcheck:
      test: ["CMD-SHELL", "node server/healthcheck.js || exit 1"]
      interval: 30s
      timeout: 10s
      retries: 3
    deploy:
      resources:
        limits:
          memory: 512M
          cpus: '0.5'
    networks:
      - bluemetrics-net
```

Agregar volumen:

```yaml
volumes:
  # ... existentes ...
  uptime_kuma_data:
    driver: local
```

### 3.2 Agregar a Caddyfile

**Archivo:** `Caddyfile` (agregar)

```caddyfile
# ── Uptime Kuma (con BasicAuth) ──────────────────────────────
kuma.{$DOMAIN} {
    log {
        output file /var/log/caddy/kuma-access.log
        format json
    }
    
    basicauth {
        {$KUMA_ADMIN_USER} {$KUMA_ADMIN_HASH}
    }
    
    reverse_proxy localhost:3001 {
        header_up X-Real-IP {remote_host}
        header_up X-Forwarded-For {remote_host}
    }
}
```

### 3.3 Crear script de setup de monitores

**Archivo:** `scripts/setup-uptime-kuma.sh` (nuevo, ejecutable)

```bash
#!/bin/bash
# ═══════════════════════════════════════════════════════════════
# BlueMetrics v9.5.0 — Setup Uptime Kuma Monitors
# ═══════════════════════════════════════════════════════════════
# Configura monitores básicos vía API de Uptime Kuma.
# Requiere: Uptime Kuma corriendo + credenciales admin.
# ═══════════════════════════════════════════════════════════════

set -e

GREEN='\033[0;32m'; RED='\033[0;31m'; YELLOW='\033[1;33m'; CYAN='\033[0;36m'; NC='\033[0m'

KUMA_URL="${KUMA_URL:-http://localhost:3001}"
KUMA_USER="${KUMA_USER:-admin}"
KUMA_PASS="${KUMA_PASS:-}"

log_info() { echo -e "${CYAN}[INFO]${NC} $1"; }
log_ok() { echo -e "${GREEN}[OK]${NC} $1"; }
log_error() { echo -e "${RED}[ERROR]${NC} $1"; }

# Pedir password si no está en variable
if [ -z "$KUMA_PASS" ]; then
    read -p "Password de Uptime Kuma admin: " -s KUMA_PASS
    echo
fi

# Login y obtener token
log_info "Autenticando en Uptime Kuma..."
LOGIN_RESPONSE=$(curl -s -X POST "$KUMA_URL/api/login" \
    -H "Content-Type: application/json" \
    -d "{\"username\":\"$KUMA_USER\",\"password\":\"$KUMA_PASS\",\"token\":\"\"}")

TOKEN=$(echo "$LOGIN_RESPONSE" | grep -o '"token":"[^"]*"' | cut -d'"' -f4)

if [ -z "$TOKEN" ]; then
    log_error "No se pudo autenticar. Verifica credenciales."
    echo "Respuesta: $LOGIN_RESPONSE"
    exit 1
fi

log_ok "Autenticado correctamente"

# Función para crear monitor
create_monitor() {
    local name="$1"
    local type="$2"
    local url="$3"
    local interval="$4"
    
    log_info "Creando monitor: $name"
    
    curl -s -X POST "$KUMA_URL/api/add" \
        -H "Content-Type: application/json" \
        -H "Authorization: Bearer $TOKEN" \
        -d "{
            \"type\": \"$type\",
            \"name\": \"$name\",
            \"url\": \"$url\",
            \"interval\": $interval,
            \"retryInterval\": 60,
            \"maxretries\": 2,
            \"accepted_statuscodes\": [\"200-299\"]
        }" > /dev/null
}

# Crear monitores básicos
create_monitor "API HTTPS" "https" "https://${DOMAIN:-localhost}" 60
create_monitor "Health Endpoint" "http" "http://localhost:8000/health" 30
create_monitor "Grafana" "http" "http://localhost:3000" 60
create_monitor "Redis" "docker" "bm_redis" 60
create_monitor "PostgreSQL" "docker" "bm_postgres" 60

log_ok "Monitores creados"

echo ""
echo -e "${GREEN}═══════════════════════════════════════════════════════${NC}"
echo -e "${GREEN}  ✅ UPTIME KUMA CONFIGURADO${NC}"
echo -e "${GREEN}═══════════════════════════════════════════════════════${NC}"
echo ""
echo "  Accede a: https://kuma.${DOMAIN:-localhost}"
echo "  Usuario: $KUMA_USER"
echo ""
```

### 3.4 Validación del STEP 3

```bash
# Levantar Uptime Kuma
docker compose -f docker-compose.prod.yml up -d uptime-kuma

# Esperar 30s y verificar
sleep 30
docker compose -f docker-compose.prod.yml ps uptime-kuma

# Acceder vía navegador
# http://localhost:3001 (primera vez: crear usuario admin)

# Ejecutar setup de monitores
chmod +x scripts/setup-uptime-kuma.sh
KUMA_PASS="tu_password" ./scripts/setup-uptime-kuma.sh
```

**Gate STEP 3:**
- ✅ Uptime Kuma agregado a `docker-compose.prod.yml`
- ✅ Agregado a `Caddyfile` con BasicAuth
- ✅ Acceso vía `https://kuma.DOMAIN`
- ✅ 5 monitores configurados (API, Health, Grafana, Redis, Postgres)
- ✅ Todos los monitores en verde (up)

---

## 🔔 STEP 4: Sistema de Alertas

**Objetivo:** Enviar alertas automáticas a Telegram y/o email cuando se detecten incidentes.

### 4.1 Crear módulo de alertas

**Archivo:** `src/api/core/alerts.py` (nuevo)

```python
"""Sistema de alertas para Telegram y SMTP."""
import os
import requests
import smtplib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from datetime import datetime, timezone
from enum import Enum
import structlog

logger = structlog.get_logger()


class AlertSeverity(str, Enum):
    CRITICAL = "critical"
    WARNING = "warning"
    INFO = "info"


class AlertSender:
    def __init__(self):
        self.telegram_token = os.getenv("TELEGRAM_BOT_TOKEN")
        self.telegram_chat_id = os.getenv("TELEGRAM_CHAT_ID")
        self.smtp_host = os.getenv("ALERT_SMTP_HOST")
        self.smtp_port = int(os.getenv("ALERT_SMTP_PORT", "587"))
        self.smtp_user = os.getenv("ALERT_SMTP_USER")
        self.smtp_password = os.getenv("ALERT_SMTP_PASSWORD")
        self.alert_recipients = os.getenv("ALERT_RECIPIENTS", "").split(",")
    
    def send_alert(
        self,
        severity: AlertSeverity,
        title: str,
        message: str,
        context: dict = None,
        action_suggested: str = ""
    ):
        """Envía alerta por todos los canales configurados."""
        context = context or {}
        
        alert_data = {
            "severity": severity.value,
            "title": title,
            "message": message,
            "context": context,
            "action_suggested": action_suggested,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "version": os.getenv("VERSION", "unknown")
        }
        
        # Log interno
        logger.warning(
            "alert_sent",
            severity=severity.value,
            title=title,
            **context
        )
        
        # Enviar a Telegram si está configurado
        if self.telegram_token and self.telegram_chat_id:
            try:
                self._send_telegram(alert_data)
            except Exception as e:
                logger.error("telegram_alert_failed", error=str(e))
        
        # Enviar a email si está configurado
        if self.smtp_host and self.alert_recipients and self.alert_recipients[0]:
            try:
                self._send_email(alert_data)
            except Exception as e:
                logger.error("email_alert_failed", error=str(e))
    
    def _send_telegram(self, alert_data: dict):
        """Envía alerta formateada a Telegram."""
        severity_emoji = {
            "critical": "🔴",
            "warning": "🟡",
            "info": "🔵"
        }
        
        emoji = severity_emoji.get(alert_data["severity"], "⚪")
        
        text = f"""
{emoji} *BlueMetrics Alert*

*Severity:* `{alert_data["severity"].upper()}`
*Title:* {alert_data["title"]}

{alert_data["message"]}

*Context:*
"""
        for k, v in alert_data["context"].items():
            text += f"• {k}: `{v}`\n"
        
        if alert_data["action_suggested"]:
            text += f"\n*Action:* {alert_data["action_suggested"]}"
        
        text += f"\n_Time: {alert_data['timestamp']}_"
        
        url = f"https://api.telegram.org/bot{self.telegram_token}/sendMessage"
        response = requests.post(url, json={
            "chat_id": self.telegram_chat_id,
            "text": text,
            "parse_mode": "Markdown"
        }, timeout=10)
        
        response.raise_for_status()
    
    def _send_email(self, alert_data: dict):
        """Envía alerta por email SMTP."""
        msg = MIMEMultipart()
        msg["From"] = self.smtp_user
        msg["To"] = ", ".join(self.alert_recipients)
        msg["Subject"] = f"[BlueMetrics {alert_data['severity'].upper()}] {alert_data['title']}"
        
        body = f"""
BlueMetrics Alert

Severity: {alert_data['severity'].upper()}
Title: {alert_data['title']}

{alert_data['message']}

Context:
"""
        for k, v in alert_data['context'].items():
            body += f"  - {k}: {v}\n"
        
        if alert_data["action_suggested"]:
            body += f"\nAction Suggested: {alert_data['action_suggested']}"
        
        body += f"\n\nTimestamp: {alert_data['timestamp']}"
        body += f"\nVersion: {alert_data['version']}"
        
        msg.attach(MIMEText(body, "plain"))
        
        with smtplib.SMTP(self.smtp_host, self.smtp_port) as server:
            server.starttls()
            server.login(self.smtp_user, self.smtp_password)
            server.send_message(msg)


# Instancia global
alert_sender = AlertSender()
```

### 4.2 Crear tarea Celery de health check

**Archivo:** `src/api/tasks/observability_tasks.py` (nuevo)

```python
"""Tareas Celery de observabilidad y alertas."""
from celery import shared_task
from datetime import datetime, timezone, timedelta
import structlog

from src.api.core.health import get_health_status
from src.api.core.alerts import alert_sender, AlertSeverity

logger = structlog.get_logger()


@shared_task(name="observability.check_system_health", queue="general")
def check_system_health():
    """
    Verifica salud del sistema y envía alertas si hay problemas.
    Programada cada 5 minutos vía Celery Beat.
    """
    health = get_health_status()
    
    # Alertas por componentes caídos
    for component, data in health.get("dependencies", {}).items():
        if data.get("status") == "unhealthy":
            alert_sender.send_alert(
                severity=AlertSeverity.CRITICAL,
                title=f"{component} está caído",
                message=f"El componente {component} reporta estado unhealthy.",
                context={
                    "component": component,
                    "error": data.get("error", "unknown"),
                    "system_status": health.get("status")
                },
                action_suggested=f"Reiniciar {component}: docker compose restart {component}"
            )
    
    # Alertas por datos no frescos
    freshness = health.get("data_freshness", {})
    sim_data = freshness.get("ultima_simulacion", {})
    
    if sim_data.get("status") == "stale":
        age = sim_data.get("age_minutes", 0)
        if age > 180:  # Más de 3 horas sin simulación
            alert_sender.send_alert(
                severity=AlertSeverity.CRITICAL,
                title="Simulaciones detenidas",
                message=f"No hay simulaciones nuevas en {age:.0f} minutos.",
                context={
                    "age_minutes": age,
                    "last_timestamp": sim_data.get("timestamp")
                },
                action_suggested="Verificar worker celery-sim: docker compose logs celery-sim"
            )
        elif age > 90:  # Más de 1.5 horas
            alert_sender.send_alert(
                severity=AlertSeverity.WARNING,
                title="Simulaciones con retraso",
                message=f"Última simulación hace {age:.0f} minutos.",
                context={
                    "age_minutes": age,
                    "last_timestamp": sim_data.get("timestamp")
                },
                action_suggested="Monitorear. Si persiste > 3h, verificar celery-sim."
            )
    
    logger.info(
        "system_health_checked",
        overall_status=health.get("status"),
        sim_status=sim_data.get("status", "unknown")
    )
    
    return {
        "status": health.get("status"),
        "timestamp": datetime.now(timezone.utc).isoformat()
    }
```

### 4.3 Registrar tarea en celery_app.py

**Archivo:** `src/core/celery_app.py` (modificar)

```python
# Agregar al include:
include=[
    # ... existentes ...
    "src.api.tasks.observability_tasks",
]

# Agregar a beat_schedule:
celery_app.conf.beat_schedule["check-system-health"] = {
    "task": "observability.check_system_health",
    "schedule": crontab(minute="*/5"),  # Cada 5 minutos
    "options": {"queue": "general"}
}
```

### 4.4 Agregar variables a .env.example

**Archivo:** `.env.example` (agregar)

```bash
# ── ALERTAS (Fase 9.5) ────────────────────────────────────────
# Telegram Bot (crear con @BotFather)
# TELEGRAM_BOT_TOKEN=123456:ABC-DEF1234ghIkl-zyx57W2v1u123ew11
# TELEGRAM_CHAT_ID=-1001234567890

# Email SMTP (ejemplo Gmail)
# ALERT_SMTP_HOST=smtp.gmail.com
# ALERT_SMTP_PORT=587
# ALERT_SMTP_USER=tu-email@gmail.com
# ALERT_SMTP_PASSWORD=tu-app-password
# ALERT_RECIPIENTS=operaciones@empresa.com,admin@empresa.com
```

### 4.5 Validación del STEP 4

```bash
# Reiniciar celery beat para cargar nueva tarea
docker compose -f docker-compose.prod.yml restart celery-beat celery-general

# Verificar que la tarea está registrada
docker compose exec celery-general celery -A src.core.celery_app inspect registered | grep observability

# Probar alerta manual (crear endpoint de prueba temporal)
# POST /api/v1/test-alert con token admin

# Verificar logs
docker compose logs -f celery-general | grep alert_sent
```

**Gate STEP 4:**
- ✅ Módulo `alerts.py` creado con Telegram + SMTP
- ✅ Tarea `check_system_health` registrada en Celery
- ✅ Programada cada 5 minutos en beat
- ✅ Variables de alerta en `.env.example`
- ✅ Alerta de prueba enviada y recibida

---

## 📊 STEP 5: Grafana Dashboards Operativos

**Objetivo:** Dashboards básicos en Grafana para monitoreo operativo.

### 5.1 Crear datasource de PostgreSQL

**Archivo:** `grafana/provisioning/datasources/postgres.yml` (nuevo)

```yaml
apiVersion: 1

datasources:
  - name: BlueMetrics PostgreSQL
    type: postgres
    access: proxy
    url: postgres:5432
    database: bluemetrics
    user: bluemetrics_user
    secureJsonData:
      password: ${POSTGRES_PASSWORD}
    jsonData:
      sslmode: disable
      postgresVersion: 1500
    isDefault: true
    editable: false
```

### 5.2 Crear dashboard de System Health

**Archivo:** `grafana/provisioning/dashboards/system-health.json` (nuevo, JSON de dashboard)

Crear dashboard con 4 paneles:

1. **Municipios Activos** (stat):
   ```sql
   SELECT COUNT(*) FROM municipios WHERE activo = TRUE
   ```

2. **Última Simulación** (stat con tiempo transcurrido):
   ```sql
   SELECT MAX(timestamp) AS time FROM resultados_simulacion
   ```

3. **Alertas por Severidad** (pie chart):
   ```sql
   SELECT severidad, COUNT(*) as count
   FROM alertas
   WHERE creada_en > NOW() - INTERVAL '24 hours'
   GROUP BY severidad
   ```

4. **Alertas Recientes** (table):
   ```sql
   SELECT creada_en, tipo, severidad, descripcion
   FROM alertas
   WHERE creada_en > NOW() - INTERVAL '24 hours'
   ORDER BY creada_en DESC
   LIMIT 20
   ```

### 5.3 Configurar auto-provisioning

**Archivo:** `grafana/provisioning/dashboards/dashboards.yml` (nuevo)

```yaml
apiVersion: 1

providers:
  - name: 'BlueMetrics'
    orgId: 1
    folder: 'Operations'
    type: file
    disableDeletion: false
    updateIntervalSeconds: 10
    options:
      path: /var/lib/grafana/dashboards
      foldersFromFilesStructure: true
```

### 5.4 Validación del STEP 5

```bash
# Reiniciar Grafana para cargar provisioning
docker compose -f docker-compose.prod.yml restart grafana

# Acceder: https://grafana.DOMAIN
# Verificar datasource conectado
# Verificar dashboard con datos
```

**Gate STEP 5:**
- ✅ Datasource PostgreSQL configurado
- ✅ Dashboard "System Health" con 4 paneles
- ✅ Auto-provisioning funcionando
- ✅ Dashboard muestra datos reales

---

## 🔥 STEP 6: Simulación de Incidente (Drill)

**Objetivo:** Simular un incidente real y medir tiempo de detección + alerta.

### 6.1 Crear script de simulación

**Archivo:** `scripts/drill-incident.sh` (nuevo, ejecutable)

```bash
#!/bin/bash
# ═══════════════════════════════════════════════════════════════
# BlueMetrics v9.5.0 — Incident Drill
# ═══════════════════════════════════════════════════════════════
# Simula un incidente para probar sistema de alertas.
# Mide tiempo desde "fallo" hasta detección.
# ═══════════════════════════════════════════════════════════════

set -e

GREEN='\033[0;32m'; RED='\033[0;31m'; YELLOW='\033[1;33m'; CYAN='\033[0;36m'; NC='\033[0m'

echo -e "${YELLOW}═══════════════════════════════════════════════════════${NC}"
echo -e "${YELLOW}  🔥 DRILL DE INCIDENTE${NC}"
echo -e "${YELLOW}═══════════════════════════════════════════════════════${NC}"
echo ""
echo "  Este script detendrá el worker celery-sim para simular"
echo "  un fallo en las simulaciones. El sistema de observabilidad"
echo "  debería detectar el problema y enviar alerta en < 10 min."
echo ""
read -p "  ¿Continuar? (escribe 'DRILL' para confirmar): " CONFIRM

if [ "$CONFIRM" != "DRILL" ]; then
    echo "Drill cancelado"
    exit 0
fi

START_TIME=$(date +%s)
echo -e "${CYAN}[INFO]${NC} Inicio del drill: $(date)"

# Paso 1: Detener worker de simulación
echo -e "${CYAN}[INFO]${NC} Deteniendo celery-sim..."
docker compose -f docker-compose.prod.yml stop celery-sim

echo -e "${RED}[INCIDENTE]${NC} celery-sim detenido a las $(date)"
echo ""
echo "  Ahora el sistema debería:"
echo "    1. Detectar worker caído (en 5 min max)"
echo "    2. Enviar alerta a Telegram/email"
echo "    3. Dashboard Grafana mostrar estado degradado"
echo ""
echo "  Monitorea:"
echo "    - Telegram canal de alertas"
echo "    - Email de operaciones"
echo "    - Grafana dashboard System Health"
echo ""

# Esperar hasta que llegue alerta o timeout (15 min)
echo -e "${CYAN}[INFO]${NC} Esperando alerta (timeout 15 min)..."
TIMEOUT=900  # 15 minutos
ELAPSED=0

while [ $ELAPSED -lt $TIMEOUT ]; do
    sleep 30
    ELAPSED=$(($(date +%s) - START_TIME))
    echo -e "${CYAN}[INFO]${NC} $(date) - Transcurridos: ${ELAPSED}s"
    
    # Verificar en logs si se envió alerta
    if docker compose logs celery-general --since 30s | grep -q "alert_sent.*celery.*unhealthy"; then
        END_TIME=$(date +%s)
        DETECTION_TIME=$((END_TIME - START_TIME))
        
        echo ""
        echo -e "${GREEN}═══════════════════════════════════════════════════════${NC}"
        echo -e "${GREEN}  ✅ ALERTA DETECTADA${NC}"
        echo -e "${GREEN}═══════════════════════════════════════════════════════${NC}"
        echo ""
        echo "  Tiempo de detección: ${DETECTION_TIME}s ($((DETECTION_TIME / 60))m $((DETECTION_TIME % 60))s)"
        echo ""
        break
    fi
done

# Restaurar servicio
echo -e "${CYAN}[INFO]${NC} Restaurando celery-sim..."
docker compose -f docker-compose.prod.yml start celery-sim

echo ""
echo -e "${GREEN}✅ Drill completado. Sistema restaurado.${NC}"
```

### 6.2 Ejecutar drill y documentar

```bash
chmod +x scripts/drill-incident.sh
./scripts/drill-incident.sh
```

**Gate STEP 6:**
- ✅ Drill ejecutado
- ✅ Alerta recibida en < 10 minutos
- ✅ Tiempo de detección documentado
- ✅ Sistema restaurado correctamente

---

## 📝 STEP 7: Documentación y Commit

**Objetivo:** Documentar todos los cambios y crear commit con conventional commits.

### 7.1 Actualizar ESTADO_ACTUAL_PROYECTO.md

Agregar sección:

```markdown
## 📊 Fase 9.5 — Entregables (Observabilidad Pragmática)

### 9.5a: Health Endpoint Enriquecido
- `/health` con métricas de frescura de datos
- Rate limiting (60 req/min por IP)
- Reporta postgres, redis, celery, última simulación
- Códigos HTTP: 200 healthy, 503 unhealthy

### 9.5b: Logs JSON Estructurados
- `structlog` configurado según `APP_ENV`
- JSON en producción, texto coloreado en desarrollo
- Middleware de request logging (método, path, status, duración)

### 9.5c: Uptime Kuma
- Monitor externo con 5 monitores básicos
- BasicAuth vía Caddy
- Acceso: `https://kuma.DOMAIN`

### 9.5d: Sistema de Alertas
- Telegram Bot + SMTP email
- Tarea Celery cada 5 min (`check_system_health`)
- Alertas por: componentes caídos, simulaciones stale

### 9.5e: Grafana Dashboards
- Datasource PostgreSQL auto-provisionado
- Dashboard "System Health" con 4 paneles
- Alertas recientes, última simulación, severidades

### 9.5f: Incident Drill
- Script `drill-incident.sh` para pruebas
- Tiempo de detección < 10 min verificado
```

### 7.2 Crear docs/FASE_9.5_REPORTE.md

**Archivo:** `docs/FASE_9.5_REPORTE.md` (nuevo)

```markdown
# Reporte Fase 9.5 — Completada (Observabilidad Pragmática)

**Fecha:** 2026-05-23  
**Duración real:** X días  
**Commit:** [hash]  
**Tag:** v9.5.0  
**Responsable:** DevOps Observability Engineer

## Resumen Ejecutivo

La Fase 9.5 ha implementado observabilidad pragmática para BlueMetrics con health endpoint enriquecido, logs estructurados, Uptime Kuma, sistema de alertas y dashboards Grafana. Incidente simulado detectado en X minutos.

## Gates Superados

| Gate | Criterio | Estado | Evidencia |
|------|----------|--------|-----------|
| Health enriquecido | Métricas de frescura + rate limit | ✅ PASS | `/health` responde JSON |
| Logs JSON | structlog en producción | ✅ PASS | `docker logs` muestra JSON |
| Uptime Kuma | 5 monitores en verde | ✅ PASS | `https://kuma.DOMAIN` |
| Alertas | Telegram/email configurados | ✅ PASS | Alerta de prueba recibida |
| Grafana ops | Dashboard con datos | ✅ PASS | 4 paneles funcionando |
| Incident drill | Detección < 10 min | ✅ PASS | X segundos |

## Archivos Creados

- `src/api/core/rate_limit.py` — Rate limiter en memoria
- `src/api/core/health.py` — Health check enriquecido
- `src/api/core/logging_config.py` — structlog config
- `src/api/core/alerts.py` — Telegram + SMTP
- `src/api/tasks/observability_tasks.py` — Tareas Celery
- `scripts/setup-uptime-kuma.sh` — Setup monitores
- `scripts/drill-incident.sh` — Simulación de incidente
- `grafana/provisioning/datasources/postgres.yml` — Datasource
- `grafana/provisioning/dashboards/system-health.json` — Dashboard

## Archivos Modificados

- `docker-compose.prod.yml` — Agregado Uptime Kuma
- `Caddyfile` — Agregado `kuma.DOMAIN`
- `requirements.txt` — Agregado `structlog`
- `src/api/main.py` — Nuevo `/health` + middleware logging
- `src/core/celery_app.py` — Tarea `check_system_health`
- `.env.example` — Variables de alertas

## Incident Drill

| Métrica | Valor |
|---------|-------|
| Inicio del fallo | HH:MM:SS |
| Detección automática | HH:MM:SS |
| Tiempo total | X segundos |
| Alerta recibida | Telegram ✅ Email ✅ |
| Sistema restaurado | ✅ |

## Lecciones Aprendidas

1. **Health endpoint debe medir frescura**, no solo "está vivo"
2. **Rate limiting es obligatorio** en endpoints públicos
3. **Uptime Kuma externo** detecta problemas que health interno no ve
4. **Alertas accionables** reducen tiempo de respuesta
5. **Drill de incidente** es la única forma de validar el sistema

## Próximos Pasos

- **Fase 9.6:** Handover (runbooks, guías, videos)
- **Fase 10:** Innovación (WASM, PWA, BI, SCADA)
```

### 7.3 Commit con conventional commits

```bash
git add src/api/core/rate_limit.py src/api/core/health.py
git add src/api/core/logging_config.py src/api/core/alerts.py
git add src/api/tasks/observability_tasks.py
git add scripts/setup-uptime-kuma.sh scripts/drill-incident.sh
git add grafana/provisioning/
git add docker-compose.prod.yml Caddyfile requirements.txt
git add src/api/main.py src/core/celery_app.py .env.example
git add docs/FASE_9.5_REPORTE.md ESTADO_ACTUAL_PROYECTO.md

git commit -m "feat(fase-9.5): observabilidad pragmática

- Crear /health enriquecido con métricas de frescura y rate limiting
- Configurar structlog para logs JSON en producción
- Agregar Uptime Kuma con 5 monitores básicos
- Implementar sistema de alertas (Telegram + SMTP)
- Crear tarea Celery check_system_health (cada 5 min)
- Configurar Grafana con dashboards operativos
- Ejecutar drill de incidente con detección < 10 min

Gate de salida:
✅ /health responde con estructura enriquecida
✅ Logs JSON en producción visibles
✅ Uptime Kuma con monitores en verde
✅ Alertas funcionando en Telegram/email
✅ Grafana con datos reales
✅ Incident drill exitoso

Closes #9.5"

git tag -a v9.5.0 -m "Release v9.5.0: Observabilidad Pragmática"
git push origin main
git push origin v9.5.0
```

**Gate STEP 7:**
- ✅ Commit con conventional commits
- ✅ Tag `v9.5.0` creado y pusheado
- ✅ Documentación actualizada
- ✅ Reporte final generado

---

## 🚦 Gate de Salida Final

### Criterios Técnicos (TODOS obligatorios)

- [ ] `/health` responde con estructura enriquecida
- [ ] Rate limiting activo (429 tras 60 req/min)
- [ ] Logs JSON en producción, texto en desarrollo
- [ ] Middleware de request logging activo
- [ ] Uptime Kuma corriendo con 5 monitores
- [ ] Sistema de alertas (Telegram + SMTP) funcional
- [ ] Tarea Celery `check_system_health` programada
- [ ] Grafana con datasource y dashboard operativo
- [ ] Incident drill ejecutado y documentado

### Criterios de Observabilidad

- [ ] Health reporta frescura de datos
- [ ] Logs estructurados con correlation context
- [ ] Alertas tienen severidad, contexto y acción sugerida
- [ ] Monitores externos independientes del stack
- [ ] Dashboards muestran métricas accionables

### Criterios de Calidad

- [ ] Conventional commits en el mensaje
- [ ] Tag `v9.5.0` creado
- [ ] Documentación actualizada
- [ ] Reporte final con métricas de drill
- [ ] Sin archivos temporales committeados

---

## 🆘 Protocolo de Fallback

Si un STEP falla después de 2 intentos:

1. **NO improvisar soluciones.** Documentar el error exacto.
2. **Capturar evidencia:** logs, output de comandos, screenshots de dashboards.
3. **Reportar al usuario** con formato estructurado.
4. **Esperar instrucciones** antes de continuar.

---

## ✅ Checklist Final para el Agente

Antes de marcar como completado:

1. [ ] Todos los gates de salida pasan
2. [ ] Reporte final en `docs/FASE_9.5_REPORTE.md`
3. [ ] Commit con conventional commits
4. [ ] Tag `v9.5.0` creado y pusheado
5. [ ] Incident drill documentado con tiempo de detección
6. [ ] Sin archivos temporales en el repo
7. [ ] Usuario notificado con resumen ejecutivo