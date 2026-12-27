#!/bin/bash
# ═══════════════════════════════════════════════════════════════
# Aquality v9.3.0 — Rotación de Credenciales
# ═══════════════════════════════════════════════════════════════
# Rota secretos de forma segura:
#   - SECRET_KEY (JWT)
#   - POSTGRES_PASSWORD
#   - GRAFANA_ADMIN_PASSWORD
#   - GRAFANA_BI_PASSWORD (rol de solo lectura de Grafana, E0c)
#   - REDIS_PASSWORD (Valkey, E0b)
# ═══════════════════════════════════════════════════════════════

set -e

GREEN='\033[0;32m'
RED='\033[0;31m'
YELLOW='\033[1;33m'
CYAN='\033[0;36m'
NC='\033[0m'

INSTALL_DIR="${INSTALL_DIR:-/opt/aquality}"
BACKUP_DIR="${BACKUP_DIR:-/var/backups/aquality}"

log_info() { echo -e "${CYAN}[INFO]${NC} $1"; }
log_ok() { echo -e "${GREEN}[OK]${NC} $1"; }
log_warn() { echo -e "${YELLOW}[WARN]${NC} $1"; }
log_error() { echo -e "${RED}[ERROR]${NC} $1"; }

# ── Adaptación Dinámica de Directorios ────────────────────────
if [ "$EUID" -ne 0 ]; then
    log_error "Este script debe ejecutarse como root (usa sudo)"
    exit 1
fi

if [ ! -d "$INSTALL_DIR" ] && [ -f "$(dirname "$0")/../.env" ]; then
    INSTALL_DIR=$(realpath "$(dirname "$0")/..")
    log_warn "Usando directorio local detectado: $INSTALL_DIR"
fi

if [ ! -f "$INSTALL_DIR/.env" ]; then
    log_error "Archivo .env no encontrado en $INSTALL_DIR"
    exit 1
fi

if [ ! -w "/var/backups" ] && [ -d "$INSTALL_DIR/backups" ]; then
    BACKUP_DIR=$(realpath "$INSTALL_DIR/backups")
    log_warn "Usando directorio local de backups: $BACKUP_DIR"
fi

# ── Advertencia ──────────────────────────────────────────────

echo ""
echo -e "${YELLOW}═══════════════════════════════════════════════════════${NC}"
echo -e "${YELLOW}  ⚠️  ROTACIÓN DE CREDENCIALES${NC}"
echo -e "${YELLOW}═══════════════════════════════════════════════════════${NC}"
echo ""
echo "  Este script rotará los siguientes secretos:"
echo "    • SECRET_KEY (JWT)"
echo "    • POSTGRES_PASSWORD"
echo "    • GRAFANA_ADMIN_PASSWORD"
echo "    • GRAFANA_BI_PASSWORD (lectura de Grafana)"
echo "    • REDIS_PASSWORD (Valkey)"
echo ""
echo "  Todos los usuarios activos deberán iniciar sesión de nuevo."
echo ""
read -p "  ¿Continuar? (escribe 'ROTAR' para confirmar): " CONFIRM

if [ "$CONFIRM" != "ROTAR" ]; then
    log_info "Rotación cancelada"
    exit 0
fi

# ── Backup de .env actual ────────────────────────────────────

log_info "Creando backup de .env..."

TIMESTAMP=$(date +%Y%m%d_%H%M%S)
mkdir -p "$BACKUP_DIR"
cp "$INSTALL_DIR/.env" "$BACKUP_DIR/.env.backup.$TIMESTAMP"
chmod 600 "$BACKUP_DIR/.env.backup.$TIMESTAMP"

log_ok "Backup creado: $BACKUP_DIR/.env.backup.$TIMESTAMP"

# ── Generar nuevos secretos ──────────────────────────────────

log_info "Generando nuevos secretos de alta entropía..."

NEW_SECRET_KEY=$(openssl rand -hex 32)
NEW_POSTGRES_PASSWORD=$(openssl rand -base64 32)
# Reemplazar caracteres problemáticos para URLs en PostgreSQL si los hay
NEW_POSTGRES_PASSWORD=$(echo "$NEW_POSTGRES_PASSWORD" | tr -d '/+=' | cut -c1-32)
NEW_REDIS_PASSWORD=$(openssl rand -hex 32)
NEW_GRAFANA_BI_PASSWORD=$(openssl rand -hex 32)
NEW_GRAFANA_PASSWORD=$(openssl rand -base64 24)
NEW_GRAFANA_PASSWORD=$(echo "$NEW_GRAFANA_PASSWORD" | tr -d '/+=' | cut -c1-24)

log_ok "Secretos generados"

# ── Actualizar .env ──────────────────────────────────────────

log_info "Actualizando .env..."

sed -i "s|^SECRET_KEY=.*|SECRET_KEY=$NEW_SECRET_KEY|" "$INSTALL_DIR/.env"
sed -i "s|^POSTGRES_PASSWORD=.*|POSTGRES_PASSWORD=$NEW_POSTGRES_PASSWORD|" "$INSTALL_DIR/.env"
sed -i "s|^GF_SECURITY_ADMIN_PASSWORD=.*|GF_SECURITY_ADMIN_PASSWORD=$NEW_GRAFANA_PASSWORD|" "$INSTALL_DIR/.env"
sed -i "s|^GRAFANA_ADMIN_PASSWORD=.*|GRAFANA_ADMIN_PASSWORD=$NEW_GRAFANA_PASSWORD|" "$INSTALL_DIR/.env"

# E0b: una instalación anterior puede no tener todavía la línea
if grep -q '^REDIS_PASSWORD=' "$INSTALL_DIR/.env"; then
    sed -i "s|^REDIS_PASSWORD=.*|REDIS_PASSWORD=$NEW_REDIS_PASSWORD|" "$INSTALL_DIR/.env"
else
    printf '\nREDIS_PASSWORD=%s\n' "$NEW_REDIS_PASSWORD" >> "$INSTALL_DIR/.env"
fi

# E0c: igual con la del rol de lectura de Grafana. El `init` la cambia en la base al arrancar
if grep -q '^GRAFANA_BI_PASSWORD=' "$INSTALL_DIR/.env"; then
    sed -i "s|^GRAFANA_BI_PASSWORD=.*|GRAFANA_BI_PASSWORD=$NEW_GRAFANA_BI_PASSWORD|" "$INSTALL_DIR/.env"
else
    printf '\nGRAFANA_BI_PASSWORD=%s\n' "$NEW_GRAFANA_BI_PASSWORD" >> "$INSTALL_DIR/.env"
fi

# Actualizar DATABASE_URL y DATABASE_URL_HOST dinámicamente manteniendo el usuario
sed -i "s|postgresql://\([^:]*\):[^@]*@|postgresql://\1:$NEW_POSTGRES_PASSWORD@|g" "$INSTALL_DIR/.env"

log_ok ".env actualizado correctamente"

# ── Reiniciar servicios ──────────────────────────────────────

log_info "Reiniciando contenedores de Docker..."

cd "$INSTALL_DIR"

# Detectar qué docker-compose está en uso
if [ -f "docker-compose.prod.yml" ]; then
    docker compose -f docker-compose.prod.yml down
    docker compose -f docker-compose.prod.yml up -d
else
    docker compose down
    docker compose up -d
fi

log_ok "Servicios reiniciados con éxito"

# ── Mostrar nuevas credenciales ──────────────────────────────

echo ""
echo "═══════════════════════════════════════════════════════"
echo -e "${GREEN}  ✅ ROTACIÓN DE CREDENCIALES COMPLETADA${NC}"
echo "═══════════════════════════════════════════════════════"
echo ""
echo -e "${YELLOW}  🔐 NUEVAS CREDENCIALES (GUARDAR EN LUGAR SEGURO):${NC}"
echo ""
echo "  SECRET_KEY:                 $NEW_SECRET_KEY"
echo "  POSTGRES_PASSWORD:          $NEW_POSTGRES_PASSWORD"
echo "  GRAFANA_ADMIN_PASSWORD:     $NEW_GRAFANA_PASSWORD"
echo "  REDIS_PASSWORD:             en el .env (solo la usa la plataforma)"
echo "  GRAFANA_BI_PASSWORD:        en el .env (solo la usa la plataforma)"
echo ""
