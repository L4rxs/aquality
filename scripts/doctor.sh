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
    
    # Redirigir stdout y stderr según verbose
    local result
    local exit_status=0
    
    if [ "$VERBOSE" = "true" ]; then
        if result=$(eval "$cmd" 2>&1); then
            exit_status=0
        else
            exit_status=$?
        fi
    else
        if result=$(eval "$cmd" 2>/dev/null); then
            exit_status=0
        else
            exit_status=1
        fi
    fi
    
    if [ $exit_status -eq 0 ]; then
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
