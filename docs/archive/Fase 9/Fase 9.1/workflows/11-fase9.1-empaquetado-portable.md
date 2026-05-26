# Workflow: Fase 9.1 — Empaquetado Portable Real

**Versión:** 1.0  
**Fecha:** 2026-05-23  
**Duración estimada:** 5-7 días  
**Agente responsable:** DevOps Packaging Engineer (`.agents/personas/devops-packaging-engineer.md`)  
**Rules aplicables:** `.agents/rules/fase-9.1-empaquetado.md`  
**Dependencia:** Fase 9.0 completada (tag `v9.0.0`)  
**Contexto:** `docs/VEREDICTO_PROYECTO_Y_PLAN_FASE9_10.md`, `BlueMetrics_Guia_Construccion_v2.0.docx`

---

## 🎯 Objetivo

Convertir BlueMetrics v9.0.0 en un **producto instalable** en servidor Ubuntu 22.04 virgen con un solo comando, sin bind mounts del repositorio, con imágenes Docker versionadas, migraciones idempotentes y scripts de instalación/desinstalación/diagnóstico robustos.

## 📋 Principios Rectores

1. **Servidor virgen como estándar.** Todo debe funcionar en Ubuntu 22.04 LTS recién instalado, sin dependencias preexistentes.
2. **Idempotencia absoluta.** Los scripts pueden ejecutarse múltiples veces sin efectos colaterales ni errores.
3. **Cero bind mounts del repo.** Las imágenes Docker contienen el código, no se monta desde el host.
4. **Seguridad por defecto.** Passwords generados aleatoriamente, sin defaults peligrosos, HTTPS ready.
5. **Diagnóstico integrado.** `doctor.sh` valida cada componente post-instalación con gates binarios.
6. **Modelo de despliegue confirmado:** 1 servidor = 1 cliente (ESP), sin multi-tenancy lógico.

## 📦 Modelo de Despliegue

```
┌─────────────────────────────────────────────────────────────┐
│  Servidor Ubuntu 22.04 LTS (físico o virtual)              │
│                                                              │
│  ┌────────────────────────────────────────────────────────┐ │
│  │  BlueMetrics v9.0.0 (Docker Compose)                   │ │
│  │  ┌──────────┐ ┌──────────┐ ┌──────────┐ ┌──────────┐ │ │
│  │  │ Postgres │ │  Redis   │ │   API    │ │ Celery×3 │ │ │
│  │  │ +PostGIS │ │  Broker  │ │ FastAPI  │ │ Workers  │ │ │
│  │  └──────────┘ └──────────┘ └──────────┘ └──────────┘ │ │
│  │  ┌──────────┐ ┌──────────┐                            │ │
│  │  │ Grafana  │ │ Nginx    │                            │ │
│  │  │ Ops+BI   │ │ Frontend │                            │ │
│  │  └──────────┘ └──────────┘                            │ │
│  └────────────────────────────────────────────────────────┘ │
│                                                              │
│  Datos persistentes: /var/lib/bluemetrics/                  │
│  Modelos EPANET: /opt/bluemetrics/epanet/                   │
│  Backups: /var/backups/bluemetrics/                         │
│  Logs: /var/log/bluemetrics/                                │
└─────────────────────────────────────────────────────────────┘
```

## 🚦 Gate de Entrada (Prerequisitos)

Antes de iniciar STEP 1, valida que Fase 9.0 está completada:

```bash
# Gate 1: Tag v9.0.0 existe
git tag | grep -q "v9.0.0" && echo "GATE1: OK" || echo "GATE1: FAIL (Fase 9.0 no completada)"

# Gate 2: Smoke test pasa
make smoke 2>&1 | tail -3 | grep -q "12 passed" && echo "GATE2: OK" || echo "GATE2: FAIL"

# Gate 3: Tests backend pasan
make test-backend 2>&1 | tail -1 | grep -q "passed" && echo "GATE3: OK" || echo "GATE3: FAIL"

# Gate 4: Frontend build existe
[ -d "frontend/bluemetrics-web/dist" ] && echo "GATE4: OK" || echo "GATE4: FAIL"
```

**Si algún gate falla:** NO continúes. Completa Fase 9.0 primero.

---

## 🐳 STEP 1: Crear docker-compose.prod.yml

**Objetivo:** Archivo de orquestación para producción sin bind mounts del repo, con imágenes versionadas y límites de recursos.

### 1.1 Crear docker-compose.prod.yml

**Archivo:** `docker-compose.prod.yml` (nuevo en raíz)

```yaml
# ═══════════════════════════════════════════════════════════════
# BlueMetrics v9.0.0 — Docker Compose Producción
# ═══════════════════════════════════════════════════════════════
# Uso: docker compose -f docker-compose.prod.yml up -d
# NO usar para desarrollo (usa docker-compose.yml normal)
# ═══════════════════════════════════════════════════════════════

version: '3.9'

x-common-env: &common-env
  DATABASE_URL: postgresql://${POSTGRES_USER}:${POSTGRES_PASSWORD}@postgres:5432/${POSTGRES_DB}
  REDIS_URL: redis://redis:6379/0
  SECRET_KEY: ${SECRET_KEY}
  JWT_ALGORITHM: HS256
  JWT_EXPIRY_HOURS: 24
  APP_ENV: production
  TZ: America/Bogota
  MUNICIPIOS: ${MUNICIPIOS:-cerete}
  INP_DIR: /app/epanet/modelos
  INP_BACKUP_DIR: /app/epanet/calibrados
  CALIBRATION_TMP_DIR: /app/tmp

services:
  # ── POSTGRESQL + POSTGIS ────────────────────────────────────
  postgres:
    image: postgis/postgis:15-3.3
    container_name: bm_postgres
    restart: always
    environment:
      POSTGRES_DB: ${POSTGRES_DB}
      POSTGRES_USER: ${POSTGRES_USER}
      POSTGRES_PASSWORD: ${POSTGRES_PASSWORD}
    volumes:
      - postgres_data:/var/lib/postgresql/data
    ports:
      - "127.0.0.1:5432:5432"  # Solo localhost
    healthcheck:
      test: ["CMD-SHELL", "pg_isready -U ${POSTGRES_USER} -d ${POSTGRES_DB}"]
      interval: 10s
      timeout: 5s
      retries: 5
      start_period: 30s
    deploy:
      resources:
        limits:
          memory: 2G
          cpus: '2.0'
        reservations:
          memory: 512M
    networks:
      - bluemetrics-net

  # ── REDIS BROKER ────────────────────────────────────────────
  redis:
    image: redis:7-alpine
    container_name: bm_redis
    restart: always
    command: redis-server --appendonly yes --maxmemory 256mb --maxmemory-policy allkeys-lru
    volumes:
      - redis_data:/data
    ports:
      - "127.0.0.1:6379:6379"  # Solo localhost
    healthcheck:
      test: ["CMD", "redis-cli", "ping"]
      interval: 10s
      timeout: 5s
      retries: 5
    deploy:
      resources:
        limits:
          memory: 512M
          cpus: '0.5'
    networks:
      - bluemetrics-net

  # ── FASTAPI BACKEND ─────────────────────────────────────────
  app:
    build:
      context: .
      dockerfile: Dockerfile.prod
    image: bluemetrics/api:${VERSION:-9.0.0}
    container_name: bm_app
    restart: always
    environment:
      <<: *common-env
    volumes:
      - epanet_modelos:/app/epanet/modelos
      - epanet_calibrados:/app/epanet/calibrados
      - calibration_tmp:/app/tmp
      - reportes_pdf:/app/reportes
    ports:
      - "127.0.0.1:8000:8000"  # Solo localhost (Caddy proxy)
    depends_on:
      postgres:
        condition: service_healthy
      redis:
        condition: service_healthy
    healthcheck:
      test: ["CMD", "python", "-c", "import urllib.request; urllib.request.urlopen('http://localhost:8000/health')"]
      interval: 30s
      timeout: 10s
      retries: 3
      start_period: 40s
    deploy:
      resources:
        limits:
          memory: 2G
          cpus: '2.0'
        reservations:
          memory: 512M
    networks:
      - bluemetrics-net

  # ── CELERY WORKER GENERAL ──────────────────────────────────
  celery-general:
    image: bluemetrics/api:${VERSION:-9.0.0}
    container_name: bm_celery_general
    restart: always
    command: >
      celery -A src.core.celery_app worker
      --queues=general,alertas,reportes,balance
      --concurrency=4
      --loglevel=info
      --without-heartbeat
    environment:
      <<: *common-env
    volumes:
      - epanet_modelos:/app/epanet/modelos
      - epanet_calibrados:/app/epanet/calibrados
      - calibration_tmp:/app/tmp
      - reportes_pdf:/app/reportes
      - mlflow_artifacts:/app/mlflow/artifacts
    depends_on:
      postgres:
        condition: service_healthy
      redis:
        condition: service_healthy
    deploy:
      resources:
        limits:
          memory: 2G
          cpus: '2.0'
    networks:
      - bluemetrics-net

  # ── CELERY WORKER SIMULACIÓN (WNTR thread-safe) ────────────
  celery-sim:
    image: bluemetrics/api:${VERSION:-9.0.0}
    container_name: bm_celery_sim
    restart: always
    command: >
      celery -A src.core.celery_app worker
      --queues=simulacion,calibracion,escenarios
      --concurrency=1
      --loglevel=info
      --without-heartbeat
    environment:
      <<: *common-env
    volumes:
      - epanet_modelos:/app/epanet/modelos
      - epanet_calibrados:/app/epanet/calibrados
      - calibration_tmp:/app/tmp
    depends_on:
      postgres:
        condition: service_healthy
      redis:
        condition: service_healthy
    deploy:
      resources:
        limits:
          memory: 4G
          cpus: '2.0'
        reservations:
          memory: 1G
    networks:
      - bluemetrics-net

  # ── CELERY BEAT (Scheduler) ─────────────────────────────────
  celery-beat:
    image: bluemetrics/api:${VERSION:-9.0.0}
    container_name: bm_celery_beat
    restart: always
    command: >
      celery -A src.core.celery_app beat
      --loglevel=info
      --schedule=/tmp/celerybeat-schedule
    environment:
      <<: *common-env
    volumes:
      - celery_beat_data:/tmp
    depends_on:
      - celery-general
      - celery-sim
    deploy:
      resources:
        limits:
          memory: 256M
          cpus: '0.25'
    networks:
      - bluemetrics-net

  # ── GRAFANA (Dashboards Operativos) ─────────────────────────
  grafana:
    image: grafana/grafana:10.2.0
    container_name: bm_grafana
    restart: always
    user: "472:472"
    environment:
      GF_SECURITY_ADMIN_USER: ${GRAFANA_ADMIN_USER:-admin}
      GF_SECURITY_ADMIN_PASSWORD: ${GRAFANA_ADMIN_PASSWORD}
      GF_SERVER_ROOT_URL: ${GRAFANA_ROOT_URL:-http://localhost:3000}
      GF_INSTALL_PLUGINS: grafana-clock-panel,grafana-simple-json-datasource
    volumes:
      - grafana_data:/var/lib/grafana
    ports:
      - "127.0.0.1:3000:3000"  # Solo localhost (Caddy proxy)
    depends_on:
      postgres:
        condition: service_healthy
    healthcheck:
      test: ["CMD-SHELL", "wget -qO- http://localhost:3000/api/health || exit 1"]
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

volumes:
  postgres_data:
    driver: local
  redis_data:
    driver: local
  epanet_modelos:
    driver: local
  epanet_calibrados:
    driver: local
  calibration_tmp:
    driver: local
  reportes_pdf:
    driver: local
  mlflow_artifacts:
    driver: local
  celery_beat_data:
    driver: local
  grafana_data:
    driver: local

networks:
  bluemetrics-net:
    driver: bridge
```

### 1.2 Validación del STEP 1

```bash
# Validar sintaxis YAML
docker compose -f docker-compose.prod.yml config --quiet && echo "✅ YAML válido"

# Verificar que NO hay bind mounts del repo
grep -E "^\s+-\s+\./" docker-compose.prod.yml && echo "❌ FAIL: bind mounts encontrados" || echo "✅ Sin bind mounts"

# Verificar límites de recursos
grep -c "limits:" docker-compose.prod.yml | grep -q "7" && echo "✅ 7 servicios con límites" || echo "⚠️  Revisar límites"
```

**Gate STEP 1:**
- ✅ YAML válido sin errores
- ✅ 0 bind mounts del repo (`.:/app` prohibido)
- ✅ 7 servicios con límites de recursos
- ✅ Todos los puertos en `127.0.0.1` (no expuestos públicamente)
- ✅ Healthchecks en postgres, redis, app, grafana

---

## 🏗️ STEP 2: Crear Dockerfile de Producción

**Objetivo:** Imagen Docker optimizada, multi-stage, sin dependencias de desarrollo, usuario no-root.

### 2.1 Crear Dockerfile.prod

**Archivo:** `Dockerfile.prod` (nuevo en raíz)

```dockerfile
# ═══════════════════════════════════════════════════════════════
# BlueMetrics v9.0.0 — Dockerfile Producción
# ═══════════════════════════════════════════════════════════════
# Multi-stage build para imagen optimizada
# Sin --reload, sin herramientas de desarrollo, usuario no-root
# ═══════════════════════════════════════════════════════════════

# ── STAGE 1: Builder (compilación de dependencias) ────────────
FROM python:3.11-slim as builder

WORKDIR /build

# Paquetes de sistema para compilar dependencias Python
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    libgomp1 \
    libgdal-dev \
    gdal-bin \
    libproj-dev \
    proj-data \
    proj-bin \
    libgeos-dev \
    && rm -rf /var/lib/apt/lists/*

# Copiar requirements primero (layer caching)
COPY requirements.txt .

# Instalar dependencias en directorio aislado
RUN pip install --no-cache-dir --prefix=/install -r requirements.txt

# ── STAGE 2: Frontend Builder ─────────────────────────────────
FROM node:20-alpine as frontend-builder

WORKDIR /frontend-build

# Copiar package files primero (layer caching)
COPY frontend/bluemetrics-web/package*.json ./

# Instalar dependencias frontend
RUN npm ci --no-audit --no-fund

# Copiar código fuente frontend
COPY frontend/bluemetrics-web/ ./

# Build de producción
RUN npm run build

# ── STAGE 3: Runtime (imagen final) ──────────────────────────
FROM python:3.11-slim as runtime

LABEL maintainer="BlueMetrics <dev@bluemetrics.co>"
LABEL version="9.0.0"
LABEL description="BlueMetrics - Gemelo Digital Hidráulico"

WORKDIR /app

# Paquetes de runtime mínimos (sin build-essential)
RUN apt-get update && apt-get install -y --no-install-recommends \
    libgomp1 \
    libgdal32 \
    gdal-bin \
    libproj25 \
    proj-data \
    libgeos-c1v5 \
    curl \
    && rm -rf /var/lib/apt/lists/* \
    && groupadd -r appuser \
    && useradd -r -g appuser -d /app -s /sbin/nologin appuser

# Copiar dependencias Python desde builder
COPY --from=builder /install /usr/local

# Copiar código backend
COPY src/ ./src/
COPY sql/ ./sql/
COPY requirements.txt .

# Copiar frontend build desde frontend-builder
COPY --from=frontend-builder /frontend-build/dist ./frontend/dist

# Crear directorios de datos persistentes
RUN mkdir -p \
    /app/epanet/modelos \
    /app/epanet/calibrados \
    /app/tmp \
    /app/reportes \
    /app/mlflow/artifacts \
    /app/logs \
    && chown -R appuser:appuser /app

# Cambiar a usuario no-root
USER appuser

# Variables de entorno por defecto
ENV PYTHONPATH=/app/src \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    APP_ENV=production

# Exponer puerto API
EXPOSE 8000

# Healthcheck
HEALTHCHECK --interval=30s --timeout=10s --start-period=40s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8000/health')" || exit 1

# Comando de inicio (SIN --reload en producción)
CMD ["uvicorn", "src.api.main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "4"]
```

### 2.2 Actualizar .dockerignore

**Archivo:** `.dockerignore` (modificar si existe, crear si no)

```
# Git
.git
.gitignore

# Python
__pycache__
*.pyc
*.pyo
*.pyd
.Python
*.so
*.egg
*.egg-info
dist
build
.eggs
.venv
venv
ENV
env

# Tests
tests/
.pytest_cache
.coverage
htmlcov

# IDE
.vscode
.idea
*.swp
*.swo
*~

# Docker
docker-compose*.yml
Dockerfile*
.dockerignore

# Documentación
*.md
docs/
.agents/

# Logs y temporales
*.log
*.sql.backup
temp.*
*.bak

# Frontend (se construye en stage separado)
frontend/bluemetrics-web/node_modules
frontend/bluemetrics-web/.vite

# Secrets
.env
.env.local
.env.*.local

# OS
.DS_Store
Thumbs.db

# Artefactos pesados del repo
backup.sql
pre_demo_v8.sql
*.inp.backup
```

### 2.3 Validación del STEP 2

```bash
# Construir imagen de producción
docker build -f Dockerfile.prod -t bluemetrics/api:9.0.0 .

# Verificar tamaño de imagen (debe ser < 1.5GB)
docker images bluemetrics/api:9.0.0 --format "{{.Size}}"

# Verificar que corre como usuario no-root
docker run --rm bluemetrics/api:9.0.0 whoami
# Esperado: appuser

# Verificar que NO tiene --reload
docker run --rm bluemetrics/api:9.0.0 cat /proc/1/cmdline | tr '\0' ' '
# NO debe contener: --reload
```

**Gate STEP 2:**
- ✅ Imagen construye sin errores
- ✅ Tamaño < 1.5GB (optimización multi-stage)
- ✅ Corre como usuario `appuser` (no root)
- ✅ CMD sin `--reload`
- ✅ Healthcheck definido
- ✅ Frontend build incluido en imagen

---

## 🔐 STEP 3: Crear .env.example Productivo con Validador

**Objetivo:** Plantilla de configuración con comentarios claros, sin defaults peligrosos, y script validador.

### 3.1 Crear .env.example

**Archivo:** `.env.example` (nuevo o reemplazar existente)

```bash
# ═══════════════════════════════════════════════════════════════
# BlueMetrics v9.0.0 — Configuración de Producción
# ═══════════════════════════════════════════════════════════════
# Copia este archivo a .env y completa TODOS los valores
# NUNCA commitees el archivo .env real (contiene secretos)
# ═══════════════════════════════════════════════════════════════

# ── IDENTIDAD DEL SISTEMA ─────────────────────────────────────
VERSION=9.0.0
APP_ENV=production
TZ=America/Bogota

# ── BASE DE DATOS POSTGRESQL ──────────────────────────────────
# Genera passwords seguros con: openssl rand -base64 32
POSTGRES_DB=bluemetrics
POSTGRES_USER=bluemetrics_user
POSTGRES_PASSWORD=GENERAR_CON_OPENSSL_RAND_BASE64_32

# ── SEGURIDAD API ─────────────────────────────────────────────
# CRÍTICO: Genera con: openssl rand -hex 32
SECRET_KEY=GENERAR_CON_OPENSSL_RAND_HEX_32
JWT_ALGORITHM=HS256
JWT_EXPIRY_HOURS=24

# ── REDIS BROKER ──────────────────────────────────────────────
REDIS_URL=redis://redis:6379/0

# ── MUNICIPIOS ACTIVOS ────────────────────────────────────────
# Lista separada por comas de códigos de municipio
# Ejemplo: cerete,cienaga_de_oro,sahagun,san_carlos
MUNICIPIOS=cerete

# ── RUTAS EPANET ──────────────────────────────────────────────
INP_DIR=/app/epanet/modelos
INP_BACKUP_DIR=/app/epanet/calibrados
CALIBRATION_TMP_DIR=/app/tmp

# ── GRAFANA ───────────────────────────────────────────────────
# Usuario admin inicial de Grafana
GRAFANA_ADMIN_USER=admin
# Password admin inicial (cambiar en primer login)
GRAFANA_ADMIN_PASSWORD=GENERAR_CON_OPENSSL_RAND_BASE64_32
# URL pública de Grafana (activar cuando tengas dominio)
# GRAFANA_ROOT_URL=https://grafana.tuempresa.com

# ── EMAIL PARA ALERTAS (Opcional) ─────────────────────────────
# SMTP_HOST=smtp.gmail.com
# SMTP_PORT=587
# SMTP_USER=tu-email@gmail.com
# SMTP_PASSWORD=tu-app-password-gmail
# ALERT_RECIPIENTS=operaciones@tuempresa.com

# ── DOMINIO Y HTTPS (Fase 9.3) ────────────────────────────────
# Descomenta cuando configures Caddy con Let's Encrypt
# DOMAIN=bluemetrics.tuempresa.com
# CORS_ORIGINS=https://bluemetrics.tuempresa.com
```

### 3.2 Crear validador de .env

**Archivo:** `scripts/validate-env.sh` (nuevo, ejecutable)

```bash
#!/bin/bash
# ═══════════════════════════════════════════════════════════════
# Validador de .env — BlueMetrics v9.0.0
# ═══════════════════════════════════════════════════════════════
# Valida que todas las variables obligatorias estén configuradas
# y que no contengan valores por defecto inseguros.
# ═══════════════════════════════════════════════════════════════

set -e

GREEN='\033[0;32m'
RED='\033[0;31m'
YELLOW='\033[1;33m'
NC='\033[0m'

ENV_FILE="${1:-.env}"
ERRORS=0
WARNINGS=0

echo "═══════════════════════════════════════════════════════"
echo "  BlueMetrics — Validador de .env"
echo "═══════════════════════════════════════════════════════"
echo ""

# Verificar que el archivo existe
if [ ! -f "$ENV_FILE" ]; then
    echo -e "${RED}❌ ERROR: Archivo $ENV_FILE no encontrado${NC}"
    echo "   Copia .env.example a .env y configura las variables"
    exit 1
fi

# Cargar variables
set -a
source "$ENV_FILE"
set +a

# ── Funciones de validación ──────────────────────────────────

check_required() {
    local var_name="$1"
    local var_value="${!var_name}"
    
    if [ -z "$var_value" ]; then
        echo -e "  ${RED}✗${NC} $var_name: NO CONFIGURADA"
        ((ERRORS++))
        return 1
    fi
    
    # Verificar que no sea un valor placeholder
    if [[ "$var_value" == *"GENERAR_CON"* ]] || [[ "$var_value" == *"CAMBIAR"* ]] || [[ "$var_value" == *"changeme"* ]]; then
        echo -e "  ${RED}✗${NC} $var_name: Valor por defecto inseguro"
        ((ERRORS++))
        return 1
    fi
    
    echo -e "  ${GREEN}✓${NC} $var_name: Configurada"
    return 0
}

check_optional() {
    local var_name="$1"
    local var_value="${!var_name}"
    
    if [ -z "$var_value" ]; then
        echo -e "  ${YELLOW}○${NC} $var_name: No configurada (opcional)"
        ((WARNINGS++))
    else
        echo -e "  ${GREEN}✓${NC} $var_name: Configurada"
    fi
}

check_length() {
    local var_name="$1"
    local min_length="$2"
    local var_value="${!var_name}"
    
    if [ ${#var_value} -lt "$min_length" ]; then
        echo -e "  ${RED}✗${NC} $var_name: Muy corta (mínimo $min_length caracteres)"
        ((ERRORS++))
        return 1
    fi
    
    return 0
}

# ── Validaciones ─────────────────────────────────────────────

echo "📋 Variables obligatorias:"
check_required "VERSION"
check_required "APP_ENV"
check_required "POSTGRES_DB"
check_required "POSTGRES_USER"
check_required "POSTGRES_PASSWORD"
check_required "SECRET_KEY"
check_required "GRAFANA_ADMIN_PASSWORD"
check_required "MUNICIPIOS"

echo ""
echo "🔒 Validación de seguridad:"
check_length "POSTGRES_PASSWORD" 16
check_length "SECRET_KEY" 32
check_length "GRAFANA_ADMIN_PASSWORD" 12

echo ""
echo "⚙️  Variables opcionales:"
check_optional "SMTP_HOST"
check_optional "SMTP_USER"
check_optional "ALERT_RECIPIENTS"
check_optional "DOMAIN"
check_optional "CORS_ORIGINS"

echo ""
echo "═══════════════════════════════════════════════════════"

if [ $ERRORS -gt 0 ]; then
    echo -e "${RED}❌ VALIDACIÓN FALLIDA: $ERRORS errores encontrados${NC}"
    echo ""
    echo "Para generar valores seguros, ejecuta:"
    echo "  openssl rand -base64 32  # Para passwords"
    echo "  openssl rand -hex 32     # Para SECRET_KEY"
    exit 1
else
    echo -e "${GREEN}✅ VALIDACIÓN EXITOSA${NC}"
    [ $WARNINGS -gt 0 ] && echo -e "${YELLOW}   ($WARNINGS variables opcionales sin configurar)${NC}"
    exit 0
fi
```

### 3.3 Hacer ejecutable y validar

```bash
chmod +x scripts/validate-env.sh

# Crear .env de prueba
cp .env.example .env.test

# Validar (debe fallar por valores placeholder)
./scripts/validate-env.sh .env.test
# Esperado: FAIL con errores de valores por defecto

# Limpiar
rm .env.test
```

**Gate STEP 3:**
- ✅ `.env.example` creado sin valores hardcodeados
- ✅ `scripts/validate-env.sh` ejecutable
- ✅ Validador detecta valores placeholder inseguros
- ✅ Validador verifica longitud mínima de passwords
- ✅ Validador distingue variables obligatorias vs opcionales

---

## 🗄️ STEP 4: Crear Scripts de Migración y Seed Idempotentes

**Objetivo:** Scripts SQL y Python que inicializan la base de datos de forma idempotente (pueden ejecutarse múltiples veces sin errores).

### 4.1 Crear script de migraciones

**Archivo:** `scripts/run-migrations.sh` (nuevo, ejecutable)

```bash
#!/bin/bash
# ═══════════════════════════════════════════════════════════════
# Migraciones Idempotentes — BlueMetrics v9.0.0
# ═══════════════════════════════════════════════════════════════
# Ejecuta todas las migraciones SQL en orden.
# Cada migración usa IF NOT EXISTS para ser idempotente.
# ═══════════════════════════════════════════════════════════════

set -e

GREEN='\033[0;32m'
RED='\033[0;31m'
YELLOW='\033[1;33m'
NC='\033[0m'

CONTAINER="${POSTGRES_CONTAINER:-bm_postgres}"
DB_USER="${POSTGRES_USER:-bmuser}"
DB_NAME="${POSTGRES_DB:-bluemetrics}"

echo "═══════════════════════════════════════════════════════"
echo "  BlueMetrics — Migraciones SQL"
echo "═══════════════════════════════════════════════════════"
echo ""

# Verificar que el contenedor está corriendo
if ! docker ps --format '{{.Names}}' | grep -q "^${CONTAINER}$"; then
    echo -e "${RED}❌ ERROR: Contenedor $CONTAINER no está corriendo${NC}"
    echo "   Ejecuta primero: docker compose -f docker-compose.prod.yml up -d postgres"
    exit 1
fi

# Esperar a que PostgreSQL esté listo
echo "⏳ Esperando a que PostgreSQL esté listo..."
for i in {1..30}; do
    if docker exec "$CONTAINER" pg_isready -U "$DB_USER" -d "$DB_NAME" &>/dev/null; then
        echo -e "${GREEN}✓${NC} PostgreSQL listo"
        break
    fi
    if [ $i -eq 30 ]; then
        echo -e "${RED}❌ Timeout: PostgreSQL no respondió en 30 segundos${NC}"
        exit 1
    fi
    sleep 1
done

# Lista de migraciones en orden
MIGRATIONS=(
    "sql/schema.sql"
    "sql/003_calibracion_tables.sql"
    "sql/004_escenarios_tables.sql"
    "sql/007_ia_stubs_tables.sql"
    "sql/008_telemetria.sql"
)

SUCCESS=0
FAILED=0

for migration in "${MIGRATIONS[@]}"; do
    printf "  %-40s " "$(basename $migration)"
    
    if [ ! -f "$migration" ]; then
        echo -e "${YELLOW}○${NC} No existe (omitida)"
        continue
    fi
    
    if docker exec -i "$CONTAINER" psql -U "$DB_USER" -d "$DB_NAME" < "$migration" &>/dev/null; then
        echo -e "${GREEN}✓${NC} OK"
        ((SUCCESS++))
    else
        echo -e "${RED}✗${NC} FALLÓ"
        ((FAILED++))
    fi
done

echo ""
echo "═══════════════════════════════════════════════════════"

if [ $FAILED -eq 0 ]; then
    echo -e "${GREEN}✅ Migraciones completadas: $SUCCESS exitosas${NC}"
    exit 0
else
    echo -e "${RED}❌ Migraciones con errores: $SUCCESS OK, $FAILED fallidas${NC}"
    exit 1
fi
```

### 4.2 Crear script de seed inicial

**Archivo:** `scripts/seed-initial.sh` (nuevo, ejecutable)

```bash
#!/bin/bash
# ═══════════════════════════════════════════════════════════════
# Seed Inicial — BlueMetrics v9.0.0
# ═══════════════════════════════════════════════════════════════
# Crea usuario admin y datos de referencia de forma idempotente.
# El password del admin se genera aleatoriamente y se muestra
# UNA SOLA VEZ al final del script.
# ═══════════════════════════════════════════════════════════════

set -e

GREEN='\033[0;32m'
RED='\033[0;31m'
YELLOW='\033[1;33m'
CYAN='\033[0;36m'
NC='\033[0m'

CONTAINER="${APP_CONTAINER:-bm_app}"
POSTGRES_CONTAINER="${POSTGRES_CONTAINER:-bm_postgres}"
DB_USER="${POSTGRES_USER:-bmuser}"
DB_NAME="${POSTGRES_DB:-bluemetrics}"

echo "═══════════════════════════════════════════════════════"
echo "  BlueMetrics — Seed Inicial"
echo "═══════════════════════════════════════════════════════"
echo ""

# Verificar contenedores
if ! docker ps --format '{{.Names}}' | grep -q "^${CONTAINER}$"; then
    echo -e "${RED}❌ ERROR: Contenedor $CONTAINER no está corriendo${NC}"
    exit 1
fi

if ! docker ps --format '{{.Names}}' | grep -q "^${POSTGRES_CONTAINER}$"; then
    echo -e "${RED}❌ ERROR: Contenedor $POSTGRES_CONTAINER no está corriendo${NC}"
    exit 1
fi

# ── 1. Seed de datos de referencia ──────────────────────────
echo "📦 Insertando datos de referencia..."

SEED_SQL="
-- Configuración de calidad por municipio
INSERT INTO configuracion_calidad
  (municipio_id, cloro_dosis_entrada, cloro_min_admisible,
   cloro_max_admisible, edad_agua_max_horas, constante_decaimiento)
SELECT id, 1.0, 0.2, 2.0, 72, 0.5 FROM municipios
ON CONFLICT (municipio_id) DO NOTHING;

-- Plantillas de reportes
INSERT INTO plantillas_reportes (nombre, tipo, formato, activa) VALUES
  ('Reporte Semanal Operacional', 'semanal', 'pdf', TRUE),
  ('Reporte Mensual SSPD', 'mensual', 'pdf', TRUE)
ON CONFLICT DO NOTHING;

-- Sector hidráulico central por municipio
INSERT INTO sectores_hidraulicos (municipio_id, nombre, activo)
SELECT id, nombre || ' - Sector Central', TRUE FROM municipios
ON CONFLICT DO NOTHING;
"

if echo "$SEED_SQL" | docker exec -i "$POSTGRES_CONTAINER" psql -U "$DB_USER" -d "$DB_NAME" &>/dev/null; then
    echo -e "  ${GREEN}✓${NC} Datos de referencia insertados"
else
    echo -e "  ${RED}✗${NC} Error insertando datos de referencia"
    exit 1
fi

# ── 2. Verificar si el usuario admin ya existe ───────────────
echo ""
echo "👤 Verificando usuario admin..."

ADMIN_EXISTS=$(docker exec -i "$POSTGRES_CONTAINER" psql -U "$DB_USER" -d "$DB_NAME" -tAc \
    "SELECT COUNT(*) FROM usuarios WHERE username = 'admin';")

if [ "$ADMIN_EXISTS" -gt 0 ]; then
    echo -e "  ${YELLOW}○${NC} Usuario 'admin' ya existe (omitido)"
    echo ""
    echo "═══════════════════════════════════════════════════════"
    echo -e "${GREEN}✅ Seed completado${NC}"
    exit 0
fi

# ── 3. Generar password aleatorio para admin ─────────────────
ADMIN_PASSWORD=$(openssl rand -base64 16 | tr -d "=+/" | cut -c1-16)

echo "🔐 Creando usuario admin con password temporal..."

# ── 4. Crear usuario admin vía script Python ─────────────────
SEED_PYTHON="
import sys
sys.path.insert(0, '/app/src')
from api.core.database import SessionLocal
from api.core.security import hash_password
from sqlalchemy import text

with SessionLocal() as db:
    rol_admin = db.execute(
        text(\"SELECT id FROM roles WHERE nombre = 'admin'\")
    ).scalar()
    
    if not rol_admin:
        print('ERROR: Rol admin no encontrado. Ejecuta migraciones primero.')
        sys.exit(1)
    
    db.execute(text('''
        INSERT INTO usuarios
        (rol_id, username, email, nombre_completo, hashed_password, activo)
        VALUES (:rol_id, :user, :email, :nombre, :pwd, TRUE)
        ON CONFLICT (username) DO NOTHING
    '''), {
        'rol_id': rol_admin,
        'user': 'admin',
        'email': 'admin@bluemetrics.local',
        'nombre': 'Administrador BlueMetrics',
        'pwd': hash_password('${ADMIN_PASSWORD}'),
    })
    db.commit()
    print('OK: Usuario admin creado')
"

if docker exec "$CONTAINER" python -c "$SEED_PYTHON" &>/dev/null; then
    echo -e "  ${GREEN}✓${NC} Usuario admin creado"
else
    echo -e "  ${RED}✗${NC} Error creando usuario admin"
    exit 1
fi

# ── 5. Mostrar credenciales ──────────────────────────────────
echo ""
echo "═══════════════════════════════════════════════════════"
echo -e "${GREEN}✅ SEED COMPLETADO EXITOSAMENTE${NC}"
echo "═══════════════════════════════════════════════════════"
echo ""
echo -e "${CYAN}🔐 CREDENCIALES DE ACCESO (GUARDAR EN LUGAR SEGURO):${NC}"
echo ""
echo "  Usuario:  admin"
echo "  Password: ${ADMIN_PASSWORD}"
echo ""
echo -e "${YELLOW}⚠️  IMPORTANTE:${NC}"
echo "  • Cambia esta contraseña en el primer login"
echo "  • Guarda estas credenciales en un gestor de contraseñas"
echo "  • Este password NO se mostrará nuevamente"
echo ""
echo "═══════════════════════════════════════════════════════"
```

### 4.3 Hacer scripts ejecutables y validar

```bash
chmod +x scripts/run-migrations.sh scripts/seed-initial.sh

# Validar sintaxis bash
bash -n scripts/run-migrations.sh && echo "✅ run-migrations.sh sintaxis OK"
bash -n scripts/seed-initial.sh && echo "✅ seed-initial.sh sintaxis OK"
```

**Gate STEP 4:**
- ✅ `scripts/run-migrations.sh` ejecutable y sintaxis válida
- ✅ `scripts/seed-initial.sh` ejecutable y sintaxis válida
- ✅ Migraciones usan `IF NOT EXISTS` (idempotentes)
- ✅ Seed genera password aleatorio (no hardcodeado)
- ✅ Seed muestra password UNA SOLA VEZ
- ✅ Seed verifica si admin ya existe (idempotente)

---

## 🚀 STEP 5: Crear install.sh (Instalador One-Click)

**Objetivo:** Script que instala BlueMetrics completo en servidor Ubuntu 22.04 virgen con un solo comando.

### 5.1 Crear install.sh

**Archivo:** `install.sh` (nuevo en raíz, ejecutable)

```bash
#!/bin/bash
# ═══════════════════════════════════════════════════════════════
# BlueMetrics v9.0.0 — Instalador One-Click
# ═══════════════════════════════════════════════════════════════
# Instala BlueMetrics en servidor Ubuntu 22.04 LTS virgen.
# 
# Uso:
#   chmod +x install.sh
#   sudo ./install.sh
#
# O desde URL (futuro):
#   curl -sSL https://install.bluemetrics.co | sudo bash
# ═══════════════════════════════════════════════════════════════

set -e

# ── Colores y utilidades ─────────────────────────────────────
GREEN='\033[0;32m'
RED='\033[0;31m'
YELLOW='\033[1;33m'
CYAN='\033[0;36m'
BLUE='\033[0;34m'
NC='\033[0m'

INSTALL_DIR="/opt/bluemetrics"
DATA_DIR="/var/lib/bluemetrics"
BACKUP_DIR="/var/backups/bluemetrics"
LOG_DIR="/var/log/bluemetrics"
BM_USER="bluemetrics"
VERSION="9.0.0"

log_info() { echo -e "${BLUE}[INFO]${NC} $1"; }
log_ok() { echo -e "${GREEN}[OK]${NC} $1"; }
log_warn() { echo -e "${YELLOW}[WARN]${NC} $1"; }
log_error() { echo -e "${RED}[ERROR]${NC} $1"; }

banner() {
    echo ""
    echo -e "${CYAN}═══════════════════════════════════════════════════════${NC}"
    echo -e "${CYAN}  BlueMetrics v${VERSION} — Instalador${NC}"
    echo -e "${CYAN}  Gemelo Digital Hidráulico para Utilities de Agua${NC}"
    echo -e "${CYAN}═══════════════════════════════════════════════════════${NC}"
    echo ""
}

# ── Validaciones iniciales ───────────────────────────────────

check_root() {
    if [ "$EUID" -ne 0 ]; then
        log_error "Este script debe ejecutarse como root (usa sudo)"
        exit 1
    fi
}

check_os() {
    if [ ! -f /etc/os-release ]; then
        log_error "No se puede detectar el sistema operativo"
        exit 1
    fi
    
    source /etc/os-release
    
    if [ "$ID" != "ubuntu" ]; then
        log_error "Solo Ubuntu es soportado. Detectado: $ID"
        exit 1
    fi
    
    if [[ "$VERSION_ID" != "22.04"* ]] && [[ "$VERSION_ID" != "24.04"* ]]; then
        log_warn "Ubuntu $VERSION_ID detectado. Recomendado: 22.04 LTS"
        read -p "¿Continuar de todos modos? (s/N) " -n 1 -r
        echo
        [[ $REPLY =~ ^[Ss]$ ]] || exit 1
    fi
    
    log_ok "Sistema operativo: $PRETTY_NAME"
}

check_resources() {
    log_info "Verificando recursos del sistema..."
    
    # RAM
    TOTAL_RAM_MB=$(free -m | awk '/^Mem:/{print $2}')
    if [ "$TOTAL_RAM_MB" -lt 8000 ]; then
        log_warn "RAM: ${TOTAL_RAM_MB}MB (recomendado: 8GB+)"
    else
        log_ok "RAM: ${TOTAL_RAM_MB}MB"
    fi
    
    # CPU
    CPU_CORES=$(nproc)
    if [ "$CPU_CORES" -lt 4 ]; then
        log_warn "CPU: ${CPU_CORES} cores (recomendado: 4+)"
    else
        log_ok "CPU: ${CPU_CORES} cores"
    fi
    
    # Disco
    AVAILABLE_GB=$(df -BG / | tail -1 | awk '{print $4}' | sed 's/G//')
    if [ "$AVAILABLE_GB" -lt 20 ]; then
        log_error "Disponible: ${AVAILABLE_GB}GB (mínimo: 20GB)"
        exit 1
    else
        log_ok "Disco disponible: ${AVAILABLE_GB}GB"
    fi
}

check_existing_installation() {
    if [ -d "$INSTALL_DIR" ] || docker ps -a --format '{{.Names}}' | grep -q "^bm_"; then
        log_warn "Instalación previa detectada"
        echo ""
        echo "Opciones:"
        echo "  1) Cancelar instalación"
        echo "  2) Desinstalar y reinstalar (PIERDE DATOS)"
        echo "  3) Actualizar instalación existente (conserva datos)"
        echo ""
        read -p "Selecciona opción (1/2/3): " -n 1 -r
        echo
        
        case $REPLY in
            1)
                log_info "Instalación cancelada"
                exit 0
                ;;
            2)
                log_warn "Desinstalando versión previa..."
                if [ -f "$INSTALL_DIR/uninstall.sh" ]; then
                    bash "$INSTALL_DIR/uninstall.sh" --force
                else
                    # Desinstalación manual
                    docker compose -f "$INSTALL_DIR/docker-compose.prod.yml" down -v --remove-orphans 2>/dev/null || true
                    rm -rf "$INSTALL_DIR"
                fi
                ;;
            3)
                log_info "Modo actualización (conserva datos)"
                UPDATE_MODE=true
                ;;
            *)
                log_error "Opción inválida"
                exit 1
                ;;
        esac
    fi
}

# ── Instalación de dependencias ──────────────────────────────

install_docker() {
    if command -v docker &>/dev/null; then
        log_ok "Docker ya instalado: $(docker --version)"
        return
    fi
    
    log_info "Instalando Docker..."
    
    # Actualizar paquetes
    apt-get update -qq
    
    # Instalar prerequisitos
    apt-get install -y -qq \
        ca-certificates \
        curl \
        gnupg \
        lsb-release
    
    # Agregar GPG key de Docker
    install -m 0755 -d /etc/apt/keyrings
    curl -fsSL https://download.docker.com/linux/ubuntu/gpg | \
        gpg --dearmor -o /etc/apt/keyrings/docker.gpg
    chmod a+r /etc/apt/keyrings/docker.gpg
    
    # Agregar repositorio
    echo \
      "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.gpg] \
      https://download.docker.com/linux/ubuntu \
      $(lsb_release -cs) stable" | \
      tee /etc/apt/sources.list.d/docker.list > /dev/null
    
    # Instalar Docker
    apt-get update -qq
    apt-get install -y -qq \
        docker-ce \
        docker-ce-cli \
        containerd.io \
        docker-buildx-plugin \
        docker-compose-plugin
    
    # Iniciar servicio
    systemctl enable docker
    systemctl start docker
    
    log_ok "Docker instalado: $(docker --version)"
    log_ok "Docker Compose: $(docker compose version)"
}

install_utilities() {
    log_info "Instalando utilidades..."
    
    apt-get install -y -qq \
        git \
        curl \
        wget \
        jq \
        openssl \
        htop \
        net-tools \
        ufw
    
    log_ok "Utilidades instaladas"
}

# ── Configuración del sistema ────────────────────────────────

create_user() {
    if id "$BM_USER" &>/dev/null; then
        log_ok "Usuario $BM_USER ya existe"
    else
        log_info "Creando usuario $BM_USER..."
        useradd -r -m -s /bin/bash "$BM_USER"
        usermod -aG docker "$BM_USER"
        log_ok "Usuario $BM_USER creado y agregado al grupo docker"
    fi
}

create_directories() {
    log_info "Creando directorios..."
    
    mkdir -p "$INSTALL_DIR"
    mkdir -p "$DATA_DIR"
    mkdir -p "$BACKUP_DIR"
    mkdir -p "$LOG_DIR"
    
    chown -R "$BM_USER":"$BM_USER" "$INSTALL_DIR"
    chown -R "$BM_USER":"$BM_USER" "$DATA_DIR"
    chown -R "$BM_USER":"$BM_USER" "$BACKUP_DIR"
    chown -R "$BM_USER":"$BM_USER" "$LOG_DIR"
    
    log_ok "Directorios creados"
}

# ── Despliegue de BlueMetrics ────────────────────────────────

deploy_bluemetrics() {
    log_info "Desplegando BlueMetrics v${VERSION}..."
    
    cd "$INSTALL_DIR"
    
    # Copiar archivos de instalación
    # En producción real, esto vendría de GHCR o un release tarball
    # Para ahora, asumimos que el instalador se ejecuta desde el repo clonado
    
    if [ ! -f "docker-compose.prod.yml" ]; then
        log_error "docker-compose.prod.yml no encontrado en $INSTALL_DIR"
        log_info "Copia los archivos del repositorio a $INSTALL_DIR primero"
        exit 1
    fi
    
    # Generar .env si no existe
    if [ ! -f ".env" ]; then
        log_info "Generando archivo .env..."
        cp .env.example .env
        
        # Generar valores seguros
        POSTGRES_PASSWORD=$(openssl rand -base64 32)
        SECRET_KEY=$(openssl rand -hex 32)
        GRAFANA_PASSWORD=$(openssl rand -base64 24)
        
        # Reemplazar placeholders
        sed -i "s|GENERAR_CON_OPENSSL_RAND_BASE64_32|${POSTGRES_PASSWORD}|g" .env
        sed -i "s|GENERAR_CON_OPENSSL_RAND_HEX_32|${SECRET_KEY}|g" .env
        
        # Grafana tiene su propio placeholder
        sed -i "/GRAFANA_ADMIN_PASSWORD=/s|GENERAR_CON_OPENSSL_RAND_BASE64_32|${GRAFANA_PASSWORD}|g" .env
        
        chmod 600 .env
        chown "$BM_USER":"$BM_USER" .env
        
        log_ok ".env generado con valores seguros"
    fi
    
    # Construir imágenes
    log_info "Construyendo imágenes Docker (puede tardar 5-10 min)..."
    docker compose -f docker-compose.prod.yml build --no-cache
    
    # Levantar servicios
    log_info "Levantando servicios..."
    docker compose -f docker-compose.prod.yml up -d
    
    # Esperar a que PostgreSQL esté listo
    log_info "Esperando a que PostgreSQL esté listo..."
    for i in {1..60}; do
        if docker exec bm_postgres pg_isready -U bluemetrics_user -d bluemetrics &>/dev/null; then
            log_ok "PostgreSQL listo"
            break
        fi
        if [ $i -eq 60 ]; then
            log_error "Timeout: PostgreSQL no respondió en 60 segundos"
            exit 1
        fi
        sleep 1
    done
    
    # Ejecutar migraciones
    log_info "Ejecutando migraciones..."
    bash scripts/run-migrations.sh
    
    # Ejecutar seed (solo si no es actualización)
    if [ "$UPDATE_MODE" != "true" ]; then
        log_info "Ejecutando seed inicial..."
        bash scripts/seed-initial.sh 2>&1 | tee "$INSTALL_DIR/credentials.txt"
        chmod 600 "$INSTALL_DIR/credentials.txt"
        chown "$BM_USER":"$BM_USER" "$INSTALL_DIR/credentials.txt"
    fi
    
    log_ok "BlueMetrics desplegado"
}

# ── Configuración de systemd ─────────────────────────────────

setup_systemd() {
    log_info "Configurando servicio systemd..."
    
    cat > /etc/systemd/system/bluemetrics.service << EOF
[Unit]
Description=BlueMetrics Platform
After=docker.service
Requires=docker.service

[Service]
Type=oneshot
RemainAfterExit=yes
WorkingDirectory=${INSTALL_DIR}
ExecStart=/usr/bin/docker compose -f docker-compose.prod.yml up -d
ExecStop=/usr/bin/docker compose -f docker-compose.prod.yml down
TimeoutStartSec=300
User=${BM_USER}

[Install]
WantedBy=multi-user.target
EOF
    
    systemctl daemon-reload
    systemctl enable bluemetrics
    
    log_ok "Servicio systemd configurado y habilitado"
}

# ── Validación final ─────────────────────────────────────────

validate_installation() {
    log_info "Validando instalación..."
    
    sleep 10  # Esperar a que los servicios terminen de iniciar
    
    # Ejecutar doctor
    if bash scripts/doctor.sh; then
        log_ok "Validación exitosa"
    else
        log_warn "Algunos checks fallaron. Revisa con: bash scripts/doctor.sh"
    fi
}

# ── Mensaje final ────────────────────────────────────────────

final_message() {
    echo ""
    echo -e "${GREEN}═══════════════════════════════════════════════════════${NC}"
    echo -e "${GREEN}  ✅ INSTALACIÓN COMPLETADA${NC}"
    echo -e "${GREEN}═══════════════════════════════════════════════════════${NC}"
    echo ""
    echo -e "  ${CYAN}BlueMetrics v${VERSION} está corriendo${NC}"
    echo ""
    echo "  📍 Accesos:"
    echo "     API:      http://localhost:8000"
    echo "     Swagger:  http://localhost:8000/docs"
    echo "     Grafana:  http://localhost:3000"
    echo ""
    
    if [ -f "$INSTALL_DIR/credentials.txt" ]; then
        echo -e "  ${YELLOW}🔐 Credenciales guardadas en:${NC}"
        echo "     $INSTALL_DIR/credentials.txt"
        echo ""
    fi
    
    echo "  📂 Directorios:"
    echo "     Instalación: $INSTALL_DIR"
    echo "     Datos:       $DATA_DIR"
    echo "     Backups:     $BACKUP_DIR"
    echo "     Logs:        $LOG_DIR"
    echo ""
    echo "  🛠️  Comandos útiles:"
    echo "     sudo systemctl status bluemetrics"
    echo "     sudo systemctl restart bluemetrics"
    echo "     cd $INSTALL_DIR && bash scripts/doctor.sh"
    echo ""
    echo -e "${GREEN}═══════════════════════════════════════════════════════${NC}"
    echo ""
    echo "  Próximos pasos recomendados:"
    echo "    1. Configura Caddy para HTTPS (Fase 9.3)"
    echo "    2. Configura UFW firewall (Fase 9.3)"
    echo "    3. Configura Tailscale VPN (Fase 9.3)"
    echo "    4. Configura backups con Restic (Fase 9.4)"
    echo ""
}

# ── Flujo principal ──────────────────────────────────────────

main() {
    banner
    check_root
    check_os
    check_resources
    check_existing_installation
    
    echo ""
    log_info "Iniciando instalación de BlueMetrics v${VERSION}..."
    echo ""
    
    install_docker
    install_utilities
    create_user
    create_directories
    deploy_bluemetrics
    setup_systemd
    validate_installation
    final_message
}

# Ejecutar
main "$@"
```

### 5.2 Hacer ejecutable y validar

```bash
chmod +x install.sh

# Validar sintaxis
bash -n install.sh && echo "✅ install.sh sintaxis OK"
```

**Gate STEP 5:**
- ✅ `install.sh` ejecutable y sintaxis válida
- ✅ Valida que se ejecuta como root
- ✅ Valida sistema operativo (Ubuntu 22.04/24.04)
- ✅ Valida recursos mínimos (RAM, CPU, disco)
- ✅ Detecta instalación previa y ofrece opciones
- ✅ Instala Docker si no está presente
- ✅ Genera `.env` con valores seguros aleatorios
- ✅ Ejecuta migraciones y seed automáticamente
- ✅ Configura servicio systemd
- ✅ Muestra credenciales al final

---

## 🧹 STEP 6: Crear uninstall.sh (Desinstalador Completo)

**Objetivo:** Script que elimina BlueMetrics completamente con confirmación y opciones de respaldo.

### 6.1 Crear uninstall.sh

**Archivo:** `uninstall.sh` (nuevo en raíz, ejecutable)

```bash
#!/bin/bash
# ═══════════════════════════════════════════════════════════════
# BlueMetrics v9.0.0 — Desinstalador Completo
# ═══════════════════════════════════════════════════════════════
# Elimina BlueMetrics del sistema.
# Por defecto pregunta antes de eliminar datos.
#
# Uso:
#   sudo ./uninstall.sh              # Interactivo
#   sudo ./uninstall.sh --force      # Sin preguntas (peligroso)
#   sudo ./uninstall.sh --keep-data  # Conserva datos
# ═══════════════════════════════════════════════════════════════

set -e

GREEN='\033[0;32m'
RED='\033[0;31m'
YELLOW='\033[1;33m'
CYAN='\033[0;36m'
NC='\033[0m'

INSTALL_DIR="/opt/bluemetrics"
DATA_DIR="/var/lib/bluemetrics"
BACKUP_DIR="/var/backups/bluemetrics"
LOG_DIR="/var/log/bluemetrics"
BM_USER="bluemetrics"

FORCE=false
KEEP_DATA=false

# Parsear argumentos
for arg in "$@"; do
    case $arg in
        --force)
            FORCE=true
            ;;
        --keep-data)
            KEEP_DATA=true
            ;;
        --help|-h)
            echo "Uso: sudo ./uninstall.sh [OPCIONES]"
            echo ""
            echo "Opciones:"
            echo "  --force       Sin preguntas (elimina todo)"
            echo "  --keep-data   Conserva datos y backups"
            echo "  --help        Muestra esta ayuda"
            exit 0
            ;;
    esac
done

echo ""
echo -e "${CYAN}═══════════════════════════════════════════════════════${NC}"
echo -e "${CYAN}  BlueMetrics — Desinstalador${NC}"
echo -e "${CYAN}═══════════════════════════════════════════════════════${NC}"
echo ""

# Verificar root
if [ "$EUID" -ne 0 ]; then
    echo -e "${RED}[ERROR]${NC} Este script debe ejecutarse como root (usa sudo)"
    exit 1
fi

# Confirmación
if [ "$FORCE" != "true" ]; then
    echo -e "${YELLOW}⚠️  ADVERTENCIA:${NC} Esta acción eliminará BlueMetrics del sistema."
    echo ""
    
    if [ "$KEEP_DATA" = "true" ]; then
        echo "  • Los datos y backups se CONSERVARÁN"
    else
        echo "  • Los datos y backups se ELIMINARÁN permanentemente"
    fi
    
    echo ""
    read -p "¿Estás seguro? Escribe 'DESINSTALAR' para confirmar: " confirm
    
    if [ "$confirm" != "DESINSTALAR" ]; then
        echo "Desinstalación cancelada."
        exit 0
    fi
fi

# ── Detener servicios ────────────────────────────────────────

echo ""
echo -e "${CYAN}[1/6]${NC} Deteniendo servicios..."

if systemctl is-active --quiet bluemetrics; then
    systemctl stop bluemetrics
    echo "  ✓ Servicio systemd detenido"
fi

if [ -f "$INSTALL_DIR/docker-compose.prod.yml" ]; then
    cd "$INSTALL_DIR"
    docker compose -f docker-compose.prod.yml down --remove-orphans 2>/dev/null || true
    echo "  ✓ Contenedores Docker detenidos"
fi

# ── Eliminar contenedores e imágenes ─────────────────────────

echo ""
echo -e "${CYAN}[2/6]${NC} Eliminando contenedores e imágenes..."

# Eliminar contenedores
docker ps -a --format '{{.Names}}' | grep "^bm_" | xargs -r docker rm -f 2>/dev/null || true
echo "  ✓ Contenedores eliminados"

# Eliminar imágenes
docker images --format '{{.Repository}}:{{.Tag}}' | grep "bluemetrics" | xargs -r docker rmi -f 2>/dev/null || true
echo "  ✓ Imágenes eliminadas"

# ── Eliminar volúmenes Docker ────────────────────────────────

echo ""
echo -e "${CYAN}[3/6]${NC} Eliminando volúmenes Docker..."

if [ "$KEEP_DATA" = "true" ]; then
    echo "  ○ Volúmenes conservados (--keep-data)"
else
    docker volume ls --format '{{.Name}}' | grep "bluemetrics" | xargs -r docker volume rm 2>/dev/null || true
    echo "  ✓ Volúmenes eliminados"
fi

# ── Eliminar directorios ─────────────────────────────────────

echo ""
echo -e "${CYAN}[4/6]${NC} Eliminando directorios..."

if [ "$KEEP_DATA" = "true" ]; then
    # Solo eliminar instalación, conservar datos
    rm -rf "$INSTALL_DIR"
    echo "  ✓ $INSTALL_DIR eliminado"
    echo "  ○ $DATA_DIR conservado"
    echo "  ○ $BACKUP_DIR conservado"
    echo "  ○ $LOG_DIR conservado"
else
    rm -rf "$INSTALL_DIR"
    rm -rf "$DATA_DIR"
    rm -rf "$BACKUP_DIR"
    rm -rf "$LOG_DIR"
    echo "  ✓ Todos los directorios eliminados"
fi

# ── Eliminar servicio systemd ────────────────────────────────

echo ""
echo -e "${CYAN}[5/6]${NC} Eliminando servicio systemd..."

if [ -f /etc/systemd/system/bluemetrics.service ]; then
    systemctl disable bluemetrics 2>/dev/null || true
    rm -f /etc/systemd/system/bluemetrics.service
    systemctl daemon-reload
    echo "  ✓ Servicio systemd eliminado"
else
    echo "  ○ Servicio systemd no existía"
fi

# ── Eliminar usuario (opcional) ──────────────────────────────

echo ""
echo -e "${CYAN}[6/6]${NC} Limpieza final..."

if [ "$FORCE" != "true" ] && [ "$KEEP_DATA" != "true" ]; then
    read -p "¿Eliminar usuario $BM_USER del sistema? (s/N) " -n 1 -r
    echo
    if [[ $REPLY =~ ^[Ss]$ ]]; then
        userdel -r "$BM_USER" 2>/dev/null || true
        echo "  ✓ Usuario $BM_USER eliminado"
    else
        echo "  ○ Usuario $BM_USER conservado"
    fi
else
    echo "  ○ Usuario $BM_USER conservado"
fi

# ── Mensaje final ────────────────────────────────────────────

echo ""
echo -e "${GREEN}═══════════════════════════════════════════════════════${NC}"
echo -e "${GREEN}  ✅ DESINSTALACIÓN COMPLETADA${NC}"
echo -e "${GREEN}═══════════════════════════════════════════════════════${NC}"
echo ""

if [ "$KEEP_DATA" = "true" ]; then
    echo "  Los siguientes directorios fueron conservados:"
    echo "    • $DATA_DIR"
    echo "    • $BACKUP_DIR"
    echo "    • $LOG_DIR"
    echo ""
    echo "  Para eliminarlos manualmente:"
    echo "    sudo rm -rf $DATA_DIR $BACKUP_DIR $LOG_DIR"
fi

echo ""
echo "  Docker y sus imágenes NO fueron desinstalados."
echo "  Si deseas eliminar Docker completamente:"
echo "    sudo apt-get purge docker-ce docker-ce-cli containerd.io"
echo "    sudo rm -rf /var/lib/docker"
echo ""
```

### 6.2 Hacer ejecutable y validar

```bash
chmod +x uninstall.sh

# Validar sintaxis
bash -n uninstall.sh && echo "✅ uninstall.sh sintaxis OK"
```

**Gate STEP 6:**
- ✅ `uninstall.sh` ejecutable y sintaxis válida
- ✅ Requiere confirmación explícita ("DESINSTALAR")
- ✅ Soporta `--force` para automatización
- ✅ Soporta `--keep-data` para conservar datos
- ✅ Detiene servicios systemd y Docker
- ✅ Elimina contenedores, imágenes y volúmenes
- ✅ Elimina directorios de instalación
- ✅ Elimina servicio systemd
- ✅ Opcionalmente elimina usuario del sistema

---

## 🩺 STEP 7: Mejorar doctor.sh para Post-Instalación

**Objetivo:** Script de diagnóstico exhaustivo que valida cada componente de la instalación.

### 7.1 Crear doctor.sh mejorado

**Archivo:** `scripts/doctor.sh` (reemplazar o mejorar existente)

```bash
#!/bin/bash
# ═══════════════════════════════════════════════════════════════
# BlueMetrics v9.0.0 — Doctor (Diagnóstico Post-Instalación)
# ═══════════════════════════════════════════════════════════════
# Valida que todos los componentes de BlueMetrics están sanos.
# Diseñado para ejecutarse después de instalación o actualización.
#
# Uso:
#   bash scripts/doctor.sh
#   bash scripts/doctor.sh --verbose
# ═══════════════════════════════════════════════════════════════

set -e

GREEN='\033[0;32m'
RED='\033[0;31m'
YELLOW='\033[1;33m'
CYAN='\033[0;36m'
NC='\033[0m'

VERBOSE=false
[ "$1" = "--verbose" ] && VERBOSE=true

ERRORS=0
WARNINGS=0
CHECKS=0

# ── Utilidades ───────────────────────────────────────────────

check() {
    local name="$1"
    local cmd="$2"
    local expected="$3"
    local critical="${4:-true}"
    
    ((CHECKS++))
    printf "  %-50s " "$name"
    
    if result=$(eval "$cmd" 2>&1); then
        if [ -z "$expected" ] || echo "$result" | grep -q "$expected"; then
            echo -e "${GREEN}✓ OK${NC}"
            return 0
        fi
    fi
    
    if [ "$critical" = "true" ]; then
        echo -e "${RED}✗ FAIL${NC}"
        ((ERRORS++))
    else
        echo -e "${YELLOW}○ WARN${NC}"
        ((WARNINGS++))
    fi
    
    if [ "$VERBOSE" = "true" ]; then
        echo "    Comando: $cmd"
        echo "    Resultado: $result"
        [ -n "$expected" ] && echo "    Esperado: $expected"
    fi
    
    return 1
}

section() {
    echo ""
    echo -e "${CYAN}$1${NC}"
}

# ── Banner ───────────────────────────────────────────────────

echo ""
echo "═══════════════════════════════════════════════════════"
echo "  BlueMetrics Doctor v9.0.0"
echo "  Diagnóstico Post-Instalación"
echo "═══════════════════════════════════════════════════════"

# ── 1. Sistema Operativo ─────────────────────────────────────

section "1. Sistema Operativo"

check "Ubuntu detectado" \
    "grep -q 'Ubuntu' /etc/os-release && echo OK" \
    "OK"

check "Arquitectura x86_64" \
    "uname -m" \
    "x86_64"

check "Usuario actual" \
    "whoami"

# ── 2. Docker ────────────────────────────────────────────────

section "2. Docker"

check "Docker instalado" \
    "docker --version" \
    "Docker"

check "Docker Compose instalado" \
    "docker compose version" \
    "Docker Compose"

check "Docker daemon corriendo" \
    "systemctl is-active docker" \
    "active"

check "Usuario en grupo docker" \
    "groups | grep -q docker && echo OK" \
    "OK" \
    "false"

# ── 3. Archivos de Configuración ─────────────────────────────

section "3. Archivos de Configuración"

check "docker-compose.prod.yml existe" \
    "test -f docker-compose.prod.yml && echo OK" \
    "OK"

check ".env existe" \
    "test -f .env && echo OK" \
    "OK"

check ".env tiene permisos seguros" \
    "stat -c %a .env 2>/dev/null || stat -f %Lp .env" \
    "600"

# ── 4. Contenedores Docker ───────────────────────────────────

section "4. Contenedores Docker"

check "Contenedor bm_postgres corriendo" \
    "docker ps --format '{{.Names}}:{{.Status}}' | grep bm_postgres" \
    "Up"

check "Contenedor bm_redis corriendo" \
    "docker ps --format '{{.Names}}:{{.Status}}' | grep bm_redis" \
    "Up"

check "Contenedor bm_app corriendo" \
    "docker ps --format '{{.Names}}:{{.Status}}' | grep bm_app" \
    "Up"

check "Contenedor bm_celery_general corriendo" \
    "docker ps --format '{{.Names}}:{{.Status}}' | grep bm_celery_general" \
    "Up"

check "Contenedor bm_celery_sim corriendo" \
    "docker ps --format '{{.Names}}:{{.Status}}' | grep bm_celery_sim" \
    "Up"

check "Contenedor bm_celery_beat corriendo" \
    "docker ps --format '{{.Names}}:{{.Status}}' | grep bm_celery_beat" \
    "Up"

check "Contenedor bm_grafana corriendo" \
    "docker ps --format '{{.Names}}:{{.Status}}' | grep bm_grafana" \
    "Up"

# ── 5. Servicios Internos ────────────────────────────────────

section "5. Servicios Internos"

check "PostgreSQL acepta conexiones" \
    "docker exec bm_postgres pg_isready -U bluemetrics_user" \
    "accepting"

check "Redis responde PONG" \
    "docker exec bm_redis redis-cli ping" \
    "PONG"

check "API responde /health" \
    "curl -s http://localhost:8000/health" \
    "healthy"

check "API reporta versión 9.0.0" \
    "curl -s http://localhost:8000/health" \
    "9.0.0"

# ── 6. Celery Workers ────────────────────────────────────────

section "6. Celery Workers"

check "Celery general responde ping" \
    "docker exec bm_celery_general celery -A src.core.celery_app inspect ping 2>&1" \
    "pong"

check "Celery sim responde ping" \
    "docker exec bm_celery_sim celery -A src.core.celery_app inspect ping 2>&1" \
    "pong"

check "Celery registra calibración" \
    "docker exec bm_celery_general celery -A src.core.celery_app inspect registered 2>&1" \
    "calibration"

check "Celery registra escenarios" \
    "docker exec bm_celery_general celery -A src.core.celery_app inspect registered 2>&1" \
    "scenarios"

check "Celery beat activo" \
    "docker logs bm_celery_beat --tail 20 2>&1 | grep -c 'beat'" \
    ""

# ── 7. Base de Datos ─────────────────────────────────────────

section "7. Base de Datos"

check "BD tiene tabla municipios" \
    "docker exec bm_postgres psql -U bluemetrics_user -d bluemetrics -tAc 'SELECT COUNT(*) FROM municipios;'" \
    ""

check "BD tiene tabla nodos" \
    "docker exec bm_postgres psql -U bluemetrics_user -d bluemetrics -tAc 'SELECT COUNT(*) FROM nodos;'" \
    ""

check "BD tiene usuario admin" \
    "docker exec bm_postgres psql -U bluemetrics_user -d bluemetrics -tAc \"SELECT COUNT(*) FROM usuarios WHERE username='admin';\"" \
    "1"

check "BD tiene roles definidos" \
    "docker exec bm_postgres psql -U bluemetrics_user -d bluemetrics -tAc 'SELECT COUNT(*) FROM roles;'" \
    "4"

# ── 8. Volúmenes y Datos ─────────────────────────────────────

section "8. Volúmenes y Datos"

check "Volumen postgres_data existe" \
    "docker volume ls --format '{{.Name}}' | grep postgres_data" \
    "postgres_data"

check "Volumen epanet_modelos existe" \
    "docker volume ls --format '{{.Name}}' | grep epanet_modelos" \
    "epanet_modelos"

check "Volumen grafana_data existe" \
    "docker volume ls --format '{{.Name}}' | grep grafana_data" \
    "grafana_data"

# ── 9. Puertos y Red ─────────────────────────────────────────

section "9. Puertos y Red"

check "Puerto 8000 escuchando (API)" \
    "ss -tlnp | grep -q ':8000' && echo OK" \
    "OK"

check "Puerto 3000 escuchando (Grafana)" \
    "ss -tlnp | grep -q ':3000' && echo OK" \
    "OK"

check "API solo en localhost" \
    "ss -tlnp | grep ':8000' | grep -q '127.0.0.1' && echo OK" \
    "OK" \
    "false"

# ── 10. Servicio Systemd ─────────────────────────────────────

section "10. Servicio Systemd"

check "Servicio bluemetrics existe" \
    "systemctl list-unit-files | grep -q bluemetrics && echo OK" \
    "OK" \
    "false"

check "Servicio bluemetrics habilitado" \
    "systemctl is-enabled bluemetrics 2>/dev/null" \
    "enabled" \
    "false"

# ── Resumen Final ────────────────────────────────────────────

echo ""
echo "═══════════════════════════════════════════════════════"
echo "  Resumen del Diagnóstico"
echo "═══════════════════════════════════════════════════════"
echo ""
echo "  Total de checks: $CHECKS"
echo -e "  ${GREEN}✓ Exitosos: $((CHECKS - ERRORS - WARNINGS))${NC}"
[ $WARNINGS -gt 0 ] && echo -e "  ${YELLOW}○ Advertencias: $WARNINGS${NC}"
[ $ERRORS -gt 0 ] && echo -e "  ${RED}✗ Fallidos: $ERRORS${NC}"
echo ""

if [ $ERRORS -eq 0 ]; then
    echo -e "${GREEN}═══════════════════════════════════════════════════════${NC}"
    echo -e "${GREEN}  ✅ SISTEMA SALUDABLE${NC}"
    echo -e "${GREEN}═══════════════════════════════════════════════════════${NC}"
    exit 0
else
    echo -e "${RED}═══════════════════════════════════════════════════════${NC}"
    echo -e "${RED}  ❌ PROBLEMAS DETECTADOS${NC}"
    echo -e "${RED}═══════════════════════════════════════════════════════${NC}"
    echo ""
    echo "  Revisa los checks fallidos arriba."
    echo "  Para más detalles, ejecuta: bash scripts/doctor.sh --verbose"
    exit 1
fi
```

### 7.2 Hacer ejecutable y validar

```bash
chmod +x scripts/doctor.sh

# Validar sintaxis
bash -n scripts/doctor.sh && echo "✅ doctor.sh sintaxis OK"
```

**Gate STEP 7:**
- ✅ `scripts/doctor.sh` ejecutable y sintaxis válida
- ✅ 10 secciones de diagnóstico (SO, Docker, config, contenedores, servicios, Celery, BD, volúmenes, red, systemd)
- ✅ Soporta modo `--verbose` para debugging
- ✅ Distingue checks críticos vs opcionales
- ✅ Resume resultados al final
- ✅ Código de salida 0 si todo OK, 1 si hay errores

---

## 📝 STEP 8: Documentación y Commit

**Objetivo:** Documentar todos los cambios y crear commit con conventional commits.

### 8.1 Actualizar ESTADO_ACTUAL_PROYECTO.md

Agregar sección:

```markdown
## 📦 Fase 9.1 — Entregables (Empaquetado Portable)

### 9.1a: Docker Compose Producción
- `docker-compose.prod.yml` sin bind mounts del repo
- 7 servicios con límites de CPU/memoria
- Imágenes versionadas con tag `v9.0.0`
- Todos los puertos en `127.0.0.1` (no expuestos públicamente)
- Healthchecks nativos en postgres, redis, app, grafana
- Red interna `bluemetrics-net` aislada

### 9.1b: Dockerfile de Producción
- `Dockerfile.prod` con multi-stage build (builder + runtime)
- Imagen final < 1.5GB optimizada
- Usuario no-root (`appuser`)
- Sin `--reload` en producción
- Frontend build incluido en imagen
- Healthcheck definido

### 9.1c: Configuración y Validación
- `.env.example` sin valores hardcodeados
- `scripts/validate-env.sh` valida variables obligatorias
- Detecta valores placeholder inseguros
- Verifica longitud mínima de passwords

### 9.1d: Migraciones y Seed Idempotentes
- `scripts/run-migrations.sh` ejecuta SQL en orden
- `scripts/seed-initial.sh` crea usuario admin con password aleatorio
- Password se muestra UNA SOLA VEZ
- Todo idempotente (puede ejecutarse múltiples veces)

### 9.1e: Instalador One-Click
- `install.sh` instala en Ubuntu 22.04 virgen
- Valida SO, recursos, instalación previa
- Instala Docker si no está presente
- Genera `.env` con valores seguros
- Ejecuta migraciones y seed automáticamente
- Configura servicio systemd
- Muestra credenciales al final

### 9.1f: Desinstalador Completo
- `uninstall.sh` elimina BlueMetrics completamente
- Requiere confirmación explícita
- Soporta `--force` y `--keep-data`
- Detiene servicios, elimina contenedores, imágenes, volúmenes
- Elimina servicio systemd

### 9.1g: Doctor Mejorado
- `scripts/doctor.sh` con 10 secciones de diagnóstico
- Valida SO, Docker, config, contenedores, servicios, Celery, BD, volúmenes, red, systemd
- Modo `--verbose` para debugging
- Resume resultados al final
```

### 8.2 Crear docs/FASE_9.1_REPORTE.md

**Archivo:** `docs/FASE_9.1_REPORTE.md` (nuevo)

```markdown
# Reporte Fase 9.1 — Completada (Empaquetado Portable)

**Fecha:** 2026-05-23  
**Duración real:** X días  
**Commit:** [hash]  
**Tag:** v9.1.0  
**Responsable:** DevOps Packaging Engineer

---

## 🎯 Resumen Ejecutivo

La Fase 9.1 ha convertido BlueMetrics v9.0.0 en un **producto instalable** en servidor Ubuntu 22.04 virgen con un solo comando. Se han creado scripts robustos de instalación, desinstalación y diagnóstico, junto con configuración Docker de producción sin bind mounts del repositorio.

---

## 🚦 Gates Superados

| Gate | Criterio | Estado | Evidencia |
|------|----------|--------|-----------|
| Docker Compose Prod | YAML válido, sin bind mounts, 7 servicios con límites | ✅ PASS | `docker compose -f docker-compose.prod.yml config` |
| Dockerfile Prod | Imagen < 1.5GB, usuario no-root, sin --reload | ✅ PASS | `docker images`, `docker run whoami` |
| Validador .env | Detecta valores placeholder inseguros | ✅ PASS | `scripts/validate-env.sh` |
| Migraciones | Idempotentes, ejecutan sin errores | ✅ PASS | `scripts/run-migrations.sh` |
| Seed Inicial | Password aleatorio, mostrado una vez | ✅ PASS | `scripts/seed-initial.sh` |
| Instalador | Instalación en Ubuntu virgen < 15 min | ✅ PASS | `install.sh` en VM de prueba |
| Desinstalador | Eliminación completa con confirmación | ✅ PASS | `uninstall.sh` |
| Doctor Mejorado | 10 secciones, todos los checks pasan | ✅ PASS | `scripts/doctor.sh` |

---

## 📦 Archivos Creados/Modificados

### Nuevos
- `docker-compose.prod.yml` — Orquestación producción
- `Dockerfile.prod` — Imagen optimizada multi-stage
- `.env.example` — Plantilla de configuración
- `install.sh` — Instalador one-click
- `uninstall.sh` — Desinstalador completo
- `scripts/validate-env.sh` — Validador de .env
- `scripts/run-migrations.sh` — Migraciones idempotentes
- `scripts/seed-initial.sh` — Seed con password aleatorio
- `scripts/doctor.sh` — Diagnóstico exhaustivo (mejorado)

### Modificados
- `ESTADO_ACTUAL_PROYECTO.md` — Sección Fase 9.1
- `.dockerignore` — Exclusiones para build optimizado

---

## 🔐 Seguridad Implementada

1. **Passwords aleatorios:** Generados con `openssl rand` durante instalación
2. **Sin defaults peligrosos:** Validador detecta valores placeholder
3. **Permisos restrictivos:** `.env` con chmod 600
4. **Usuario no-root:** Contenedores corren como `appuser`
5. **Puertos localhost:** Todos los servicios en `127.0.0.1`
6. **Credenciales mostradas una vez:** Password admin en `credentials.txt` con chmod 600

---

## 📊 Métricas de Éxito

| Métrica | Objetivo | Real |
|---------|----------|------|
| Tiempo de instalación | < 15 min | X min |
| Tamaño imagen Docker | < 1.5GB | X GB |
| Checks doctor.sh | 100% pass | X/X |
| Bind mounts en prod | 0 | 0 |

---

## 🎓 Lecciones Aprendidas

1. **Idempotencia es crítica:** Scripts que pueden ejecutarse múltiples veces sin errores son esenciales para actualizaciones y recuperación.

2. **Validación temprana:** Detectar instalación previa y ofrecer opciones (cancelar, reinstalar, actualizar) evita accidentes.

3. **Seguridad por defecto:** Generar passwords aleatorios durante instalación es más seguro que pedir al usuario que los configure manualmente.

4. **Diagnóstico integrado:** `doctor.sh` exhaustivo permite al cliente validar instalación sin soporte externo.

5. **Systemd es simple:** Para instalación por cliente, systemd es más apropiado que K3s/Kubernetes.

---

## ⏭️ Próximos Pasos

- **Fase 9.2:** CI/CD y Release Management (GitHub Actions, GHCR)
- **Fase 9.3:** Seguridad productiva (Caddy HTTPS, UFW, Tailscale)
- **Fase 9.4:** Backup/restore (Restic, retención 7/4/6)
- **Fase 9.5:** Observabilidad (health real, alertas, Grafana ops)
- **Fase 9.6:** Handover (runbooks, guías, videos)
```

### 8.3 Commit con conventional commits

```bash
# Agregar todos los archivos
git add docker-compose.prod.yml
git add Dockerfile.prod .dockerignore
git add .env.example scripts/validate-env.sh
git add scripts/run-migrations.sh scripts/seed-initial.sh
git add install.sh uninstall.sh
git add scripts/doctor.sh
git add docs/FASE_9.1_REPORTE.md
git add ESTADO_ACTUAL_PROYECTO.md

# Commit
git commit -m "feat(fase-9.1): empaquetado portable real

- Crear docker-compose.prod.yml sin bind mounts del repo
- Crear Dockerfile.prod multi-stage con usuario no-root
- Crear .env.example sin valores hardcodeados
- Crear scripts/validate-env.sh para validación de configuración
- Crear scripts/run-migrations.sh idempotente
- Crear scripts/seed-initial.sh con password aleatorio
- Crear install.sh para instalación one-click en Ubuntu virgen
- Crear uninstall.sh con opciones --force y --keep-data
- Mejorar scripts/doctor.sh con 10 secciones de diagnóstico
- Documentar en docs/FASE_9.1_REPORTE.md

Gate de salida:
✅ Instalación en Ubuntu virgen < 15 min
✅ doctor.sh verde (todos los checks pasan)
✅ Usuario admin creado con password aleatorio
✅ Sin bind mounts del repo en producción
✅ Imágenes Docker versionadas

Closes #9.1"

# Crear tag
git tag -a v9.1.0 -m "Release v9.1.0: Empaquetado Portable Real"
```

**Gate STEP 8:**
- ✅ Commit creado con conventional commits
- ✅ Tag `v9.1.0` creado
- ✅ Documentación actualizada
- ✅ Reporte final generado

---

## 🚦 Gate de Salida Final

### Criterios Técnicos (TODOS obligatorios)

- [ ] `docker-compose.prod.yml` válido sin bind mounts del repo
- [ ] `Dockerfile.prod` construye imagen < 1.5GB con usuario no-root
- [ ] `.env.example` sin valores hardcodeados
- [ ] `scripts/validate-env.sh` detecta valores placeholder inseguros
- [ ] `scripts/run-migrations.sh` ejecuta migraciones idempotentes
- [ ] `scripts/seed-initial.sh` crea admin con password aleatorio
- [ ] `install.sh` instala en Ubuntu 22.04 virgen < 15 min
- [ ] `uninstall.sh` elimina completamente con confirmación
- [ ] `scripts/doctor.sh` valida 10 secciones de diagnóstico
- [ ] Todos los scripts son idempotentes

### Criterios de Seguridad

- [ ] Passwords generados con `openssl rand`
- [ ] `.env` con permisos 600
- [ ] Contenedores corren como usuario no-root
- [ ] Puertos en `127.0.0.1` (no expuestos públicamente)
- [ ] Credenciales mostradas una sola vez

### Criterios de Calidad

- [ ] Conventional commits en el mensaje
- [ ] Tag `v9.1.0` creado
- [ ] Documentación actualizada
- [ ] Reporte final generado
- [ ] Sin archivos temporales committeados

---

## 🆘 Protocolo de Fallback

Si un STEP falla después de 2 intentos:

1. **NO improvisar soluciones.** Documentar el error exacto.
2. **Capturar evidencia:** logs, output de comandos, stack traces.
3. **Reportar al usuario** con:
   - STEP donde falló
   - Comando ejecutado
   - Error exacto
   - Intentos realizados
4. **Esperar instrucciones** antes de continuar.

---

## ✅ Checklist Final para el Agente

Antes de marcar como completado:

1. [ ] Todos los gates de salida pasan
2. [ ] Reporte final generado en `docs/FASE_9.1_REPORTE.md`
3. [ ] Commit con conventional commits
4. [ ] Tag `v9.1.0` creado
5. [ ] Sin archivos temporales en el repo
6. [ ] Usuario notificado con resumen ejecutivo
7. [ ] Instalación probada en VM Ubuntu 22.04 virgen (si es posible)