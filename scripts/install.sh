#!/bin/bash
# ═══════════════════════════════════════════════════════════════
# BlueMetrics v9.0.0 — Instalador One-Click
# ═══════════════════════════════════════════════════════════════
# Instala BlueMetrics en servidor Ubuntu 22.04 LTS virgen.
# 
# Uso:
#   chmod +x install.sh
#   sudo ./install.sh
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
DATA_DIR="/var/lib/bluemetrics"
BACKUP_DIR="/var/backups/bluemetrics"
LOG_DIR="/var/log/bluemetrics"
BM_USER="bluemetrics"
VERSION="9.0.0"
UPDATE_MODE=false

log_info() { echo -e "${BLUE}[INFO]${NC} $1"; }
log_ok() { echo -e "${GREEN}[OK]${NC} $1"; }
log_warn() { echo -e "${YELLOW}[WARN]${NC} $1"; }
log_error() { echo -e "${RED}[ERROR]${NC} $1"; }

banner() {
    echo ""
    echo -e "${CYAN}═══════════════════════════════════════════════════════${NC}"
    echo -e "${CYAN}  BlueMetrics v${VERSION} — Instalador${NC}"
    echo -e "${CYAN}  Gemelo Digital Hidráulico para Utilities de Agua${NC}"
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

check_os() {
    if [ ! -f /etc/os-release ]; then
        log_error "No se puede detectar el sistema operativo"
        exit 1
    fi
    
    source /etc/os-release
    
    if [ "$ID" != "ubuntu" ]; then
        log_error "Solo Ubuntu es soportado. Detectado: $ID"
        exit 1
    fi
    
    if [[ "$VERSION_ID" != "22.04"* ]] && [[ "$VERSION_ID" != "24.04"* ]]; then
        log_warn "Ubuntu $VERSION_ID detectado. Recomendado: 22.04 LTS"
        read -p "¿Continuar de todos modos? (s/N) " -n 1 -r
        echo
        [[ $REPLY =~ ^[Ss]$ ]] || exit 1
    fi
    
    log_ok "Sistema operativo: $PRETTY_NAME"
}

check_resources() {
    log_info "Verificando recursos del sistema..."
    
    # RAM
    TOTAL_RAM_MB=$(free -m | awk '/^Mem:/{print $2}')
    if [ "$TOTAL_RAM_MB" -lt 8000 ]; then
        log_warn "RAM: ${TOTAL_RAM_MB}MB (recomendado: 8GB+)"
    else
        log_ok "RAM: ${TOTAL_RAM_MB}MB"
    fi
    
    # CPU
    CPU_CORES=$(nproc)
    if [ "$CPU_CORES" -lt 4 ]; then
        log_warn "CPU: ${CPU_CORES} cores (recomendado: 4+)"
    else
        log_ok "CPU: ${CPU_CORES} cores"
    fi
    
    # Disco
    AVAILABLE_GB=$(df -BG / | tail -1 | awk '{print $4}' | sed 's/G//')
    if [ "$AVAILABLE_GB" -lt 20 ]; then
        log_error "Disponible: ${AVAILABLE_GB}GB (mínimo: 20GB)"
        exit 1
    else
        log_ok "Disco disponible: ${AVAILABLE_GB}GB"
    fi
}

check_existing_installation() {
    if [ -d "$INSTALL_DIR" ] || docker ps -a --format '{{.Names}}' | grep -q "^bm_"; then
        log_warn "Instalación previa detectada"
        echo ""
        echo "Opciones:"
        echo "  1) Cancelar instalación"
        echo "  2) Desinstalar y reinstalar (PIERDE DATOS)"
        echo "  3) Actualizar instalación existente (conserva datos)"
        echo ""
        read -p "Selecciona opción (1/2/3): " -n 1 -r
        echo
        
        case $REPLY in
            1)
                log_info "Instalación cancelada"
                exit 0
                ;;
            2)
                log_warn "Desinstalando versión previa..."
                if [ -f "$INSTALL_DIR/uninstall.sh" ]; then
                    bash "$INSTALL_DIR/uninstall.sh" --force
                else
                    # Desinstalación manual
                    docker compose -f "$INSTALL_DIR/docker-compose.prod.yml" down -v --remove-orphans 2>/dev/null || true
                    rm -rf "$INSTALL_DIR"
                fi
                ;;
            3)
                log_info "Modo actualización (conserva datos)"
                UPDATE_MODE=true
                ;;
            *)
                log_error "Opción inválida"
                exit 1
                ;;
        esac
    fi
}

# ── Instalación de dependencias ──────────────────────────────

install_docker() {
    if command -v docker &>/dev/null; then
        log_ok "Docker ya instalado: $(docker --version)"
        return
    fi
    
    log_info "Instalando Docker..."
    
    # Actualizar paquetes
    apt-get update -qq
    
    # Instalar prerequisitos
    apt-get install -y -qq \
        ca-certificates \
        curl \
        gnupg \
        lsb-release
    
    # Agregar GPG key de Docker
    install -m 0755 -d /etc/apt/keyrings
    curl -fsSL https://download.docker.com/linux/ubuntu/gpg | \
        gpg --dearmor -o /etc/apt/keyrings/docker.gpg
    chmod a+r /etc/apt/keyrings/docker.gpg
    
    # Agregar repositorio
    echo \
      "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.gpg] \
      https://download.docker.com/linux/ubuntu \
      $(lsb_release -cs) stable" | \
      tee /etc/apt/sources.list.d/docker.list > /dev/null
    
    # Instalar Docker
    apt-get update -qq
    apt-get install -y -qq \
        docker-ce \
        docker-ce-cli \
        containerd.io \
        docker-buildx-plugin \
        docker-compose-plugin
    
    # Iniciar servicio
    systemctl enable docker
    systemctl start docker
    
    log_ok "Docker instalado: $(docker --version)"
    log_ok "Docker Compose: $(docker compose version)"
}

install_utilities() {
    log_info "Instalando utilidades del sistema..."
    
    apt-get update -qq
    apt-get install -y -qq \
        git \
        curl \
        wget \
        jq \
        openssl \
        htop \
        net-tools \
        ufw
    
    log_ok "Utilidades instaladas"
}

# ── Configuración del sistema ────────────────────────────────

create_user() {
    if id "$BM_USER" &>/dev/null; then
        log_ok "Usuario $BM_USER ya existe"
    else
        log_info "Creando usuario $BM_USER..."
        useradd -r -m -s /bin/bash "$BM_USER"
        usermod -aG docker "$BM_USER"
        log_ok "Usuario $BM_USER creado y agregado al grupo docker"
    fi
}

create_directories() {
    log_info "Creando directorios del sistema..."
    
    mkdir -p "$INSTALL_DIR"
    mkdir -p "$DATA_DIR"
    mkdir -p "$BACKUP_DIR"
    mkdir -p "$LOG_DIR"
    
    # Directorios específicos del sistema
    mkdir -p "$INSTALL_DIR/scripts"
    mkdir -p "$INSTALL_DIR/sql"
    mkdir -p "$INSTALL_DIR/docs"
    
    log_ok "Directorios creados"
}

# ── Despliegue de BlueMetrics ────────────────────────────────

deploy_bluemetrics() {
    log_info "Desplegando BlueMetrics v${VERSION}..."
    
    # Copiar archivos desde el directorio actual al directorio de instalación
    # Esto asume que el script se ejecuta en el directorio raíz del código fuente
    cp -r docker-compose.prod.yml Dockerfile.prod .dockerignore .env.example install.sh uninstall.sh "$INSTALL_DIR/"
    cp -r scripts/* "$INSTALL_DIR/scripts/"
    cp -r sql/* "$INSTALL_DIR/sql/"
    # F9: migraciones con Alembic
    cp -r alembic alembic.ini "$INSTALL_DIR/"
    
    # Copiar docs si existen
    if [ -d "docs" ]; then
        cp -r docs/* "$INSTALL_DIR/docs/" 2>/dev/null || true
    fi
    
    cd "$INSTALL_DIR"
    
    # Generar .env si no existe
    if [ ! -f ".env" ]; then
        log_info "Generando archivo .env..."
        cp .env.example .env
        
        # Generar valores seguros
        POSTGRES_PASSWORD=$(openssl rand -base64 32 | tr -d "=+/" | cut -c1-32)
        SECRET_KEY=$(openssl rand -hex 32)
        GRAFANA_PASSWORD=$(openssl rand -base64 24 | tr -d "=+/" | cut -c1-24)
        
        # Reemplazar placeholders en .env
        sed -i "s|GENERAR_CON_OPENSSL_RAND_BASE64_32|${POSTGRES_PASSWORD}|g" .env
        sed -i "s|GENERAR_CON_OPENSSL_RAND_HEX_32|${SECRET_KEY}|g" .env
        
        # Grafana tiene su propio placeholder
        sed -i "/GRAFANA_ADMIN_PASSWORD=/s|GENERAR_CON_OPENSSL_RAND_BASE64_32|${GRAFANA_PASSWORD}|g" .env
        
        log_ok ".env generado con valores seguros"
    fi
    
    # Aplicar permisos restrictivos
    chmod 600 .env
    chown -R "$BM_USER":"$BM_USER" "$INSTALL_DIR"
    chown -R "$BM_USER":"$BM_USER" "$DATA_DIR"
    chown -R "$BM_USER":"$BM_USER" "$BACKUP_DIR"
    chown -R "$BM_USER":"$BM_USER" "$LOG_DIR"
    
    # Construir imágenes Docker
    log_info "Construyendo imágenes Docker (puede tardar 5-10 min)..."
    docker compose -f docker-compose.prod.yml build
    
    # Levantar servicios
    log_info "Levantando servicios en segundo plano..."
    docker compose -f docker-compose.prod.yml up -d
    
    # Esperar a que PostgreSQL esté listo
    log_info "Esperando a que PostgreSQL esté listo..."
    for i in {1..60}; do
        if docker exec bm_postgres pg_isready -U bluemetrics_user -d bluemetrics &>/dev/null; then
            log_ok "PostgreSQL listo"
            break
        fi
        if [ $i -eq 60 ]; then
            log_error "Timeout: PostgreSQL no respondió en 60 segundos"
            exit 1
        fi
        sleep 1
    done
    
    # Ejecutar migraciones
    log_info "Ejecutando migraciones..."
    bash scripts/run-migrations.sh
    
    # Ejecutar seed (solo si no es actualización)
    if [ "$UPDATE_MODE" != "true" ]; then
        log_info "Ejecutando seed inicial..."
        bash scripts/seed-initial.sh 2>&1 | tee "$INSTALL_DIR/credentials.txt"
        chmod 600 "$INSTALL_DIR/credentials.txt"
        chown "$BM_USER":"$BM_USER" "$INSTALL_DIR/credentials.txt"
    fi
    
    log_ok "BlueMetrics desplegado correctamente"
}

# ── Configuración de systemd ─────────────────────────────────

setup_systemd() {
    log_info "Configurando servicio systemd..."
    
    cat > /etc/systemd/system/bluemetrics.service << EOF
[Unit]
Description=BlueMetrics Platform
After=docker.service
Requires=docker.service

[Service]
Type=oneshot
RemainAfterExit=yes
WorkingDirectory=${INSTALL_DIR}
ExecStart=/usr/bin/docker compose -f docker-compose.prod.yml up -d
ExecStop=/usr/bin/docker compose -f docker-compose.prod.yml down
TimeoutStartSec=300
User=${BM_USER}

[Install]
WantedBy=multi-user.target
EOF
    
    systemctl daemon-reload
    systemctl enable bluemetrics
    
    log_ok "Servicio systemd configurado y habilitado"
}

# ── Validación final ─────────────────────────────────────────

validate_installation() {
    log_info "Validando instalación de forma integral..."
    
    sleep 5  # Esperar a que terminen de inicializar los servicios
    
    # Ejecutar doctor.sh
    cd "$INSTALL_DIR"
    if bash scripts/doctor.sh; then
        log_ok "Diagnóstico del sistema pasó exitosamente"
    else
        log_warn "Algunos checks de diagnóstico fallaron. Revisa con: cd $INSTALL_DIR && bash scripts/doctor.sh --verbose"
    fi
}

# ── Mensaje final ────────────────────────────────────────────

final_message() {
    echo ""
    echo -e "${GREEN}═══════════════════════════════════════════════════════${NC}"
    echo -e "${GREEN}  ✅ INSTALACIÓN COMPLETADA${NC}"
    echo -e "${GREEN}═══════════════════════════════════════════════════════${NC}"
    echo ""
    echo -e "  ${CYAN}BlueMetrics v${VERSION} está corriendo en producción${NC}"
    echo ""
    echo "  📍 Accesos locales:"
    echo "     API:      http://localhost:8000"
    echo "     Swagger:  http://localhost:8000/docs"
    echo "     Grafana:  http://localhost:3000"
    echo ""
    
    if [ -f "$INSTALL_DIR/credentials.txt" ]; then
        echo -e "  ${YELLOW}🔐 Credenciales guardadas en:${NC}"
        echo "     $INSTALL_DIR/credentials.txt"
        echo ""
    fi
    
    echo "  📂 Directorios del Sistema:"
    echo "     Instalación: $INSTALL_DIR"
    echo "     Datos:       $DATA_DIR"
    echo "     Backups:     $BACKUP_DIR"
    echo "     Logs:        $LOG_DIR"
    echo ""
    echo "  🛠️  Comandos útiles de administración:"
    echo "     sudo systemctl status bluemetrics"
    echo "     sudo systemctl restart bluemetrics"
    echo "     cd $INSTALL_DIR && sudo bash scripts/doctor.sh"
    echo ""
    echo -e "${GREEN}═══════════════════════════════════════════════════════${NC}"
    echo ""
}

# ── Flujo principal ──────────────────────────────────────────

main() {
    banner
    check_root
    check_os
    check_resources
    check_existing_installation
    
    echo ""
    log_info "Iniciando instalación de BlueMetrics v${VERSION}..."
    echo ""
    
    install_docker
    install_utilities
    create_user
    create_directories
    deploy_bluemetrics
    setup_systemd
    validate_installation
    final_message
}

# Ejecutar
main "$@"
