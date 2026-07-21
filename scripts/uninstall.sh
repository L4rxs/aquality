#!/bin/bash
# ═══════════════════════════════════════════════════════════════
# BlueMetrics v9.0.0 — Desinstalador Completo
# ═══════════════════════════════════════════════════════════════
# Elimina BlueMetrics del sistema.
# Por defecto pregunta antes de eliminar datos.
#
# Uso:
#   sudo ./uninstall.sh              # Interactivo
#   sudo ./uninstall.sh --force      # Sin preguntas (peligroso)
#   sudo ./uninstall.sh --keep-data  # Conserva datos
# ═══════════════════════════════════════════════════════════════

set -e

GREEN='\033[0;32m'
RED='\033[0;31m'
YELLOW='\033[1;33m'
CYAN='\033[0;36m'
NC='\033[0m'

INSTALL_DIR="/opt/bluemetrics"
DATA_DIR="/var/lib/bluemetrics"
BACKUP_DIR="/var/backups/bluemetrics"
LOG_DIR="/var/log/bluemetrics"
BM_USER="bluemetrics"

FORCE=false
KEEP_DATA=false

# Parsear argumentos
for arg in "$@"; do
    case $arg in
        --force)
            FORCE=true
            ;;
        --keep-data)
            KEEP_DATA=true
            ;;
        --help|-h)
            echo "Uso: sudo ./uninstall.sh [OPCIONES]"
            echo ""
            echo "Opciones:"
            echo "  --force       Sin preguntas (elimina todo)"
            echo "  --keep-data   Conserva datos y backups"
            echo "  --help        Muestra esta ayuda"
            exit 0
            ;;
    esac
done

echo ""
echo -e "${CYAN}═══════════════════════════════════════════════════════${NC}"
echo -e "${CYAN}  BlueMetrics — Desinstalador${NC}"
echo -e "${CYAN}═══════════════════════════════════════════════════════${NC}"
echo ""

# Verificar root
if [ "$EUID" -ne 0 ]; then
    echo -e "${RED}[ERROR]${NC} Este script debe ejecutarse como root (usa sudo)"
    exit 1
fi

# Confirmación
if [ "$FORCE" != "true" ]; then
    echo -e "${YELLOW}⚠️  ADVERTENCIA:${NC} Esta acción eliminará BlueMetrics del sistema."
    echo ""
    
    if [ "$KEEP_DATA" = "true" ]; then
        echo "  • Los datos y backups se CONSERVARÁN"
    else
        echo "  • Los datos y backups se ELIMINARÁN permanentemente"
    fi
    
    echo ""
    read -p "¿Estás seguro? Escribe 'DESINSTALAR' para confirmar: " confirm
    
    if [ "$confirm" != "DESINSTALAR" ]; then
        echo "Desinstalación cancelada."
        exit 0
    fi
fi

# ── Detener servicios ────────────────────────────────────────

echo ""
echo -e "${CYAN}[1/6]${NC} Deteniendo servicios..."

if systemctl is-active --quiet bluemetrics; then
    systemctl stop bluemetrics
    echo "  ✓ Servicio systemd detenido"
fi

if [ -f "$INSTALL_DIR/docker-compose.prod.yml" ]; then
    cd "$INSTALL_DIR"
    docker compose -f docker-compose.prod.yml down --remove-orphans 2>/dev/null || true
    echo "  ✓ Contenedores Docker detenidos"
fi

# ── Eliminar contenedores e imágenes ─────────────────────────

echo ""
echo -e "${CYAN}[2/6]${NC} Eliminando contenedores e imágenes..."

# Eliminar contenedores
docker ps -a --format '{{.Names}}' | grep "^bm_" | xargs -r docker rm -f 2>/dev/null || true
echo "  ✓ Contenedores eliminados"

# Eliminar imágenes
docker images --format '{{.Repository}}:{{.Tag}}' | grep "bluemetrics" | xargs -r docker rmi -f 2>/dev/null || true
echo "  ✓ Imágenes eliminadas"

# ── Eliminar volúmenes Docker ────────────────────────────────

echo ""
echo -e "${CYAN}[3/6]${NC} Eliminando volúmenes Docker..."

if [ "$KEEP_DATA" = "true" ]; then
    echo "  ○ Volúmenes conservados (--keep-data)"
else
    # Eliminar todos los volúmenes del sistema
    docker volume ls --format '{{.Name}}' | grep "bluemetrics" | xargs -r docker volume rm 2>/dev/null || true
    docker volume ls --format '{{.Name}}' | grep "postgres_data" | xargs -r docker volume rm 2>/dev/null || true
    docker volume ls --format '{{.Name}}' | grep "redis_data" | xargs -r docker volume rm 2>/dev/null || true
    docker volume ls --format '{{.Name}}' | grep "epanet_" | xargs -r docker volume rm 2>/dev/null || true
    docker volume ls --format '{{.Name}}' | grep "calibration_" | xargs -r docker volume rm 2>/dev/null || true
    docker volume ls --format '{{.Name}}' | grep "reportes_pdf" | xargs -r docker volume rm 2>/dev/null || true
    docker volume ls --format '{{.Name}}' | grep "mlflow_" | xargs -r docker volume rm 2>/dev/null || true
    docker volume ls --format '{{.Name}}' | grep "celery_beat" | xargs -r docker volume rm 2>/dev/null || true
    docker volume ls --format '{{.Name}}' | grep "grafana_data" | xargs -r docker volume rm 2>/dev/null || true
    echo "  ✓ Volúmenes eliminados"
fi

# ── Eliminar directorios ─────────────────────────────────────

echo ""
echo -e "${CYAN}[4/6]${NC} Eliminando directorios del sistema..."

if [ "$KEEP_DATA" = "true" ]; then
    # Solo eliminar instalación, conservar datos
    rm -rf "$INSTALL_DIR"
    echo "  ✓ $INSTALL_DIR eliminado"
    echo "  ○ $DATA_DIR conservado"
    echo "  ○ $BACKUP_DIR conservado"
    echo "  ○ $LOG_DIR conservado"
else
    rm -rf "$INSTALL_DIR"
    rm -rf "$DATA_DIR"
    rm -rf "$BACKUP_DIR"
    rm -rf "$LOG_DIR"
    echo "  ✓ Todos los directorios eliminados"
fi

# ── Eliminar servicio systemd ────────────────────────────────

echo ""
echo -e "${CYAN}[5/6]${NC} Eliminando servicio systemd..."

if [ -f /etc/systemd/system/bluemetrics.service ]; then
    systemctl disable bluemetrics 2>/dev/null || true
    rm -f /etc/systemd/system/bluemetrics.service
    systemctl daemon-reload
    echo "  ✓ Servicio systemd eliminado"
else
    echo "  ○ Servicio systemd no existía"
fi

# ── Eliminar usuario (opcional) ──────────────────────────────

echo ""
echo -e "${CYAN}[6/6]${NC} Limpieza final..."

if [ "$FORCE" != "true" ] && [ "$KEEP_DATA" != "true" ]; then
    read -p "¿Eliminar usuario $BM_USER del sistema? (s/N) " -n 1 -r
    echo
    if [[ $REPLY =~ ^[Ss]$ ]]; then
        userdel -r "$BM_USER" 2>/dev/null || true
        echo "  ✓ Usuario $BM_USER eliminado"
    else
        echo "  ○ Usuario $BM_USER conservado"
    fi
else
    echo "  ○ Usuario $BM_USER conservado"
fi

# ── Mensaje final ────────────────────────────────────────────

echo ""
echo -e "${GREEN}═══════════════════════════════════════════════════════${NC}"
echo -e "${GREEN}  ✅ DESINSTALACIÓN COMPLETADA${NC}"
echo -e "${GREEN}═══════════════════════════════════════════════════════${NC}"
echo ""

if [ "$KEEP_DATA" = "true" ]; then
    echo "  Los siguientes directorios fueron conservados:"
    echo "    • $DATA_DIR"
    echo "    • $BACKUP_DIR"
    echo "    • $LOG_DIR"
    echo ""
    echo "  Para eliminarlos manualmente:"
    echo "    sudo rm -rf $DATA_DIR $BACKUP_DIR $LOG_DIR"
fi

echo ""
echo "  Docker y sus imágenes NO pertenecientes al proyecto NO fueron desinstalados."
echo "  Si deseas eliminar Docker completamente del sistema:"
echo "    sudo apt-get purge docker-ce docker-ce-cli containerd.io"
echo "    sudo rm -rf /var/lib/docker"
echo ""
