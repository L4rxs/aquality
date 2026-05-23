#!/bin/bash
# Validación de Prerrequisitos

GREEN='\033[0;32m'; RED='\033[0;31m'; YELLOW='\033[1;33m'; NC='\033[0m'
ERRORS=0

echo "═══════════════════════════════════════════════════════"
echo "  BlueMetrics — Prerrequisitos"
echo "═══════════════════════════════════════════════════════"

check_critical() {
    local name="$1"; local cmd="$2"
    printf "%-20s " "$name"
    if command -v $cmd &>/dev/null; then
        echo -e "${GREEN}OK${NC}"
    else
        echo -e "${RED}FALTA${NC}"; ((ERRORS++))
    fi
}

check_optional() {
    local name="$1"; local cmd="$2"
    printf "%-20s " "$name"
    if command -v $cmd &>/dev/null; then
        echo -e "${GREEN}OK${NC}"
    else
        echo -e "${YELLOW}opcional${NC}"
    fi
}

check_critical "Docker" docker
check_critical "Docker Compose" docker
check_critical "Git" git
check_critical "curl" curl
check_optional "jq" jq
check_optional "Node.js" node
check_optional "Python 3" python3

# Disco
AVAILABLE_GB=$(df -BG . 2>/dev/null | tail -1 | awk '{print $4}' | sed 's/G//' || echo "?")
printf "%-20s " "Disponible"
[ "$AVAILABLE_GB" != "?" ] && [ "$AVAILABLE_GB" -gt 10 ] && echo -e "${GREEN}${AVAILABLE_GB}GB${NC}" || echo -e "${YELLOW}${AVAILABLE_GB}GB${NC}"

echo "═══════════════════════════════════════════════════════"
[ $ERRORS -eq 0 ] && echo -e "${GREEN}✅ Prerrequisitos OK${NC}" || echo -e "${RED}❌ Faltan $ERRORS críticos${NC}"
exit $ERRORS
