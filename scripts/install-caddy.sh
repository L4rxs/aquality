#!/bin/bash
# ═══════════════════════════════════════════════════════════════
# Aquality v9.3.0 — Instalador de Caddy
# ═══════════════════════════════════════════════════════════════
# Instala Caddy como paquete del sistema (NO Docker).
# Configura Caddyfile y servicio systemd.
# ═══════════════════════════════════════════════════════════════

set -e

GREEN='\033[0;32m'
RED='\033[0;31m'
YELLOW='\033[1;33m'
CYAN='\033[0;36m'
NC='\033[0m'

log_info() { echo -e "${CYAN}[INFO]${NC} $1"; }
log_ok() { echo -e "${GREEN}[OK]${NC} $1"; }
log_error() { echo -e "${RED}[ERROR]${NC} $1"; }

# ── Validaciones ─────────────────────────────────────────────

if [ "$EUID" -ne 0 ]; then
    log_error "Este script debe ejecutarse como root (usa sudo)"
    exit 1
fi

if [ ! -f "Caddyfile" ]; then
    log_error "Caddyfile no encontrado en el directorio actual"
    exit 1
fi

if [ ! -f ".env.caddy" ]; then
    log_error ".env.caddy no encontrado en el directorio actual"
    exit 1
fi

# ── Instalar Caddy ───────────────────────────────────────────

log_info "Instalando Caddy..."

if command -v caddy &>/dev/null; then
    log_ok "Caddy ya instalado: $(caddy version)"
else
    # Agregar repositorio oficial de Caddy
    apt-get update -qq
    apt-get install -y -qq debian-keyring debian-archive-keyring apt-transport-https curl
    
    curl -1sLf 'https://dl.cloudsmith.io/public/caddy/stable/gpg.key' | \
        gpg --dearmor -o /usr/share/keyrings/caddy-stable-archive-keyring.gpg
    
    curl -1sLf 'https://dl.cloudsmith.io/public/caddy/stable/debian.deb.txt' | \
        tee /etc/apt/sources.list.d/caddy-stable.list
    
    apt-get update -qq
    apt-get install -y -qq caddy
    
    log_ok "Caddy instalado: $(caddy version)"
fi

# ── Configurar Caddyfile ─────────────────────────────────────

log_info "Configurando Caddyfile..."

# Backup del Caddyfile anterior (si existe)
if [ -f /etc/caddy/Caddyfile ]; then
    cp /etc/caddy/Caddyfile /etc/caddy/Caddyfile.backup.$(date +%Y%m%d_%H%M%S)
    log_info "Backup creado: /etc/caddy/Caddyfile.backup.*"
fi

# Copiar nuevo Caddyfile (+ subdominios administrativos opcionales)
cp Caddyfile /etc/caddy/Caddyfile
chown root:caddy /etc/caddy/Caddyfile
chmod 644 /etc/caddy/Caddyfile
mkdir -p /etc/caddy/admin
cp caddy/admin/*.caddy /etc/caddy/admin/ 2>/dev/null || true
# Caddy en el host: los servicios del compose se publican en 127.0.0.1
grep -q '^API_UPSTREAM=' .env.caddy || echo 'API_UPSTREAM=localhost:8000' >> .env.caddy
grep -q '^FRONT_UPSTREAM=' .env.caddy || echo 'FRONT_UPSTREAM=localhost:3002' >> .env.caddy

# E0b: la API solo cree la IP del cliente que le informa una dirección de FORWARDED_ALLOW_IPS.
# Desde el host llega como la puerta de enlace de la red de compose, no como el Caddy del compose.
if ! grep -q '^FORWARDED_ALLOW_IPS=.' .env 2>/dev/null; then
    log_info "Defina FORWARDED_ALLOW_IPS en el .env con la puerta de enlace de la red de la API:"
    log_info "  docker network inspect aquality_default -f '{{(index .IPAM.Config 0).Gateway}}'"
    log_info "Sin eso, access_logs y el límite de intentos verán una sola IP para todos los usuarios."
fi

log_ok "Caddyfile configurado"

# ── Configurar variables de entorno ──────────────────────────

log_info "Configurando variables de entorno..."

# Crear directorio para variables de Caddy
mkdir -p /etc/caddy

# Copiar .env.caddy
cp .env.caddy /etc/caddy/.env
chown root:caddy /etc/caddy/.env
chmod 640 /etc/caddy/.env

# Configurar systemd para cargar variables
mkdir -p /etc/systemd/system/caddy.service.d

cat > /etc/systemd/system/caddy.service.d/override.conf << 'EOF'
[Service]
EnvironmentFile=/etc/caddy/.env
EOF

systemctl daemon-reload

log_ok "Variables de entorno configuradas"

# ── Crear directorio de logs ─────────────────────────────────

log_info "Creando directorio de logs..."

mkdir -p /var/log/caddy
chown caddy:caddy /var/log/caddy
chmod 755 /var/log/caddy

log_ok "Directorio de logs creado"

# ── Generar hashes bcrypt ────────────────────────────────────

log_info "Generando hashes bcrypt para BasicAuth..."

echo ""
echo "═══════════════════════════════════════════════════════"
echo "  Generación de Hashes Bcrypt"
echo "═══════════════════════════════════════════════════════"
echo ""

# Grafana
read -p "Password para Grafana admin: " -s GRAFANA_PASS
echo ""
GRAFANA_HASH=$(caddy hash-password --plaintext "$GRAFANA_PASS")
echo -e "${GREEN}Hash Grafana:${NC} $GRAFANA_HASH"

# Kuma
read -p "Password para Kuma admin: " -s KUMA_PASS
echo ""
KUMA_HASH=$(caddy hash-password --plaintext "$KUMA_PASS")
echo -e "${GREEN}Hash Kuma:${NC} $KUMA_HASH"

# MLflow
read -p "Password para MLflow admin: " -s MLFLOW_PASS
echo ""
MLFLOW_HASH=$(caddy hash-password --plaintext "$MLFLOW_PASS")
echo -e "${GREEN}Hash MLflow:${NC} $MLFLOW_HASH"

# Actualizar .env con hashes
sed -i "s|^GRAFANA_ADMIN_HASH=.*|GRAFANA_ADMIN_HASH=$GRAFANA_HASH|" /etc/caddy/.env
sed -i "s|^KUMA_ADMIN_HASH=.*|KUMA_ADMIN_HASH=$KUMA_HASH|" /etc/caddy/.env
sed -i "s|^MLFLOW_ADMIN_HASH=.*|MLFLOW_ADMIN_HASH=$MLFLOW_HASH|" /etc/caddy/.env

log_ok "Hashes bcrypt generados y guardados"

# ── Configurar dominio ───────────────────────────────────────

log_info "Configurando dominio..."

echo ""
echo "═══════════════════════════════════════════════════════"
echo "  Configuración de Dominio"
echo "═══════════════════════════════════════════════════════"
echo ""
echo "Opciones:"
echo "  1) Desarrollo local (localhost, CA interna)"
echo "  2) Producción (dominio real con Let's Encrypt)"
echo ""
read -p "Selecciona opción (1/2): " DOMAIN_OPTION

case $DOMAIN_OPTION in
    1)
        DOMAIN="localhost"
        sed -i "s|^DOMAIN=.*|DOMAIN=$DOMAIN|" /etc/caddy/.env
        # Habilitar CA interna
        sed -i 's|# local_certs|local_certs|' /etc/caddy/Caddyfile
        log_ok "Dominio configurado: $DOMAIN (CA interna)"
        ;;
    2)
        read -p "Ingresa el dominio (ej: aquality.empresa.com): " DOMAIN
        sed -i "s|^DOMAIN=.*|DOMAIN=$DOMAIN|" /etc/caddy/.env
        log_ok "Dominio configurado: $DOMAIN (Let's Encrypt)"
        ;;
    *)
        log_error "Opción inválida"
        exit 1
        ;;
esac

# ── Iniciar servicio ─────────────────────────────────────────

log_info "Iniciando servicio Caddy..."

systemctl enable caddy
systemctl restart caddy

sleep 3

if systemctl is-active --quiet caddy; then
    log_ok "Caddy está corriendo"
else
    log_error "Caddy no inició correctamente"
    journalctl -u caddy --no-pager -n 20
    exit 1
fi

# ── Validación final ─────────────────────────────────────────

log_info "Validando instalación..."

echo ""
echo "═══════════════════════════════════════════════════════"
echo -e "${GREEN}  ✅ INSTALACIÓN DE CADDY COMPLETADA${NC}"
echo "═══════════════════════════════════════════════════════"
echo ""
echo "  Dominio: $DOMAIN"
echo ""
echo "  Accesos:"
echo "    API:     https://$DOMAIN"
echo "    Grafana: https://grafana.$DOMAIN"
echo "    Kuma:    https://kuma.$DOMAIN"
echo "    MLflow:  https://mlflow.$DOMAIN"
echo ""
echo "  Archivos de configuración:"
echo "    Caddyfile: /etc/caddy/Caddyfile"
echo "    Variables: /etc/caddy/.env"
echo "    Logs:      /var/log/caddy/"
echo ""
echo "  Comandos útiles:"
echo "    sudo systemctl status caddy"
echo "    sudo systemctl restart caddy"
echo "    sudo journalctl -u caddy -f"
echo "    sudo caddy reload --config /etc/caddy/Caddyfile"
echo ""

if [ "$DOMAIN" = "localhost" ]; then
    echo -e "${YELLOW}  ⚠️  NOTA: CA interna auto-firmada${NC}"
    echo "  Para confiar en el certificado:"
    echo "    caddy trust"
    echo ""
fi

echo "═══════════════════════════════════════════════════════"
