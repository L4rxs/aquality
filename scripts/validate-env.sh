#!/bin/bash
# ═══════════════════════════════════════════════════════════════
# Validador de .env — BlueMetrics v9.0.0
# ═══════════════════════════════════════════════════════════════
# Valida que todas las variables obligatorias estén configuradas
# y que no contengan valores por defecto inseguros.
# ═══════════════════════════════════════════════════════════════

set -e

GREEN='\033[0;32m'
RED='\033[0;31m'
YELLOW='\033[1;33m'
NC='\033[0m'

ENV_FILE="${1:-.env}"
ERRORS=0
WARNINGS=0

echo "═══════════════════════════════════════════════════════"
echo "  BlueMetrics — Validador de .env"
echo "═══════════════════════════════════════════════════════"
echo ""

# Verificar que el archivo existe
if [ ! -f "$ENV_FILE" ]; then
    echo -e "${RED}❌ ERROR: Archivo $ENV_FILE no encontrado${NC}"
    echo "   Copia .env.example a .env y configura las variables"
    exit 1
fi

# Cargar variables de forma segura
# Usamos un filtro simple para evitar cargar líneas vacías o comentarios
while IFS= read -r line || [[ -n "$line" ]]; do
    # Eliminar espacios en blanco alrededor de la línea
    line=$(echo "$line" | xargs)
    # Omitir si está vacía o es un comentario
    if [[ -z "$line" || "$line" =~ ^# ]]; then
        continue
    fi
    # Cargar variable
    export "$line"
done < "$ENV_FILE"

# ── Funciones de validación ──────────────────────────────────

check_required() {
    local var_name="$1"
    local var_value="${!var_name}"
    
    if [ -z "$var_value" ]; then
        echo -e "  ${RED}✗${NC} $var_name: NO CONFIGURADA"
        ((ERRORS++))
        return 1
    fi
    
    # Verificar que no sea un valor placeholder
    if [[ "$var_value" == *"GENERAR_CON"* ]] || [[ "$var_value" == *"CAMBIAR"* ]] || [[ "$var_value" == *"changeme"* ]]; then
        echo -e "  ${RED}✗${NC} $var_name: Valor por defecto inseguro"
        ((ERRORS++))
        return 1
    fi
    
    echo -e "  ${GREEN}✓${NC} $var_name: Configurada"
    return 0
}

check_optional() {
    local var_name="$1"
    local var_value="${!var_name}"
    
    if [ -z "$var_value" ]; then
        echo -e "  ${YELLOW}○${NC} $var_name: No configurada (opcional)"
        ((WARNINGS++))
    else
        echo -e "  ${GREEN}✓${NC} $var_name: Configurada"
    fi
}

check_length() {
    local var_name="$1"
    local min_length="$2"
    local var_value="${!var_name}"
    
    if [ -z "$var_value" ]; then
        return 0
    fi
    
    if [ ${#var_value} -lt "$min_length" ]; then
        echo -e "  ${RED}✗${NC} $var_name: Muy corta (mínimo $min_length caracteres, tiene ${#var_value})"
        ((ERRORS++))
        return 1
    fi
    
    return 0
}

# ── Validaciones ─────────────────────────────────────────────

echo "📋 Variables obligatorias:"
check_required "VERSION"
check_required "APP_ENV"
check_required "POSTGRES_DB"
check_required "POSTGRES_USER"
check_required "POSTGRES_PASSWORD"
check_required "SECRET_KEY"
check_required "GRAFANA_ADMIN_PASSWORD"
check_required "MUNICIPIOS"

echo ""
echo "🔒 Validación de seguridad:"
check_length "POSTGRES_PASSWORD" 16
check_length "SECRET_KEY" 32
check_length "GRAFANA_ADMIN_PASSWORD" 12

echo ""
echo "⚙️  Variables opcionales:"
check_optional "SMTP_HOST"
check_optional "SMTP_USER"
check_optional "ALERT_RECIPIENTS"
check_optional "DOMAIN"
check_optional "CORS_ORIGINS"

echo ""
echo "═══════════════════════════════════════════════════════"

if [ $ERRORS -gt 0 ]; then
    echo -e "${RED}❌ VALIDACIÓN FALLIDA: $ERRORS errores encontrados${NC}"
    echo ""
    echo "Para generar valores seguros, ejecuta:"
    echo "  openssl rand -base64 32  # Para passwords"
    echo "  openssl rand -hex 32     # Para SECRET_KEY"
    exit 1
else
    echo -e "${GREEN}✅ VALIDACIÓN EXITOSA${NC}"
    if [ $WARNINGS -gt 0 ]; then
        echo -e "${YELLOW}   ($WARNINGS variables opcionales sin configurar)${NC}"
    fi
    exit 0
fi
