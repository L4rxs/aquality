#!/bin/bash
# ═══════════════════════════════════════════════════════════════
# Migraciones Idempotentes — BlueMetrics v9.0.0
# ═══════════════════════════════════════════════════════════════
# Ejecuta todas las migraciones SQL en orden.
# Cada migración usa IF NOT EXISTS para ser idempotente.
# ═══════════════════════════════════════════════════════════════

set -e

GREEN='\033[0;32m'
RED='\033[0;31m'
YELLOW='\033[1;33m'
NC='\033[0m'

CONTAINER="${POSTGRES_CONTAINER:-bm_postgres}"
DB_USER="${POSTGRES_USER:-bluemetrics_user}"
DB_NAME="${POSTGRES_DB:-bluemetrics}"

echo "═══════════════════════════════════════════════════════"
echo "  BlueMetrics — Migraciones SQL"
echo "═══════════════════════════════════════════════════════"
echo ""

# Verificar que el contenedor está corriendo
if ! docker ps --format '{{.Names}}' | grep -q "^${CONTAINER}$"; then
    echo -e "${RED}❌ ERROR: Contenedor $CONTAINER no está corriendo${NC}"
    echo "   Ejecuta primero: docker compose -f docker-compose.prod.yml up -d postgres"
    exit 1
fi

# Esperar a que PostgreSQL esté listo
echo "⏳ Esperando a que PostgreSQL esté listo..."
for i in {1..30}; do
    if docker exec "$CONTAINER" pg_isready -U "$DB_USER" -d "$DB_NAME" &>/dev/null; then
        echo -e "${GREEN}✓${NC} PostgreSQL listo"
        break
    fi
    if [ $i -eq 30 ]; then
        echo -e "${RED}❌ Timeout: PostgreSQL no respondió en 30 segundos${NC}"
        exit 1
    fi
    sleep 1
done

# Lista de migraciones en orden
MIGRATIONS=(
    "sql/schema.sql"
    "sql/003_calibracion_tables.sql"
    "sql/004_escenarios_tables.sql"
    "sql/007_ia_stubs_tables.sql"
    "sql/008_telemetria.sql"
    "sql/017_tuberias_scope_por_municipio.sql"
    "sql/018_calibracion_estado_solo_facturacion.sql"
    "sql/019_calibracion_candidato_aprobacion.sql"
    "sql/020_confianza_y_mediciones_campo.sql"
    "sql/021_auditoria_proyectos.sql"
    "sql/022_confirmar_reglas_auditoria.sql"
    "sql/023_bitacora_accesos.sql"
    "sql/024_tareas_rastreadas.sql"
    "sql/025_ia_honesta_umbrales.sql"
    "sql/026_calibracion_ui.sql"
    "sql/027_planes_visita.sql"
)

SUCCESS=0
FAILED=0

for migration in "${MIGRATIONS[@]}"; do
    printf "  %-40s " "$(basename $migration)"

    if [ ! -f "$migration" ]; then
        echo -e "${YELLOW}○${NC} No existe (omitida)"
        continue
    fi

    # Ejecutar la migración a través de docker exec
    if docker exec -i "$CONTAINER" psql -U "$DB_USER" -d "$DB_NAME" < "$migration" &>/dev/null; then
        echo -e "${GREEN}✓${NC} OK"
        ((SUCCESS++))
    else
        echo -e "${RED}✗${NC} FALLÓ"
        ((FAILED++))
    fi
done

echo ""
echo "═══════════════════════════════════════════════════════"

if [ $FAILED -eq 0 ]; then
    echo -e "${GREEN}✅ Migraciones completadas: $SUCCESS exitosas${NC}"
    exit 0
else
    echo -e "${RED}❌ Migraciones con errores: $SUCCESS OK, $FAILED fallidas${NC}"
    exit 1
fi
