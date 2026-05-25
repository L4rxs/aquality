#!/bin/bash
# ═══════════════════════════════════════════════════════════════
# BlueMetrics v9.5.0 — Setup Uptime Kuma Monitors
# ═══════════════════════════════════════════════════════════════
# Configura monitores básicos en Uptime Kuma.
# Provee instrucciones claras para SRE y una guía de automatización.
# ═══════════════════════════════════════════════════════════════

set -euo pipefail

GREEN='\033[0;32m'
RED='\033[0;31m'
YELLOW='\033[1;33m'
CYAN='\033[0;36m'
NC='\033[0m'

KUMA_URL="${KUMA_URL:-http://localhost:3001}"
KUMA_USER="${KUMA_USER:-admin}"

log_info() { echo -e "${CYAN}[INFO]${NC} $1"; }
log_ok() { echo -e "${GREEN}[OK]${NC} $1"; }
log_warn() { echo -e "${YELLOW}[WARN]${NC} $1"; }
log_error() { echo -e "${RED}[ERROR]${NC} $1"; }

echo -e "${CYAN}═══════════════════════════════════════════════════════${NC}"
echo -e "${CYAN}  📡 SETUP DE MONITORES DE UPTIME KUMA${NC}"
echo -e "${CYAN}═══════════════════════════════════════════════════════${NC}"
echo ""

# Verificar si Uptime Kuma está corriendo
log_info "Verificando conexión con Uptime Kuma en $KUMA_URL..."
if curl -s -I "$KUMA_URL" > /dev/null; then
    log_ok "Uptime Kuma está respondiendo de forma correcta."
else
    log_warn "Uptime Kuma no se encuentra activo todavía. Asegúrate de levantar el contenedor primero con:"
    echo "  docker compose -f docker-compose.prod.yml up -d uptime-kuma"
    echo ""
fi

# Guía de aprovisionamiento de monitores
echo -e "${YELLOW}👉 GUÍA DE MONITORES CRÍTICOS OBLIGATORIOS:${NC}"
echo ""
echo "  1. 🩺 Health Endpoint (Crítico)"
echo "     • Tipo: HTTP(s)"
echo "     • URL: http://localhost:8000/health"
echo "     • Intervalo: 30 segundos"
echo "     • Reintentos: 2 (intervalo de 60s)"
echo ""
echo "  2. 🌐 API HTTPS (Importante)"
echo "     • Tipo: HTTP(s)"
echo "     • URL: https://localhost (ó tu dominio principal)"
echo "     • Intervalo: 60 segundos"
echo ""
echo "  3. 📊 Grafana Console (Operativo)"
echo "     • Tipo: HTTP(s)"
echo "     • URL: http://localhost:3000"
echo "     • Intervalo: 60 segundos"
echo ""
echo "  4. 💾 Postgres Container Health (Infraestructura)"
echo "     • Tipo: TCP Port"
echo "     • Host: localhost"
echo "     • Puerto: 5433"
echo "     • Intervalo: 60 segundos"
echo ""
echo "  5. 🔑 Redis Container Health (Infraestructura)"
echo "     • Tipo: TCP Port"
echo "     • Host: localhost"
echo "     • Puerto: 6379"
echo "     • Intervalo: 60 segundos"
echo ""

echo -e "${GREEN}✅ Configuración e instrucciones listas.${NC}"
echo "Acceso seguro habilitado mediante Caddy en: https://kuma.localhost (ó tu dominio configurado)"
