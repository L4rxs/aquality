#!/bin/bash
# Smoke Test — BlueMetrics v9.0.0
# Valida 12 flujos críticos de punta a punta

set +e

GREEN='\033[0;32m'; RED='\033[0;31m'; YELLOW='\033[1;33m'; NC='\033[0m'
PASSED=0; FAILED=0

run_test() {
    local name="$1"; local cmd="$2"; local expected="$3"
    printf "🔍 %-40s " "$name"
    if result=$(eval "$cmd" 2>&1); then
        if [[ "$result" == *"$expected"* ]]; then
            echo -e "${GREEN}PASS${NC}"; ((PASSED++)); return 0
        fi
    fi
    echo -e "${RED}FAIL${NC}"; ((FAILED++)); return 1
}

echo "═══════════════════════════════════════════════════════"
echo "  BlueMetrics Smoke Test v9.0.0"
echo "═══════════════════════════════════════════════════════"

# 1. Health endpoint
run_test "Health endpoint responde" \
    "curl -s http://localhost:8000/health" '"status"'

# 2. Versión correcta
run_test "Versión = 9.0.0" \
    "curl -s http://localhost:8000/health | grep -o '9.0.0'" "9.0.0"

# 3. Login
TOKEN=$(curl -s -X POST http://localhost:8000/api/v1/auth/login \
    -H "Content-Type: application/x-www-form-urlencoded" \
    -d "username=admin&password=CambiaEstaContrasena!" 2>/dev/null | \
    python -c "import sys, json; print(json.load(sys.stdin).get('access_token',''))" 2>/dev/null || echo "")

if [ -n "$TOKEN" ] && [ ${#TOKEN} -gt 20 ]; then
    printf "🔍 %-40s " "Login funciona"; echo -e "${GREEN}PASS${NC}"; ((PASSED++))
else
    printf "🔍 %-40s " "Login funciona"; echo -e "${RED}FAIL${NC}"; ((FAILED++))
fi

# 4-6. Endpoints protegidos
run_test "Listar municipios" \
    "curl -s http://localhost:8000/api/v1/municipios/ -H 'Authorization: Bearer $TOKEN'" "codigo"

run_test "GeoJSON nodos" \
    "curl -s http://localhost:8000/api/v1/red/nodos -H 'Authorization: Bearer $TOKEN'" "FeatureCollection"

run_test "KPIs endpoint" \
    "curl -s \"http://localhost:8000/api/v1/kpis/prediccion_demanda?nodos=J-105\" -H \"Authorization: Bearer \$TOKEN\" -w '%{http_code}' -o /dev/null" "404"

# 7-9. Celery workers
run_test "Celery workers activos" \
    "docker compose exec -T celery-general celery -A src.core.celery_app inspect ping 2>&1" "pong"

run_test "Celery registra calibración" \
    "docker compose exec -T celery-general celery -A src.core.celery_app inspect registered 2>&1" "calibration"

run_test "Celery registra escenarios" \
    "docker compose exec -T celery-general celery -A src.core.celery_app inspect registered 2>&1" "scenarios"

# 10-11. Infraestructura
run_test "PostgreSQL saludable" \
    "docker compose exec -T postgres pg_isready -U bmuser" "accepting connections"

run_test "Redis saludable" \
    "docker compose exec -T redis redis-cli ping" "PONG"

# 12. Frontend build
if [ -d "frontend/bluemetrics-web/dist" ]; then
    printf "🔍 %-40s " "Frontend build existe"; echo -e "${GREEN}PASS${NC}"; ((PASSED++))
else
    printf "🔍 %-40s " "Frontend build existe"; echo -e "${RED}FAIL${NC}"; ((FAILED++))
fi

echo ""
echo "═══════════════════════════════════════════════════════"
echo -e "  ${GREEN}$PASSED passed${NC} | ${RED}$FAILED failed${NC}"
echo "═══════════════════════════════════════════════════════"

[ $FAILED -eq 0 ] && { echo -e "${GREEN}✅ Smoke test OK${NC}"; exit 0; } || { echo -e "${RED}❌ Smoke test FAIL${NC}"; exit 1; }
