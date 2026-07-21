from fastapi import APIRouter, Query, Depends
from typing import Optional
import datetime

# Usaremos dependencias mock por ahora para acelerar el desarrollo
router = APIRouter(prefix="/api/v1/overview", tags=["Overview Dashboard"])

@router.get("/dashboard")
async def get_overview_dashboard(
    municipio_id: Optional[int] = Query(None)
):
    """
    Retorna los KPIs agregados para el dashboard general del Centro de Operaciones.
    Mock inicial para Fase 2D.
    """
    
    # Base mock data
    mock_data = {
        "red": {
            "sensores_ok": 37,
            "sensores_parcial": 2,
            "sensores_sin_datos": 0,
            "sensores_offline": 0
        },
        "bombas": {
            "bajo_eficiencia": 0,
            "eficiencia_promedio": 68,
            "consumo_kwh": 44672,
            "ahorro_kwh": 10218
        },
        "tanques": {
            "alarmas_nivel_alto": 0,
            "alarmas_nivel_bajo": 0,
            "almacenamiento_pct": 91
        },
        "alertas": {
            "activas": 74,
            "nuevas_24h": 0,
            "recientes": [
                {
                    "id": 9001,
                    "tipo": "presion_baja",
                    "severidad": "critical",
                    "descripcion": "Presión 6.4 mca en nodo_142. Fuga probable."
                },
                {
                    "id": 9002,
                    "tipo": "demanda_anomala",
                    "severidad": "warning",
                    "descripcion": "Consumo atípico nocturno Sector Sur."
                }
            ]
        },
        "balance": {
            "ianc_pct": 28.4,
            "perdidas_reales_pct": 14,
            "perdidas_aparentes_pct": 33,
            "consumo_autorizado_pct": 24.6,
            "cmn_l_con_dia": 1082
        },
        "modelado": {
            "simulaciones_exitosas_pct": 100,
            "ultima_simulacion": datetime.datetime.now(datetime.timezone.utc).isoformat(),
            "modelo_entrenado": True
        }
    }
    
    # Variar levemente los datos si se selecciona un municipio distinto
    if municipio_id == 2:
        mock_data["red"]["sensores_ok"] = 25
        mock_data["alertas"]["activas"] = 42
        mock_data["balance"]["ianc_pct"] = 32.1
    elif municipio_id == 3:
        mock_data["tanques"]["almacenamiento_pct"] = 65
        mock_data["bombas"]["eficiencia_promedio"] = 82
        mock_data["balance"]["ianc_pct"] = 18.5
    elif municipio_id == 4:
        mock_data["red"]["sensores_offline"] = 3
        mock_data["alertas"]["nuevas_24h"] = 12
        mock_data["balance"]["ianc_pct"] = 41.2
        mock_data["modelado"]["modelo_entrenado"] = False
        
    return mock_data
