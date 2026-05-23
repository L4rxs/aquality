#!/bin/bash
# ═══════════════════════════════════════════════════════════════
# BlueMetrics v9.3.0 — Configuración de UFW
# ═══════════════════════════════════════════════════════════════
# Configura UFW con política restrictiva:
#   - Default: DENY ALL INCOMING
#   - Allow: 80/tcp (HTTP → Caddy)
#   - Allow: 443/tcp (HTTPS → Caddy)
#   - Allow: SSH solo vía Tailscale (después de instalar Tailscale)
# ═══════════════════════════════════════════════════════════════

set -e

GREEN='\033[0;32m'
RED='\033[0;31m'
YELLOW='\033[1;33m'
CYAN='\033[0;36m'
NC='\033[0m'

log_info() { echo -e "${CYAN}[INFO]${NC} $1"; }
log_ok() { echo -e "${GREEN}[OK]${NC} $1"; }
log_warn() { echo -e "${YELLOW}[WARN]${NC} $1"; }
log_error() { echo -e "${RED}[ERROR]${NC} $1"; }

# ── Validaciones ─────────────────────────────────────────────

if [ "$EUID" -ne 0 ]; then
    log_error "Este script debe ejecutarse como root (usa sudo)"
    exit 1
fi

if ! command -v ufw &>/dev/null; then
    log_info "Instalando UFW..."
    apt-get update -qq
    apt-get install -y -qq ufw
fi

# ── Advertencia crítica ──────────────────────────────────────

echo ""
echo -e "${YELLOW}═══════════════════════════════════════════════════════${NC}"
echo -e "${YELLOW}  ⚠️  ADVERTENCIA CRÍTICA DE CORTAFUEGOS (UFW)${NC}"
echo -e "${YELLOW}═══════════════════════════════════════════════════════${NC}"
echo ""
echo "  Este script configurará UFW con política restrictiva."
echo "  Una vez activado, SOLO estos puertos estarán abiertos:"
echo ""
echo "    • 80/tcp  (HTTP → Caddy)"
echo "    • 443/tcp (HTTPS → Caddy)"
echo "    • 22/tcp  (SSH temporal, se cerrará con Tailscale)"
echo ""
echo "  Si estás conectado por SSH y activas UFW sin permitir"
echo "  el puerto 22, PERDERÁS ACCESO al servidor."
echo ""
read -p "  ¿Continuar? (escribe 'SI' para confirmar): " CONFIRM

if [ "$CONFIRM" != "SI" ]; then
    log_info "Configuración cancelada"
    exit 0
fi

# ── Configurar reglas ────────────────────────────────────────

log_info "Configurando reglas de UFW..."

# Resetear reglas anteriores
ufw --force reset

# Política por defecto
ufw default deny incoming
ufw default allow outgoing

# Permitir HTTP/HTTPS (para Caddy)
ufw allow 80/tcp comment "HTTP → Caddy redirige a HTTPS"
ufw allow 443/tcp comment "HTTPS producción (Caddy)"

# Permitir SSH temporalmente (se cerrará después de configurar Tailscale)
ufw allow 22/tcp comment "SSH temporal (mover a Tailscale)"

log_ok "Reglas configuradas"

# ── Activar UFW ──────────────────────────────────────────────

log_info "Activando UFW..."

# Verificar que SSH está permitido antes de activar
if ! ufw status | grep -q "22/tcp.*ALLOW"; then
    log_error "Puerto 22 no está permitido en las reglas preparadas. Abortando activación por seguridad."
    exit 1
fi

ufw --force enable

log_ok "UFW activado"

# ── Mostrar estado ───────────────────────────────────────────

echo ""
echo "═══════════════════════════════════════════════════════"
echo -e "${GREEN}  ✅ UFW CONFIGURADO Y ACTIVADO${NC}"
echo "═══════════════════════════════════════════════════════"
echo ""
ufw status verbose
echo ""
echo "  Próximos pasos:"
echo "    1. Instala Tailscale: sudo ./scripts/setup-tailscale.sh"
echo "    2. Conéctate por SSH vía Tailscale"
echo "    3. Cierra puerto 22 público: sudo ufw delete allow 22/tcp"
echo ""
echo "═══════════════════════════════════════════════════════"
