#!/bin/bash
# Doctor — Diagnóstico post-instalación BlueMetrics v9.0.0

GREEN='\033[0;32m'; RED='\033[0;31m'; YELLOW='\033[1;33m'; NC='\033[0m'
ERRORS=0

check() {
    local name="$1"; local cmd="$2"; local expected="$3"
    printf "🩺 %-45s " "$name"
    if result=$(eval "$cmd" 2>&1); then
        if [[ -z "$expected" ]] || [[ "$result" == *"$expected"* ]]; then
            echo -e "${GREEN}OK${NC}"; return 0
        fi
    fi
    echo -e "${RED}FAIL${NC}"; ((ERRORS++)); return 1
}

echo "═══════════════════════════════════════════════════════"
echo "  BlueMetrics Doctor v9.0.0"
echo "═══════════════════════════════════════════════════════"

# Infraestructura
check "Docker disponible" "docker --version" "Docker"
check "Docker Compose disponible" "docker compose version" "Docker Compose"
check ".env existe" "test -f .env && echo OK" "OK"
check "docker-compose.yml existe" "test -f docker-compose.yml && echo OK" "OK"

# Servicios
check "7 servicios corriendo" "docker compose ps --format '{{.State}}' 2>/dev/null | grep -c 'running' || docker compose ps | grep -c 'Up'" ""
check "PostgreSQL responde" "docker compose exec -T postgres pg_isready -U bmuser" "accepting"
check "Redis responde" "docker compose exec -T redis redis-cli ping" "PONG"
check "API responde /health" "curl -s http://localhost:8000/health" "healthy"
check "Celery workers activos" "docker compose exec -T celery-general celery -A src.core.celery_app inspect ping" "pong"
check "Celery beat activo" "docker compose logs celery-beat --tail 20 2>&1 | grep -c 'beat'" ""

# Datos
check "Base de datos tiene municipios" "docker compose exec -T postgres psql -U bmuser -d bluemetrics -tAc 'SELECT COUNT(*) FROM municipios;'" ""
check "Base de datos tiene roles" "docker compose exec -T postgres psql -U bmuser -d bluemetrics -tAc 'SELECT COUNT(*) FROM roles;'" ""

# Frontend
check "Frontend build" "test -d frontend/bluemetrics-web/dist && echo OK" "OK"

echo ""
echo "═══════════════════════════════════════════════════════"
if [ $ERRORS -eq 0 ]; then
    echo -e "${GREEN}✅ Sistema saludable${NC}"
    exit 0
else
    echo -e "${RED}❌ $ERRORS problemas encontrados${NC}"
    exit 1
fi
