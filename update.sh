#!/bin/bash
# ═══════════════════════════════════════════════════════════════
# BlueMetrics v9.2.0 — Script de Actualización
# ═══════════════════════════════════════════════════════════════
# Actualiza BlueMetrics a una nueva versión desde GHCR.
# Incluye backup automático y capacidad de rollback.
#
# Uso:
#   sudo ./update.sh                    # Actualiza a última versión estable
#   sudo ./update.sh v9.2.0             # Actualiza a versión específica
#   sudo ./update.sh --rollback         # Revierte a versión anterior
# ═══════════════════════════════════════════════════════════════

set -e

# ── Colores y utilidades ─────────────────────────────────────
GREEN='\033[0;32m'
RED='\033[0;31m'
YELLOW='\033[1;33m'
CYAN='\033[0;36m'
BLUE='\033[0;34m'
NC='\033[0m'

INSTALL_DIR="/opt/bluemetrics"
BACKUP_DIR="/var/backups/bluemetrics"
CURRENT_VERSION_FILE="$INSTALL_DIR/.current_version"
PREVIOUS_VERSION_FILE="$INSTALL_DIR/.previous_version"
IMAGE_PATH="ghcr.io/l4rxs/bluemetrics/api"

log_info() { echo -e "${BLUE}[INFO]${NC} $1"; }
log_ok() { echo -e "${GREEN}[OK]${NC} $1"; }
log_warn() { echo -e "${YELLOW}[WARN]${NC} $1"; }
log_error() { echo -e "${RED}[ERROR]${NC} $1"; }

banner() {
    echo ""
    echo -e "${CYAN}═══════════════════════════════════════════════════════${NC}"
    echo -e "${CYAN}  BlueMetrics — Actualizador de Producción${NC}"
    echo -e "${CYAN}═══════════════════════════════════════════════════════${NC}"
    echo ""
}

# ── Validaciones iniciales ───────────────────────────────────

check_root() {
    if [ "$EUID" -ne 0 ]; then
        log_error "Este script debe ejecutarse como root (usa sudo)"
        exit 1
    fi
}

check_installation() {
    if [ ! -d "$INSTALL_DIR" ]; then
        log_error "BlueMetrics no está instalado en $INSTALL_DIR"
        log_info "Ejecuta primero el instalador: sudo ./install.sh"
        exit 1
    fi
    
    if [ ! -f "$INSTALL_DIR/docker-compose.prod.yml" ]; then
        log_error "docker-compose.prod.yml no encontrado en $INSTALL_DIR"
        exit 1
    fi
}

get_current_version() {
    if [ -f "$CURRENT_VERSION_FILE" ]; then
        cat "$CURRENT_VERSION_FILE"
    else
        # Intentar obtener desde .env
        grep -oP 'VERSION=\K[0-9.]+' "$INSTALL_DIR/.env" 2>/dev/null || echo "9.1.0"
    fi
}

# ── Backup antes de actualizar ───────────────────────────────

create_backup() {
    local version=$1
    local timestamp=$(date +%Y%m%d_%H%M%S)
    local backup_path="$BACKUP_DIR/pre-update_${version}_${timestamp}"
    
    log_info "Creando backup de seguridad de la versión $version..."
    
    mkdir -p "$backup_path"
    
    # Backup de base de datos
    log_info "  • Dump de PostgreSQL..."
    if docker ps --format '{{.Names}}' | grep -q "^bm_postgres$"; then
        docker exec bm_postgres pg_dump -U bluemetrics_user bluemetrics > "$backup_path/database.sql"
        log_ok "    PostgreSQL dump guardado"
    else
        log_warn "    bm_postgres no corriendo. Omitiendo dump"
    fi
    
    # Backup de configuración
    log_info "  • Respaldando configuración..."
    cp "$INSTALL_DIR/.env" "$backup_path/.env" 2>/dev/null || true
    cp "$INSTALL_DIR/docker-compose.prod.yml" "$backup_path/docker-compose.prod.yml"
    
    # Backup de volúmenes críticos
    log_info "  • Respaldando volumen de modelos EPANET..."
    if docker volume inspect gemelo-hidraulico_epanet_modelos &>/dev/null; then
        docker run --rm \
            -v gemelo-hidraulico_epanet_modelos:/source:ro \
            -v "$backup_path":/backup \
            alpine tar czf /backup/epanet_modelos.tar.gz -C /source . || true
        log_ok "    Modelos EPANET respaldados"
    else
        log_warn "    Volumen epanet_modelos no encontrado. Omitiendo"
    fi
    
    # Guardar metadata
    echo "$version" > "$backup_path/version.txt"
    echo "$timestamp" > "$backup_path/timestamp.txt"
    
    log_ok "Backup creado exitosamente en: $backup_path"
    echo "$backup_path" > "$INSTALL_DIR/.last_backup_path"
}

# ── Rollback ─────────────────────────────────────────────────

rollback() {
    if [ ! -f "$PREVIOUS_VERSION_FILE" ]; then
        log_error "No hay ninguna versión anterior registrada para efectuar el rollback"
        exit 1
    fi
    
    local previous_version=$(cat "$PREVIOUS_VERSION_FILE")
    log_warn "Revirtiendo a versión anterior: $previous_version..."
    
    # Detener servicios actuales
    log_info "Deteniendo servicios activos..."
    cd "$INSTALL_DIR"
    docker compose -f docker-compose.prod.yml down
    
    # Restaurar imagen anterior
    log_info "Descargando imagen Docker de versión anterior $previous_version..."
    docker pull "$IMAGE_PATH:$previous_version"
    
    # Actualizar .env
    sed -i "s/^VERSION=.*/VERSION=$previous_version/" .env
    
    # Levantar servicios
    log_info "Restaurando servicios..."
    docker compose -f docker-compose.prod.yml up -d
    
    # Actualizar archivos de versión
    echo "$previous_version" > "$CURRENT_VERSION_FILE"
    rm -f "$PREVIOUS_VERSION_FILE"
    
    log_ok "═══════════════════════════════════════════════════════"
    log_ok "  ✅ ROLLBACK COMPLETADO A VERSIÓN $previous_version"
    log_ok "═══════════════════════════════════════════════════════"
}

# ── Actualización ───────────────────────────────────────────

update_to_version() {
    local target_version=$1
    
    # Limpiar prefijo 'v' si viene
    target_version=${target_version#v}
    
    if [ "$target_version" = "latest" ]; then
        log_info "Consultando última versión estable liberada en GitHub..."
        # Obtener último tag desde GitHub API
        local github_release
        github_release=$(curl -s https://api.github.com/repos/l4rxs/bluemetrics/releases/latest)
        
        target_version=$(echo "$github_release" | jq -r '.tag_name' 2>/dev/null || echo "")
        target_version=${target_version#v}
        
        if [ -z "$target_version" ] || [ "$target_version" = "null" ]; then
            log_error "No se pudo obtener la última versión estable desde GitHub"
            exit 1
        fi
        log_info "Última versión estable detectada: $target_version"
    fi
    
    local current_version=$(get_current_version)
    
    if [ "$current_version" = "$target_version" ]; then
        log_warn "Ya te encuentras en la versión de release $target_version. No requiere actualización"
        exit 0
    fi
    
    log_info "Actualizando sistema de v$current_version a v$target_version..."
    
    # Crear backup
    create_backup "$current_version"
    
    # Guardar versión anterior para rollback
    echo "$current_version" > "$PREVIOUS_VERSION_FILE"
    
    # Detener servicios
    log_info "Deteniendo contenedores actuales..."
    cd "$INSTALL_DIR"
    docker compose -f docker-compose.prod.yml down
    
    # Pull nueva imagen
    log_info "Descargando imagen de producción $target_version desde GHCR..."
    if ! docker pull "$IMAGE_PATH:$target_version"; then
        log_error "No se pudo descargar la imagen $IMAGE_PATH:$target_version"
        log_warn "Iniciando rollback automático preventivo..."
        rollback
        exit 1
    fi
    
    # Actualizar .env
    sed -i "s/^VERSION=.*/VERSION=$target_version/" .env
    
    # Levantar base de datos y correr migraciones
    log_info "Actualizando esquema de base de datos..."
    docker compose -f docker-compose.prod.yml up -d postgres
    
    # Esperar PostgreSQL
    for i in {1..30}; do
        if docker exec bm_postgres pg_isready -U bluemetrics_user -d bluemetrics &>/dev/null; then
            break
        fi
        sleep 1
    done
    
    # Ejecutar migraciones
    if ! bash scripts/run-migrations.sh; then
        log_error "Fallo al ejecutar las migraciones de base de datos"
        log_warn "Iniciando rollback automático preventivo..."
        rollback
        exit 1
    fi
    
    # Levantar todos los servicios actualizados
    log_info "Levantando el resto de servicios actualizados..."
    docker compose -f docker-compose.prod.yml up -d
    
    # Esperar inicio
    log_info "Esperando inicialización de servicios (30s)..."
    sleep 30
    
    # Validar con doctor.sh
    log_info "Corriendo suite de diagnóstico de doctor.sh..."
    if bash scripts/doctor.sh; then
        echo "$target_version" > "$CURRENT_VERSION_FILE"
        log_ok "═══════════════════════════════════════════════════════"
        log_ok "  ✅ ACTUALIZACIÓN EXITOSA: v$current_version ➔ v$target_version"
        log_ok "═══════════════════════════════════════════════════════"
    else
        log_error "La validación post-despliegue del doctor.sh ha fallado"
        log_warn "El sistema puede estar inestable."
        log_warn "Para revertir la instalación inmediatamente, ejecuta:"
        log_warn "  sudo ./update.sh --rollback"
        exit 1
    fi
}

# ── Flujo principal ──────────────────────────────────────────

main() {
    banner
    check_root
    check_installation
    
    case "${1:-}" in
        --rollback)
            rollback
            ;;
        --help|-h)
            echo "Uso: sudo ./update.sh [VERSIÓN|--rollback]"
            echo ""
            echo "Opciones:"
            echo "  (sin args)      Actualiza a última versión estable desde GitHub"
            echo "  v9.2.0          Actualiza a la versión semántica especificada"
            echo "  --rollback      Revierte a la versión anterior"
            echo "  --help          Muestra este menú de ayuda"
            ;;
        *)
            local version=${1:-latest}
            update_to_version "$version"
            ;;
    esac
}

main "$@"
