#!/bin/bash
# ═══════════════════════════════════════════════════════════════
# BlueMetrics v9.3.0 — Instalación de Tailscale
# ═══════════════════════════════════════════════════════════════
# Instala Tailscale VPN para acceso SSH seguro.
# Después de instalar, SSH solo será accesible vía Tailscale.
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

# Verificar que UFW está activo
if ! ufw status | grep -q "Status: active"; then
    log_warn "UFW no está activo. Es sumamente recomendable configurar el firewall primero."
    log_warn "Ejecuta: sudo ./scripts/setup-ufw.sh"
    read -p "¿Deseas continuar de todos modos? (s/N) " -n 1 -r
    echo
    [[ $REPLY =~ ^[Ss]$ ]] || exit 1
fi

# ── Instalar Tailscale ───────────────────────────────────────

log_info "Instalando Tailscale..."

if command -v tailscale &>/dev/null; then
    log_ok "Tailscale ya instalado: $(tailscale version)"
else
    curl -fsSL https://tailscale.com/install.sh | sh
    log_ok "Tailscale instalado: $(tailscale version)"
fi

# ── Iniciar Tailscale ────────────────────────────────────────

log_info "Iniciando Tailscale..."

if tailscale status &>/dev/null; then
    log_ok "Tailscale ya está conectado y corriendo"
    tailscale status
else
    echo ""
    echo "═══════════════════════════════════════════════════════"
    echo "  Conectando a Tailscale VPN"
    echo "═══════════════════════════════════════════════════════"
    echo ""
    echo "  Se mostrará un enlace interactivo en pantalla."
    echo "  Ábrelo en tu navegador y autoriza este servidor en tu red de Tailscale."
    echo ""
    
    tailscale up
    
    log_ok "Tailscale conectado exitosamente"
fi

# ── Obtener IP de Tailscale ──────────────────────────────────

TAILSCALE_IP=$(tailscale ip -4)

log_ok "IP de Tailscale asignada: $TAILSCALE_IP"

# ── Configurar UFW para SSH solo vía Tailscale ───────────────

log_info "Configurando UFW para SSH solo vía Tailscale..."

# Eliminar regla de SSH público
if ufw status | grep -q "22/tcp.*ALLOW IN.*Anywhere"; then
    ufw delete allow 22/tcp
    log_info "Regla de SSH público (puerto 22) eliminada"
fi

# Permitir SSH solo en interfaz tailscale0
ufw allow in on tailscale0 to any port 22 comment "SSH solo vía Tailscale"

log_ok "Cortafuegos configurado: SSH restringido a la VPN"

# ── Mostrar estado final ─────────────────────────────────────

echo ""
echo "═══════════════════════════════════════════════════════"
echo -e "${GREEN}  ✅ TAILSCALE CONFIGURADO EXITOSAMENTE${NC}"
echo "═══════════════════════════════════════════════════════"
echo ""
echo "  IP de Tailscale: $TAILSCALE_IP"
echo ""
echo "  Acceso SSH Seguro:"
echo "    Desde cualquier equipo de tu red Tailscale con la app instalada:"
echo "      ssh tu_usuario@$TAILSCALE_IP"
echo ""
echo "  Estado del Firewall (UFW):"
ufw status verbose
echo ""
echo -e "${YELLOW}  ⚠️  RECOMENDACIONES IMPORTANTES:${NC}"
echo "    1. Descarga e instala Tailscale en tu máquina local: https://tailscale.com/download"
echo "    2. Conéctate por SSH usando la IP virtual ($TAILSCALE_IP)"
echo "    3. El puerto 22 público del servidor está completamente CERRADO a internet"
echo ""
echo "  Comandos útiles:"
echo "    tailscale status     # Listar equipos de la red"
echo "    tailscale ip -4      # Ver tu IP privada"
echo "    tailscale down       # Desconectar temporalmente de la VPN"
echo ""
echo "═══════════════════════════════════════════════════════"
