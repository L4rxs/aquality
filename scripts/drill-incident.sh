#!/bin/bash
# ═══════════════════════════════════════════════════════════════
# BlueMetrics v9.5.0 — Incident Drill
# ═══════════════════════════════════════════════════════════════
# Simula un incidente desactivando celery-sim y comprueba
# la detección automática en los logs JSON.
# ═══════════════════════════════════════════════════════════════

set -euo pipefail

GREEN='\033[0;32m'
RED='\033[0;31m'
YELLOW='\033[1;33m'
CYAN='\033[0;36m'
NC='\033[0m'

echo -e "${YELLOW}═══════════════════════════════════════════════════════${NC}"
echo -e "${YELLOW}  🔥 DRILL DE INCIDENTE (SIMULACIÓN DE FALLO)${NC}"
echo -e "${YELLOW}═══════════════════════════════════════════════════════${NC}"
echo ""
echo "  Este script detendrá el contenedor bm_celery_sim para simular"
echo "  una caída del worker de simulación hidráulica."
echo "  Se verificará la detección del estado degradado en los logs JSON."
echo ""
read -p "  ¿Continuar con el Drill? (escribe 'DRILL' para confirmar): " CONFIRM

if [ "$CONFIRM" != "DRILL" ]; then
    echo "Drill cancelado."
    exit 0
fi

START_TIME=$(date +%s)
echo -e "${CYAN}[INFO]${NC} Inicio del drill: $(date)"

# Paso 1: Detener worker de simulación
echo -e "${CYAN}[INFO]${NC} Deteniendo bm_celery_sim..."
if docker stop bm_celery_sim > /dev/null 2>&1 || docker compose -f docker-compose.prod.yml stop celery-sim > /dev/null 2>&1; then
    echo -e "${RED}[INCIDENTE]${NC} bm_celery_sim detenido a las $(date)"
else
    log_error "No se pudo detener el contenedor bm_celery_sim. ¿Están corriendo los contenedores?"
    exit 1
fi

echo ""
echo "  Componente de simulación fuera de servicio."
echo "  Esperando a que la observabilidad registre el cambio..."
echo ""

# Esperar y monitorear el endpoint /health
TIMEOUT=180  # 3 minutos max
ELAPSED=0
DETECTED=false

while [ $ELAPSED -lt $TIMEOUT ]; do
    sleep 10
    ELAPSED=$(($(date +%s) - START_TIME))
    
    # Consultar /health
    HEALTH_RESP=$(curl -s http://localhost:8000/health || echo "error")
    
    if [ "$HEALTH_RESP" != "error" ]; then
        # Extraer contador de workers de Celery usando grep/sed si jq no está
        WORKER_COUNT=$(echo "$HEALTH_RESP" | grep -o '"count":[0-9]*' | cut -d':' -f2 || echo "9")
        
        echo -e "${CYAN}[MONITOR]${NC} Transcurrido: ${ELAPSED}s | Workers Celery Activos: ${WORKER_COUNT}"
        
        # En una ejecución normal con 2 workers (general + sim), detener sim reduce la cuenta a 1
        if [ "$WORKER_COUNT" -eq 1 ] || [ "$WORKER_COUNT" -eq 0 ]; then
            END_TIME=$(date +%s)
            DETECTION_TIME=$((END_TIME - START_TIME))
            DETECTED=true
            
            echo ""
            echo -e "${GREEN}═══════════════════════════════════════════════════════${NC}"
            echo -e "${GREEN}  ✅ ANOMALÍA DETECTADA CON ÉXITO${NC}"
            echo -e "${GREEN}═══════════════════════════════════════════════════════${NC}"
            echo ""
            echo "  Tiempo de detección por API: ${DETECTION_TIME} segundos."
            echo "  El endpoint /health reportó de forma exitosa la caída del worker."
            echo ""
            break
        fi
    else
        echo -e "${RED}[MONITOR]${NC} API no responde."
    fi
done

# Paso 2: Restaurar el servicio
echo -e "${CYAN}[INFO]${NC} Restaurando el contenedor bm_celery_sim..."
if docker start bm_celery_sim > /dev/null 2>&1 || docker compose -f docker-compose.prod.yml start celery-sim > /dev/null 2>&1; then
    echo -e "${GREEN}[INFO]${NC} Contenedor celery-sim iniciado correctamente."
else
    echo -e "${YELLOW}[WARN]${NC} No se pudo reiniciar de forma automática. Inténtalo manualmente con docker compose start celery-sim"
fi

if [ "$DETECTED" = true ]; then
    echo -e "${GREEN}✅ Drill completado exitosamente. Sistema de alerta perimetral validado.${NC}"
else
    echo -e "${RED}❌ El drill superó el tiempo límite sin detectar la anomalía.${NC}"
    exit 1
fi
