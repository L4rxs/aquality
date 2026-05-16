#!/usr/bin/env bash
set -euo pipefail

RED='\033[0;31m'; GREEN='\033[0;32m'; YELLOW='\033[1;33m'; NC='\033[0m'
PASS=0; FAIL=0; WARN=0; TOTAL=0

log_pass() { echo -e "${GREEN}✅ PASS${NC} $1"; PASS=$((PASS + 1)); TOTAL=$((TOTAL + 1)); }
log_fail() { echo -e "${RED}❌ FAIL${NC} $1"; FAIL=$((FAIL + 1)); TOTAL=$((TOTAL + 1)); }
log_warn() { echo -e "${YELLOW}⚠️  WARN${NC} $1"; WARN=$((WARN + 1)); TOTAL=$((TOTAL + 1)); }
header()   { echo -e "\n${YELLOW}▸ $1${NC}"; }

echo -e "${YELLOW}🛫 BlueMetrics v7.5 — Pre-Flight Check${NC}"
echo "Verificando entorno antes de iniciar Fase 7.5..."

header "1. Servicios Docker"
for svc in bm_postgres bm_redis bm_app bm_celery_general bm_celery_sim bm_celery_beat; do
  state=$(docker inspect -f '{{.State.Status}}' "$svc" 2>/dev/null || echo "missing")
  if [[ "$state" == "running" ]]; then
    log_pass "$svc está running"
  else
    log_fail "$svc no está running (estado: $state)"
  fi
done

header "2. PostgreSQL & Schema Crítico"
if docker exec bm_postgres pg_isready -U bmuser -d bluemetrics >/dev/null 2>&1; then
  log_pass "PostgreSQL acepta conexiones"
else
  log_fail "PostgreSQL no responde a pg_isready"
fi

for tbl in municipios nodos telemetria_promedios calibraciones escenarios reportes_generados; do
  exists=$(docker exec bm_postgres psql -U bmuser -d bluemetrics -tAc "SELECT EXISTS (SELECT FROM information_schema.tables WHERE table_name='$tbl');" 2>/dev/null || echo "f")
  if [[ "$exists" == "t" ]]; then
    log_pass "Tabla $tbl existe"
  else
    log_fail "Tabla $tbl NO existe (requerida para Fase 7.5)"
  fi
done

header "3. Schema telemetria_promedios (Pre-Migración)"
cols=$(docker exec bm_postgres psql -U bmuser -d bluemetrics -tAc "SELECT string_agg(column_name, ',') FROM information_schema.columns WHERE table_name='telemetria_promedios';" 2>/dev/null || echo "")
if echo "$cols" | grep -q "municipio_id" && echo "$cols" | grep -q "nodo_id" && echo "$cols" | grep -q "ventana_inicio"; then
  log_pass "Columnas base de telemetria_promedios presentes"
else
  log_fail "Faltan columnas críticas en telemetria_promedios. Migración 7.5c fallará."
fi
if echo "$cols" | grep -q "actualizado_en"; then
  log_pass "Columna actualizado_en existe"
else
  log_warn "actualizado_en no existe. La deduplicación usará ORDER BY id DESC."
fi

header "4. Redis & Workers Celery"
if docker exec bm_redis redis-cli ping 2>/dev/null | grep -q "PONG"; then
  log_pass "Redis responde PONG"
else
  log_fail "Redis no responde"
fi
celery_ping=$(docker exec bm_app celery -A src.core.celery_app inspect ping 2>/dev/null || echo "fail")
if echo "$celery_ping" | grep -q "pong"; then
  log_pass "Workers Celery responden"
else
  log_fail "Workers Celery no responden (broker o workers caídos)"
fi

header "5. Archivos de Control & Políticas"
[[ -f "NOMBRE_REAL" ]] && log_pass ".rules presente en raíz" || log_fail ".rules NO encontrado"
[[ -f ".env" ]] && log_pass ".env presente" || log_fail ".env NO encontrado"
[[ -f "scripts/validate_phase_7_5_gate.sh" ]] && log_pass "Gate script presente" || log_fail "Gate script NO encontrado"

header "6. Disco & Rutas EPANET"
disk_avail=$(df -m / | awk 'NR==2 {print $4}')
if [[ $disk_avail -gt 2048 ]]; then
  log_pass "Espacio disponible: ${disk_avail}MB (>2GB)"
else
  log_fail "Espacio insuficiente: ${disk_avail}MB"
fi
if docker exec bm_app sh -c "test -d /app/epanet/modelos" 2>/dev/null; then
  log_pass "Ruta /app/epanet/modelos accesible"
else
  log_fail "/app/epanet/modelos no montado o inaccesible"
fi

echo -e "\n${YELLOW}═══════════════════════════════════════════════════════════${NC}"
echo -e "📊 PRE-FLIGHT: ${GREEN}$PASS PASS${NC} | ${RED}$FAIL FAIL${NC} | ${YELLOW}$WARN WARN${NC} (Total: $TOTAL)"
echo -e "${YELLOW}═══════════════════════════════════════════════════════════${NC}"

if [[ $FAIL -gt 0 ]]; then
  echo -e "${RED}🛑 PRE-FLIGHT RECHAZADO: Corrige los fallos antes de continuar.${NC}"
  exit 1
else
  echo -e "${GREEN}✅ PRE-FLIGHT APROBADO: Entorno listo para iniciar Fase 7.5${NC}"
  exit 0
fi
