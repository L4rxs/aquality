#!/usr/bin/env bash
# ═══════════════════════════════════════════════════════════════════════
# BlueMetrics v7.5 — Gate Validation Script
# Valida criterios críticos de hardening antes de permitir merge a main
# o iniciar Fase 8 (Optimización).
# Uso: bash scripts/validate_phase_7_5_gate.sh
# ═══════════════════════════════════════════════════════════════════════
set -euo pipefail

# ── Colores & Contadores ──────────────────────────────────────────────
RED='\033[0;31m'; GREEN='\033[0;32m'; YELLOW='\033[1;33m'; NC='\033[0m'
PASS=0; FAIL=0; WARN=0; TOTAL=0

log_pass() { echo -e "${GREEN}✅ PASS${NC} $1"; PASS=$((PASS + 1)); TOTAL=$((TOTAL + 1)); }
log_fail() { echo -e "${RED}❌ FAIL${NC} $1"; FAIL=$((FAIL + 1)); TOTAL=$((TOTAL + 1)); }
log_warn() { echo -e "${YELLOW}⚠️  WARN${NC} $1"; WARN=$((WARN + 1)); TOTAL=$((TOTAL + 1)); }
header()   { echo -e "\n${YELLOW}▸ $1${NC}"; }

echo -e "${YELLOW}🔍 BlueMetrics v7.5 — Validación de Gate Pre-Fase 8${NC}"
echo "Escaneando estructura y aplicando criterios de auditoría..."

# ── 1. RBAC & JWT Uniforme ────────────────────────────────────────────
header "1. RBAC & JWT en endpoints operativos"
missing_auth=0
for f in src/api/routers/red.py src/api/routers/alertas.py src/api/routers/municipios.py src/api/routers/simulaciones.py; do
  if [[ ! -f "$f" ]]; then log_warn "$f no encontrado"; continue; fi
  if ! grep -qE 'Depends\(get_current_user\)|require_role' "$f"; then
    log_fail "$f sin inyección de auth/roles"
    missing_auth=$((missing_auth + 1))
  fi
done
[[ $missing_auth -eq 0 ]] && log_pass "Todos los routers críticos usan JWT/RBAC"

# ── 2. CORS por Entorno ───────────────────────────────────────────────
header "2. CORS restringido (sin allow_origins=[\"*\"])"
if grep -qE 'allow_origins=\["\*"\]' src/api/main.py 2>/dev/null; then
  log_fail "CORS permisivo detectado en main.py"
elif grep -qE 'CORS_ORIGINS|os\.getenv.*cors' src/api/main.py 2>/dev/null; then
  log_pass "CORS configurado por entorno"
else
  log_warn "No se detectó configuración CORS explícita"
fi

# ── 3. Migración a Celery & Patrón 202 ────────────────────────────────
header "3. Cargas pesadas en Celery (0 BackgroundTasks) + HTTP 202"
found_bg=0
for f in src/api/routers/calibration.py src/api/routers/scenarios.py src/api/routers/reportes.py; do
  [[ ! -f "$f" ]] && continue
  if grep -qE 'BackgroundTasks|add_task' "$f"; then
    log_fail "$f aún usa BackgroundTasks"
    found_bg=$((found_bg + 1))
  fi
done
[[ $found_bg -eq 0 ]] && log_pass "Calibración, escenarios y reportes migrados a Celery"

if grep -rqE 'status_code=202|task_id' src/api/routers/calibration.py src/api/routers/scenarios.py src/api/routers/reportes.py 2>/dev/null; then
  log_pass "Patrón HTTP 202 + task_id implementado"
else
  log_fail "Falta patrón 202 Accepted + task_id en routers pesados"
fi

# ── 4. Tabla Transversal tareas_async ─────────────────────────────────
header "4. Tabla transversal de orquestación (tareas_async)"
if docker exec bm_postgres psql -U bmuser -d bluemetrics -tAc "SELECT EXISTS (SELECT FROM information_schema.tables WHERE table_name='tareas_async');" 2>/dev/null | grep -q "t"; then
  log_pass "Tabla tareas_async existe en PostgreSQL"
else
  log_fail "Tabla tareas_async NO encontrada en BD"
fi

# ── 5. Router de Tareas Registrado ────────────────────────────────────
header "5. Router tareas.py registrado en main.py & Swagger"
if grep -qE 'include_router.*tareas\.router|from.*routers.*import.*tareas' src/api/main.py 2>/dev/null; then
  log_pass "Router tareas importado y registrado en main.py"
else
  log_fail "Router tareas NO registrado en main.py"
fi

# ── 6. Lock de Modelos .inp ───────────────────────────────────────────
header "6. Control de concurrencia para archivos .inp"
if grep -rqE 'pg_advisory_xact_lock' src/api/tasks/ src/tasks/ 2>/dev/null; then
  log_pass "Lock de .inp implementado (PG advisory lock)"
else
  log_fail "Sin mecanismo de lock para .inp (riesgo de race condition)"
fi

# ── 7. Telemetría Idempotente ─────────────────────────────────────────
header "7. Telemetría idempotente (UNIQUE + ON CONFLICT)"
if [[ -f "sql/008_telemetria.sql" ]] && grep -qE 'UNIQUE.*municipio_id.*nodo_id.*tipo_sensor.*ventana_inicio|uq_telemetria_ventana' sql/008_telemetria.sql; then
  log_pass "Constraint UNIQUE por ventana en telemetria_promedios"
else
  log_fail "Falta UNIQUE lógico en telemetria_promedios"
fi

if [[ -f "src/api/tasks/telemetry_tasks.py" ]] && grep -qE 'ON CONFLICT.*DO UPDATE' src/api/tasks/telemetry_tasks.py; then
  log_pass "Upsert idempotente en agregación de telemetría"
else
  log_fail "Inserción de telemetría sin ON CONFLICT DO UPDATE"
fi

# ── 8. FKs Compuestas ─────────────────────────────────────────────────
header "8. Integridad referencial compuesta (municipio_id, nodo_id)"
if grep -qE 'FOREIGN KEY.*municipio_id.*nodo_id.*REFERENCES nodos' sql/008_telemetria.sql 2>/dev/null; then
  log_pass "FKs compuestas activas en tablas de telemetría"
else
  log_fail "Falta FK compuesta → nodos(municipio_id, id)"
fi

# ── 9. Capa de Datos Consolidada ──────────────────────────────────────
header "9. Migración psycopg2 legacy → SQLAlchemy 2.x"
if grep -rqE 'psycopg2\.connect|psycopg2\.extensions' src/api/routers/ src/db_helpers/ 2>/dev/null; then
  log_fail "psycopg2 legacy aún presente en routers/helpers"
else
  log_pass "Capa de datos consolidada a SQLAlchemy 2.x"
fi

# ── 10. Healthcheck Dinámico ──────────────────────────────────────────
header "10. Healthcheck real (PG, Redis, Celery, frescura)"
if grep -rqE 'pg_isready|redis.*ping|celery.*inspect|frescura|ultima_simulacion' src/api/main.py src/api/routers/ 2>/dev/null; then
  log_pass "/health verifica dependencias y frescura de datos"
else
  log_fail "/health sigue siendo estático o incompleto"
fi

# ── 11. Logs Estructurados JSON ───────────────────────────────────────
header "11. Logging estructurado (JSON + request_id/task_id)"
if grep -rqE 'json_logging|structlog|PythonJsonLogger|request_id|task_id' src/api/core/logging.py src/api/main.py src/core/celery_app.py 2>/dev/null; then
  log_pass "Logs estructurados con correlación"
else
  log_warn "No se detectó configuración de logs JSON estructurados"
fi

# ── 12. Docker Hardening ──────────────────────────────────────────────
header "12. Docker endurecido (non-root, sin --reload, healthchecks)"
fail_docker=0
if grep -qE '\-\-reload' Dockerfile docker-compose.yml 2>/dev/null; then
  log_fail "--reload detectado en Dockerfile o docker-compose.yml"
  fail_docker=$((fail_docker + 1))
fi
if ! grep -qE 'USER appuser|USER 1000|non-root' Dockerfile 2>/dev/null; then
  log_fail "Contenedor API corre como root"
  fail_docker=$((fail_docker + 1))
fi
hc_count=$(grep -c 'healthcheck:' docker-compose.yml 2>/dev/null || echo 0)
if [[ $hc_count -ge 5 ]]; then
  log_pass "Healthchecks configurados en $hc_count servicios"
else
  log_fail "Faltan healthchecks en docker-compose.yml (encontrados: $hc_count)"
  fail_docker=$((fail_docker + 1))
fi
[[ $fail_docker -eq 0 ]] && log_pass "Docker listo para producción"

# ── 13. Tests Aislados & Contratos Legacy ─────────────────────────────
header "13. Testing aislado y contratos F3/F4 actualizados a 202"
if grep -rqE 'admin123|CambiaEstaContrasena' tests/ 2>/dev/null; then
  log_fail "Credenciales hardcodeadas detectadas en tests"
else
  log_pass "Sin secretos reales en suite de pruebas"
fi

if grep -rqE 'status_code.*202|task_id' tests/test_calibracion.py tests/test_escenarios.py 2>/dev/null; then
  log_pass "Tests legacy F3/F4 actualizados al contrato HTTP 202"
else
  log_fail "Tests F3/F4 aún esperan 200/201 (breaking change no reflejado)"
fi

# ── 14. Inmutabilidad Reportes SSPD ───────────────────────────────────
header "14. Reportes SSPD inmutables (SHA256 + estado bloqueado)"
if grep -rqE 'sha256|hashlib|estado.*bloqueado|inmutable' src/api/tasks/report_tasks.py sql/schema.sql 2>/dev/null; then
  log_pass "Reportes con hash y bloqueo post-aprobación"
else
  log_fail "Falta mecanismo de inmutabilidad para reportes regulatorios"
fi

# ═══════════════════════════════════════════════════════════════════════
echo -e "\n${YELLOW}═══════════════════════════════════════════════════════════${NC}"
echo -e "📊 RESULTADO GATE: ${GREEN}$PASS PASS${NC} | ${RED}$FAIL FAIL${NC} | ${YELLOW}$WARN WARN${NC} (Total: $TOTAL)"
echo -e "${YELLOW}═══════════════════════════════════════════════════════════${NC}"

if [[ $FAIL -gt 0 ]]; then
  echo -e "${RED}🚫 GATE RECHAZADO: Corrige los hallazgos críticos antes de merge o Fase 8.${NC}"
  exit 1
else
  echo -e "${GREEN}✅ GATE APROBADO: Sistema listo para merge a main o inicio de Fase 8.${NC}"
  exit 0
fi