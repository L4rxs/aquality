# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
Fase 6B: Tarea Celery para Simulación de Calidad del Agua.
Usa WNTR Quality para calcular Cloro Residual y Edad del Agua.
"""
import os
import tempfile
import logging
from datetime import datetime, timezone
from sqlalchemy import text
from api.core.database import SessionLocal
from celery import shared_task
from core.config import settings

logger = logging.getLogger(__name__)

# Configuración de municipios activos
MUNICIPIOS = settings.municipios.split(",")

def obtener_ruta_inp(municipio_codigo: str) -> str:
    """Retorna la ruta al .inp activo del municipio."""
    inp_dir = settings.inp_dir
    if not os.path.exists(inp_dir) and os.path.exists("/app/epanet/modelos"):
        inp_dir = "/app/epanet/modelos"
    carpeta = os.path.join(inp_dir, municipio_codigo)
    if not os.path.isdir(carpeta):
        return None
    for nombre in os.listdir(carpeta):
        if nombre.endswith(".inp"):
            return os.path.join(carpeta, nombre)
    return None

@shared_task(name="api.tasks.quality_tasks.simular_calidad_agua")
def simular_calidad_agua():
    import wntr
    ts = datetime.now(timezone.utc)
    resultados = []
    
    with SessionLocal() as db:
        for mun_codigo in MUNICIPIOS:
            mun_codigo = mun_codigo.strip()
            inp = obtener_ruta_inp(mun_codigo)
            if not inp or not os.path.exists(inp):
                logger.warning(f"[CALIDAD] No se encontró el archivo INP para {mun_codigo}")
                continue
            
            cfg = db.execute(text("""
                SELECT cloro_dosis_entrada, cloro_min_admisible, constante_decaimiento 
                FROM configuracion_calidad 
                WHERE municipio_id = (SELECT id FROM municipios WHERE codigo = :c)
            """), {"c": mun_codigo}).fetchone()
            
            if not cfg:
                logger.warning(f"[CALIDAD] No se encontró la configuración de calidad para {mun_codigo}")
                continue
            
            cloro_dosis_entrada = float(cfg[0])
            cloro_min_admisible = float(cfg[1])
            constante_decaimiento = float(cfg[2])
            
            try:
                # ── SIMULACIÓN CLORO ──
                logger.info(f"[CALIDAD] Iniciando simulación de Cloro para {mun_codigo}...")
                wn = wntr.network.WaterNetworkModel(inp)
                wn.options.quality.parameter = 'CHEMICAL'
                
                # Fuente continua en reservorios
                for r_name in wn.reservoir_name_list:
                    wn.add_source(
                        name=f"src_{r_name}", 
                        node_name=r_name, 
                        source_type="CONCEN", 
                        quality=cloro_dosis_entrada, 
                        pattern=None
                    )
                
                # Coeficiente de decaimiento en tuberías
                for p_name in wn.pipe_name_list:
                    wn.get_link(p_name).bulk_lcoeff = -abs(constante_decaimiento)
                
                sim_cloro = wntr.sim.EpanetSimulator(wn)
                with tempfile.TemporaryDirectory(prefix="aq_cal_cloro_") as tmp:
                    res_cloro = sim_cloro.run_sim(file_prefix=os.path.join(tmp, "cloro"))
                cloro_df = res_cloro.node['quality']
                
                # ── SIMULACIÓN EDAD (Dual) ──
                logger.info(f"[CALIDAD] Iniciando simulación de Edad del Agua para {mun_codigo}...")
                wn_age = wntr.network.WaterNetworkModel(inp)
                wn_age.options.quality.parameter = 'AGE'
                sim_age = wntr.sim.EpanetSimulator(wn_age)
                with tempfile.TemporaryDirectory(prefix="aq_cal_edad_") as tmp:
                    res_age = sim_age.run_sim(file_prefix=os.path.join(tmp, "edad"))
                edad_df = res_age.node['quality'] / 3600.0  # Convertir Segundos a Horas
                
                # Obtener la hora actual para guardar el estado del momento
                hora = ts.hour
                # Asegurar de no salir del índice de tiempo del dataframe
                if hora >= len(cloro_df):
                    hora = len(cloro_df) - 1
                
                mun_id_row = db.execute(text("SELECT id FROM municipios WHERE codigo = :c"), {"c": mun_codigo}).fetchone()
                if not mun_id_row:
                    continue
                mun_id = mun_id_row[0]
                
                registros = []
                for nodo_id in cloro_df.columns:
                    cloro = float(cloro_df.iloc[hora][nodo_id])
                    edad = float(edad_df.iloc[hora][nodo_id])
                    
                    cumple = cloro_min_admisible <= cloro <= 2.0
                    alerta = None
                    if cloro < cloro_min_admisible:
                        alerta = "cloro_bajo"
                    elif edad > 72.0:
                        alerta = "edad_excesiva"
                    
                    registros.append({
                        "m": mun_id, 
                        "n": nodo_id, 
                        "t": ts, 
                        "c": round(cloro, 4), 
                        "e": round(edad, 2), 
                        "cum": cumple, 
                        "a": alerta
                    })
                
                # Inserción batch segura usando SQL plano (Prohibido ORM legacy)
                logger.info(f"[CALIDAD] Guardando {len(registros)} registros de calidad para {mun_codigo}...")
                insert_query = text("""
                    INSERT INTO resultados_calidad 
                    (municipio_id, nodo_id, timestamp, cloro_residual, edad_agua_horas, cumple_norma, tipo_alerta)
                    VALUES (:m, :n, :t, :c, :e, :cum, :a)
                """)
                for i in range(0, len(registros), 5000):
                    batch = registros[i:i+5000]
                    db.execute(insert_query, batch)
                
                resultados.append(f"{mun_codigo}: OK ({len(registros)} nodos)")
            except Exception as e:
                logger.error(f"[CALIDAD] Error simulando {mun_codigo}: {str(e)}", exc_info=True)
                resultados.append(f"{mun_codigo}: ERROR {str(e)}")
                
        db.commit()
    return {"estado": "exitoso", "detalle": resultados}
