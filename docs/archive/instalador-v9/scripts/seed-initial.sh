#!/bin/bash
# ═══════════════════════════════════════════════════════════════
# Seed Inicial — BlueMetrics v9.0.0
# ═══════════════════════════════════════════════════════════════
# Crea usuario admin y datos de referencia de forma idempotente.
# El password del admin se genera aleatoriamente y se muestra
# UNA SOLA VEZ al final del script.
# ═══════════════════════════════════════════════════════════════

set -e

GREEN='\033[0;32m'
RED='\033[0;31m'
YELLOW='\033[1;33m'
CYAN='\033[0;36m'
NC='\033[0m'

CONTAINER="${APP_CONTAINER:-bm_app}"
POSTGRES_CONTAINER="${POSTGRES_CONTAINER:-bm_postgres}"
DB_USER="${POSTGRES_USER:-bluemetrics_user}"
DB_NAME="${POSTGRES_DB:-bluemetrics}"

echo "═══════════════════════════════════════════════════════"
echo "  BlueMetrics — Seed Inicial"
echo "═══════════════════════════════════════════════════════"
echo ""

# Verificar contenedores
if ! docker ps --format '{{.Names}}' | grep -q "^${CONTAINER}$"; then
    echo -e "${RED}❌ ERROR: Contenedor $CONTAINER no está corriendo${NC}"
    exit 1
fi

if ! docker ps --format '{{.Names}}' | grep -q "^${POSTGRES_CONTAINER}$"; then
    echo -e "${RED}❌ ERROR: Contenedor $POSTGRES_CONTAINER no está corriendo${NC}"
    exit 1
fi

# ── 1. Seed de datos de referencia ──────────────────────────
echo "📦 Insertando datos de referencia..."

SEED_SQL="
-- Configuración de calidad por municipio
INSERT INTO configuracion_calidad
  (municipio_id, cloro_dosis_entrada, cloro_min_admisible,
   cloro_max_admisible, edad_agua_max_horas, constante_decaimiento)
SELECT id, 1.0, 0.2, 2.0, 72, 0.5 FROM municipios
ON CONFLICT (municipio_id) DO NOTHING;

-- Plantillas de reportes
INSERT INTO plantillas_reportes (nombre, tipo, formato, activa) VALUES
  ('Reporte Semanal Operacional', 'semanal', 'pdf', TRUE),
  ('Reporte Mensual SSPD', 'mensual', 'pdf', TRUE)
ON CONFLICT DO NOTHING;

-- Sector hidráulico central por municipio
INSERT INTO sectores_hidraulicos (municipio_id, nombre, activo)
SELECT id, nombre || ' - Sector Central', TRUE FROM municipios
ON CONFLICT DO NOTHING;
"

if echo "$SEED_SQL" | docker exec -i "$POSTGRES_CONTAINER" psql -U "$DB_USER" -d "$DB_NAME" &>/dev/null; then
    echo -e "  ${GREEN}✓${NC} Datos de referencia insertados"
else
    echo -e "  ${RED}✗${NC} Error insertando datos de referencia"
    exit 1
fi

# ── 2. Verificar si el usuario admin ya existe ───────────────
echo ""
echo "👤 Verificando usuario admin..."

ADMIN_EXISTS=$(docker exec -i "$POSTGRES_CONTAINER" psql -U "$DB_USER" -d "$DB_NAME" -tAc \
    "SELECT COUNT(*) FROM usuarios WHERE username = 'admin';")

if [ "$ADMIN_EXISTS" -gt 0 ]; then
    echo -e "  ${YELLOW}○${NC} Usuario 'admin' ya existe (omitido)"
    echo ""
    echo "═══════════════════════════════════════════════════════"
    echo -e "${GREEN}✅ Seed completado${NC}"
    exit 0
fi

# ── 3. Generar password aleatorio para admin ─────────────────
# Generamos un password alfanumérico seguro
ADMIN_PASSWORD=$(openssl rand -base64 16 | tr -d "=+/" | cut -c1-16)

echo "🔐 Creando usuario admin con password temporal..."

# ── 4. Crear usuario admin vía script Python ─────────────────
SEED_PYTHON="
import sys
sys.path.insert(0, '/app/src')
from api.core.database import SessionLocal
from api.core.security import hash_password
from sqlalchemy import text

with SessionLocal() as db:
    rol_admin = db.execute(
        text(\"SELECT id FROM roles WHERE nombre = 'admin'\")
    ).scalar()
    
    if not rol_admin:
        print('ERROR: Rol admin no encontrado. Ejecuta migraciones primero.')
        sys.exit(1)
    
    db.execute(text('''
        INSERT INTO usuarios
        (rol_id, username, email, nombre_completo, hashed_password, activo)
        VALUES (:rol_id, :user, :email, :nombre, :pwd, TRUE)
        ON CONFLICT (username) DO NOTHING
    '''), {
        'rol_id': rol_admin,
        'user': 'admin',
        'email': 'admin@bluemetrics.local',
        'nombre': 'Administrador BlueMetrics',
        'pwd': hash_password('${ADMIN_PASSWORD}'),
    })
    db.commit()
    print('OK: Usuario admin creado')
"

if docker exec "$CONTAINER" python -c "$SEED_PYTHON" &>/dev/null; then
    echo -e "  ${GREEN}✓${NC} Usuario admin creado"
else
    echo -e "  ${RED}✗${NC} Error creando usuario admin"
    exit 1
fi

# ── 5. Mostrar credenciales ──────────────────────────────────
echo ""
echo "═══════════════════════════════════════════════════════"
echo -e "${GREEN}✅ SEED COMPLETADO EXITOSAMENTE${NC}"
echo "═══════════════════════════════════════════════════════"
echo ""
echo -e "${CYAN}🔐 CREDENCIALES DE ACCESO (GUARDAR EN LUGAR SEGURO):${NC}"
echo ""
echo "  Usuario:  admin"
echo "  Password: ${ADMIN_PASSWORD}"
echo ""
echo -e "${YELLOW}⚠️  IMPORTANTE:${NC}"
echo "  • Cambia esta contraseña en el primer login"
echo "  • Guarda estas credenciales en un gestor de contraseñas"
echo "  • Este password NO se mostrará nuevamente"
echo ""
echo "═══════════════════════════════════════════════════════"
