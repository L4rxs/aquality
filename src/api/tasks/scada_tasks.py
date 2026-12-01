# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
Fase 10.4 Sprint 4: Tarea Celery para simulación previa antes de operar válvula.

Pipeline de simulación previa:
    1. Crea escenario temporal con modificación de válvula
    2. Simula modelo base vs modificado con WNTR
    3. Calcula delta presión en nodos críticos
    4. Evalúa riesgo con CAIDA_RIESGO_TELECONTROL de audit_rules (F5):
       una caída mayor → riesgo_alto = True; sin regla con valor se rechaza
    5. Actualiza comando SCADA con resultado

CRÍTICO: Esta tarea va al queue "simulacion_interactiva" (concurrency=1)
porque usa WNTR que NO es thread-safe.

Fecha: 2026-05
Versión: 1.0.0
"""

import json
import logging
import os
import shutil
import tempfile
from typing import Any

from celery import shared_task
from sqlalchemy import text

from api.core.database import sesion_de_tarea
from api.services.normativo import ServicioNormativo

logger = logging.getLogger(__name__)

# Ruta de modelos EPANET (patrón heredado de scenarios.py)
INP_DIR = os.getenv("INP_DIR_DOCKER", os.getenv("INP_DIR", "/app/epanet/modelos"))
if ":" in INP_DIR:
    INP_DIR = "/app/epanet/modelos"

# Los umbrales de caída salen de audit_rules (ServicioNormativo, F5):
# CAIDA_RIESGO_TELECONTROL rechaza la orden y CAIDA_CRITICA_OPERACION cuenta
# nodos críticos. Esta tolerancia no es normativa: solo separa ruido numérico
# entre dos simulaciones de un cambio real de presión.
TOLERANCIA_MCA = 0.5


@shared_task(name="api.tasks.scada_tasks.simular_antes_de_operar")
def simular_antes_de_operar(
    comando_id: int,
    valvula_id: str,
    nuevo_estado: str,
    municipio_id: int,
    municipio_codigo: str,
    usuario_id: int,
) -> dict[str, Any]:
    """
    Simular el impacto de operar una válvula ANTES de ejecutar el comando.

    Pipeline:
        1. Cargar modelo .inp base del municipio
        2. Crear copia temporal y aplicar cambio de válvula
        3. Simular ambos modelos (base y modificado) con WNTR
        4. Calcular delta presión por nodo
        5. Evaluar riesgo (CAIDA_RIESGO_TELECONTROL de audit_rules)
        6. Actualizar comando SCADA con resultado

    Args:
        comando_id: ID del comando SCADA en BD
        valvula_id: ID EPANET de la válvula (ej: "V-12")
        nuevo_estado: "open" o "closed"
        municipio_id: ID del municipio
        municipio_codigo: Código del municipio (ej: "cerete")
        usuario_id: ID del usuario que solicitó la operación

    Returns:
        Dict con resultado: nodos_afectados, delta_max, riesgo_alto, estado
    """
    with sesion_de_tarea() as db:
        temp_dir = None

        try:
            logger.info(
                "[SCADA CMD %d] Simulación previa: válvula=%s → %s",
                comando_id,
                valvula_id,
                nuevo_estado,
            )

            # ── Paso 1: Obtener ruta .inp base ──────────────────────────────
            carpeta = os.path.join(INP_DIR, municipio_codigo)
            inp_base_path = None

            if os.path.isdir(carpeta):
                for nombre in os.listdir(carpeta):
                    if nombre.endswith(".inp"):
                        inp_base_path = os.path.join(carpeta, nombre)
                        break

            if not inp_base_path or not os.path.exists(inp_base_path):
                raise FileNotFoundError(f"Archivo .inp no encontrado para municipio '{municipio_codigo}'")

            # ── Paso 2: Crear copia temporal y aplicar cambio ────────────────
            # Lock transaccional para evitar race conditions con .inp
            db.execute(
                text("SELECT pg_advisory_xact_lock(hashtext('inp_lock_' || :mun))"),
                {"mun": municipio_codigo},
            )
            temp_dir = tempfile.mkdtemp(prefix=f"scada_cmd_{comando_id}_")
            temp_inp_path = os.path.join(temp_dir, "scada_sim.inp")
            shutil.copy2(inp_base_path, temp_inp_path)
            db.commit()

            import wntr  # noqa: PLC0415
            from wntr.network import LinkStatus, WaterNetworkModel  # noqa: PLC0415

            wn_mod = WaterNetworkModel(temp_inp_path)

            # Aplicar cambio de válvula
            link = wn_mod.get_link(valvula_id)
            if nuevo_estado == "closed":
                link.initial_status = LinkStatus.Closed
            else:
                link.initial_status = LinkStatus.Open

            wntr.epanet.InpFile().write(temp_inp_path, wn_mod)

            logger.info(
                "[SCADA CMD %d] Modelo temporal creado: %s → %s",
                comando_id,
                valvula_id,
                nuevo_estado,
            )

            # ── Paso 3: Simular ambos modelos ────────────────────────────────
            from wntr.sim import EpanetSimulator  # noqa: PLC0415

            wn_base = WaterNetworkModel(inp_base_path)
            res_base = EpanetSimulator(wn_base).run_sim(file_prefix=os.path.join(temp_dir, "base"))

            wn_mod_sim = WaterNetworkModel(temp_inp_path)
            res_mod = EpanetSimulator(wn_mod_sim).run_sim(file_prefix=os.path.join(temp_dir, "mod"))

            # ── Paso 4: Calcular deltas ──────────────────────────────────────
            presiones_base = res_base.node["pressure"]
            presiones_mod = res_mod.node["pressure"]

            deltas: list[dict[str, Any]] = []
            num_timesteps = min(len(presiones_base), len(presiones_mod))

            for nodo_id in presiones_mod.columns:
                if nodo_id not in presiones_base.columns:
                    continue

                for hora_idx in range(num_timesteps):
                    try:
                        pres_base = float(presiones_base.iloc[hora_idx][nodo_id])
                        pres_mod = float(presiones_mod.iloc[hora_idx][nodo_id])
                        delta = pres_mod - pres_base
                        deltas.append(
                            {
                                "nodo_id": str(nodo_id),
                                "hora": hora_idx,
                                "delta_mca": round(delta, 4),
                            }
                        )
                    except (KeyError, IndexError, ValueError):
                        continue

            # Estadísticas de impacto
            delta_values = [d["delta_mca"] for d in deltas]
            delta_min = min(delta_values) if delta_values else 0
            delta_max = max(delta_values) if delta_values else 0
            nodos_afectados = len({d["nodo_id"] for d in deltas if abs(d["delta_mca"]) > TOLERANCIA_MCA})
            normativo = ServicioNormativo(db)
            caida_critica = normativo.caida_critica()
            caida_riesgo = normativo.caida_riesgo_telecontrol()
            criticos = (
                [d for d in deltas if d["delta_mca"] <= -caida_critica["valor"]]
                if caida_critica["valor"] is not None
                else []
            )
            nodos_criticos = len({d["nodo_id"] for d in criticos})

            # ── Paso 5: Evaluar riesgo ───────────────────────────────────────
            # Sin regla con valor el riesgo no se puede evaluar: la orden se
            # rechaza (falla cerrada) en vez de suponer un umbral.
            if caida_riesgo["valor"] is None:
                riesgo_alto = True
                motivo = f"No se puede evaluar el riesgo: {caida_riesgo['nota']}"
            else:
                riesgo_alto = delta_min <= -caida_riesgo["valor"]
                motivo = (
                    f"Rollback automático: caída de {abs(delta_min):.2f} mca, igual o mayor que "
                    f"{caida_riesgo['valor']:g} mca ({caida_riesgo['regla']}, audit_rules)"
                )

            resultado_simulacion = {
                "nodos_afectados": nodos_afectados,
                "nodos_criticos": nodos_criticos,
                "delta_min_mca": delta_min,
                "delta_max_mca": delta_max,
                "riesgo_alto": riesgo_alto,
                "total_registros": len(deltas),
                "top_criticos": sorted(criticos, key=lambda x: x["delta_mca"])[:10],
                "regla_caida_critica": caida_critica,
                "regla_caida_riesgo": caida_riesgo,
            }

            # ── Paso 6: Actualizar comando SCADA ─────────────────────────────
            nuevo_estado_cmd = "simulacion_exitosa" if not riesgo_alto else "rechazado"

            db.execute(
                text("""
                    UPDATE comandos_scada
                    SET estado = :estado,
                        simulacion_previa = CAST(:sim AS jsonb),
                        riesgo_alto = :riesgo,
                        delta_max_negativo = :delta_min,
                        nodos_afectados = :nodos,
                        simulado_en = NOW(),
                        motivo_rechazo = CASE
                            WHEN :riesgo THEN :motivo
                            ELSE NULL
                        END
                    WHERE id = :id
                """),
                {
                    "estado": nuevo_estado_cmd,
                    "sim": json.dumps(resultado_simulacion),
                    "riesgo": riesgo_alto,
                    "delta_min": delta_min,
                    "nodos": nodos_afectados,
                    "id": comando_id,
                    "motivo": motivo if riesgo_alto else None,
                },
            )
            db.commit()

            # Limpiar temporal
            if temp_dir and os.path.exists(temp_dir):
                shutil.rmtree(temp_dir, ignore_errors=True)

            logger.info(
                "[SCADA CMD %d] Simulación previa completada: riesgo_alto=%s, delta_min=%.2f, nodos_afectados=%d",
                comando_id,
                riesgo_alto,
                delta_min,
                nodos_afectados,
            )

            return {
                "estado": nuevo_estado_cmd,
                "comando_id": comando_id,
                **resultado_simulacion,
            }

        except Exception as exc:
            db.rollback()
            logger.error(
                "[SCADA CMD %d] ❌ Error en simulación previa: %s",
                comando_id,
                exc,
                exc_info=True,
            )

            # Marcar comando como fallo de simulación
            try:
                db.execute(
                    text("""
                        UPDATE comandos_scada
                        SET estado = 'simulacion_fallida',
                            motivo_rechazo = :error,
                            simulado_en = NOW()
                        WHERE id = :id
                    """),
                    {"id": comando_id, "error": str(exc)[:500]},
                )
                db.commit()
            except Exception:
                logger.error("[SCADA CMD %d] No se pudo actualizar estado a fallido", comando_id, exc_info=True)

            if temp_dir and os.path.exists(temp_dir):
                shutil.rmtree(temp_dir, ignore_errors=True)

            return {
                "estado": "simulacion_fallida",
                "comando_id": comando_id,
                "error": str(exc),
            }
