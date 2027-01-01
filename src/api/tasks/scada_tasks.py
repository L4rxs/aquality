# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
Phase 10.4 sprint 4: Celery task for the simulation before operating a valve.

Pre-simulation pipeline:
    1. Creates a temporary scenario with the valve change
    2. Simulates the base model against the modified one with WNTR
    3. Computes the pressure delta at critical nodes
    4. Evaluates the risk with the remote control drop rule of audit_rules (F5): a larger drop →
       high risk; without a rule with a value the order is rejected
    5. Updates the SCADA order with the result

CRITICAL: this task goes to the "simulation_interactive" queue (concurrency=1)
because it uses WNTR, which is NOT thread-safe.

Date: 2026-05
Version: 1.0.0
"""

import json
import logging
import math
import os
import shutil
import tempfile
from typing import Any

from celery import shared_task
from sqlalchemy import text

from api.core.database import task_session
from api.services.regulatory import RegulatoryService
from api.services.supply import service_loss, simulate_pressures

logger = logging.getLogger(__name__)

# Path of the EPANET models (pattern inherited from scenarios.py)

# The drop thresholds come from audit_rules (RegulatoryService, F5): CAIDA_RIESGO_TELECONTROL rejects the order and
# CAIDA_CRITICA_OPERACION counts critical nodes. This tolerance is not regulatory: it only separates numerical noise
# between two simulations from a real pressure change.
TOLERANCE_MWC = 0.5


@shared_task(name="api.tasks.scada_tasks.simulate_before_operating")
def simulate_before_operating(
    command_id: int,
    valve_id: str,
    new_status: str,
    network_id: int,
    network_code: str,
    user_id: int,
) -> dict[str, Any]:
    """
    Simulates the impact of operating a valve BEFORE executing the order.

    Pipeline:
        1. Load the network's base .inp model
        2. Create a temporary copy and apply the valve change
        3. Simulate both models (base and modified) with WNTR
        4. Compute the pressure delta per node
        5. Evaluate the risk (CAIDA_RIESGO_TELECONTROL of audit_rules)
        6. Update the SCADA order with the result

    Args:
        command_id: ID of the SCADA order in the database
        valve_id: EPANET ID of the valve (e.g. "V-12")
        new_status: "open" or "closed"
        network_id: ID of the network
        network_code: Code of the network (e.g. "cerete")
        user_id: ID of the user who requested the operation

    Returns:
        Dict with the result: affected nodes, largest delta, whether the risk is high, and status
    """
    with task_session() as db:
        temp_dir = None

        try:
            logger.info(
                "[SCADA CMD %d] Simulación previa: válvula=%s → %s",
                command_id,
                valve_id,
                new_status,
            )

            # ── Paso 1: Obtener ruta .inp base ──────────────────────────────
            # F11: the active model comes from the model repository (no shared volume)
            from api.tasks.active_model import active_path

            inp_base_path = str(active_path(network_code))

            if not inp_base_path or not os.path.exists(inp_base_path):
                raise FileNotFoundError(f"Archivo .inp no encontrado para red '{network_code}'")

            # ── Step 2: create a temporary copy and apply the change ─────────
            # Transactional lock to avoid race conditions with the .inp
            db.execute(
                text("SELECT pg_advisory_xact_lock(hashtext('inp_lock_' || :mun))"),
                {"mun": network_code},
            )
            temp_dir = tempfile.mkdtemp(prefix=f"scada_cmd_{command_id}_")
            temp_inp_path = os.path.join(temp_dir, "scada_sim.inp")
            shutil.copyfile(inp_base_path, temp_inp_path)
            db.commit()

            import wntr  # noqa: PLC0415
            from wntr.network import LinkStatus, WaterNetworkModel  # noqa: PLC0415

            wn_mod = WaterNetworkModel(temp_inp_path)

            # Apply the valve change
            link = wn_mod.get_link(valve_id)
            if new_status == "closed":
                link.initial_status = LinkStatus.Closed
            else:
                link.initial_status = LinkStatus.Open

            wntr.epanet.InpFile().write(temp_inp_path, wn_mod)

            logger.info(
                "[SCADA CMD %d] Modelo temporal creado: %s → %s",
                command_id,
                valve_id,
                new_status,
            )

            # ── Paso 3: Simular ambos modelos ────────────────────────────────
            wn_base = WaterNetworkModel(inp_base_path)
            base_pressures = simulate_pressures(wn_base, os.path.join(temp_dir, "base"))

            wn_mod_sim = WaterNetworkModel(temp_inp_path)
            mod_pressures = simulate_pressures(wn_mod_sim, os.path.join(temp_dir, "mod"))

            # ── Paso 4: Calcular deltas ──────────────────────────────────────
            # Nodes that the manoeuvre leaves without any source: they have no pressure, so no delta either
            without_supply = service_loss(base_pressures, mod_pressures)

            deltas: list[dict[str, Any]] = []
            num_timesteps = min(len(base_pressures), len(mod_pressures))

            for node_id in mod_pressures.columns:
                if node_id not in base_pressures.columns:
                    continue

                for hour_idx in range(num_timesteps):
                    try:
                        pres_base = float(base_pressures.iloc[hour_idx][node_id])
                        pres_mod = float(mod_pressures.iloc[hour_idx][node_id])
                        delta = pres_mod - pres_base
                        if math.isnan(delta):
                            continue
                        deltas.append(
                            {
                                "nodo_id": str(node_id),
                                "hora": hour_idx,
                                "delta_mca": round(delta, 4),
                            }
                        )
                    except KeyError, IndexError, ValueError:
                        continue

            # Impact statistics
            delta_values = [d["delta_mca"] for d in deltas]
            delta_min = min(delta_values) if delta_values else None
            delta_max = max(delta_values) if delta_values else None
            affected_nodes = len(
                {d["nodo_id"] for d in deltas if abs(d["delta_mca"]) > TOLERANCE_MWC} | set(without_supply)
            )
            regulatory = RegulatoryService(db)
            critical_drop = regulatory.critical_drop()
            risk_drop = regulatory.remote_control_risk_drop()
            critical_nodes = (
                [d for d in deltas if d["delta_mca"] <= -critical_drop["valor"]]
                if critical_drop["valor"] is not None
                else []
            )
            critical_node_count = len({d["nodo_id"] for d in critical_nodes} | set(without_supply))

            # ── Paso 5: Evaluar riesgo ───────────────────────────────────────
            # Without a rule with a value the risk cannot be evaluated: the order is rejected (fails closed) instead of
            # assuming a threshold.
            if risk_drop["valor"] is None:
                is_high_risk = True
                reason = f"No se puede evaluar el riesgo: {risk_drop['nota']}"
            elif without_supply:
                # Leaving users without water is high risk with any threshold
                is_high_risk = True
                reason = (
                    f"Rollback automático: {len(without_supply)} nodos se quedan sin suministro desde la hora "
                    f"{min(without_supply.values()):g} de la simulación"
                )
            elif delta_min is None:
                is_high_risk = True
                reason = "No se puede evaluar el riesgo: la simulación no dio presiones (Sin datos)"
            else:
                is_high_risk = delta_min <= -risk_drop["valor"]
                reason = (
                    f"Rollback automático: caída de {abs(delta_min):.2f} mca, igual o mayor que "
                    f"{risk_drop['valor']:g} mca ({risk_drop['regla']}, reglas de auditoría)"
                )

            simulation_result = {
                "nodos_afectados": affected_nodes,
                "nodos_criticos": critical_node_count,
                "delta_min_mca": delta_min,
                "delta_max_mca": delta_max,
                "nodos_sin_suministro": len(without_supply),
                "riesgo_alto": is_high_risk,
                "total_registros": len(deltas),
                "top_criticos": sorted(critical_nodes, key=lambda x: x["delta_mca"])[:10],
                "regla_caida_critica": critical_drop,
                "regla_caida_riesgo": risk_drop,
            }

            # ── Paso 6: Actualizar comando SCADA ─────────────────────────────
            # Only if it is still pending (S0, P2-01): an order rejected while it was being simulated, or a redelivery
            # of the task after approving it, cannot go back to "simulacion_exitosa".
            new_command_status = "simulacion_exitosa" if not is_high_risk else "rechazado"

            db.execute(
                text("""
                    UPDATE scada_commands
                    SET status = :status,
                        prior_simulation = CAST(:sim AS jsonb),
                        is_high_risk = :riesgo,
                        max_negative_delta = :delta_min,
                        affected_nodes = :nodes,
                        simulated_at = NOW(),
                        rejection_reason = CASE
                            WHEN :riesgo THEN :reason
                            ELSE NULL
                        END
                    WHERE id = :id AND status = 'pendiente_simulacion'
                """),
                {
                    "status": new_command_status,
                    "sim": json.dumps(simulation_result),
                    "riesgo": is_high_risk,
                    "delta_min": delta_min,
                    "nodes": affected_nodes,
                    "id": command_id,
                    "reason": reason if is_high_risk else None,
                },
            )
            db.commit()

            # Limpiar temporal
            if temp_dir and os.path.exists(temp_dir):
                shutil.rmtree(temp_dir, ignore_errors=True)

            logger.info(
                "[SCADA CMD %d] Simulación previa completada: riesgo_alto=%s, delta_min=%.2f, nodos_afectados=%d",
                command_id,
                is_high_risk,
                delta_min,
                affected_nodes,
            )

            return {
                "estado": new_command_status,
                "comando_id": command_id,
                **simulation_result,
            }

        except Exception as exc:
            db.rollback()
            logger.error(
                "[SCADA CMD %d] ❌ Error en simulación previa: %s",
                command_id,
                exc,
                exc_info=True,
            )

            # Mark the order as a simulation failure
            try:
                db.execute(
                    text("""
                        UPDATE scada_commands
                        SET status = 'simulacion_fallida',
                            rejection_reason = :error,
                            simulated_at = NOW()
                        WHERE id = :id AND status = 'pendiente_simulacion'
                    """),
                    {"id": command_id, "error": str(exc)[:500]},
                )
                db.commit()
            except Exception:
                logger.error("[SCADA CMD %d] No se pudo actualizar estado a fallido", command_id, exc_info=True)

            if temp_dir and os.path.exists(temp_dir):
                shutil.rmtree(temp_dir, ignore_errors=True)

            return {
                "estado": "simulacion_fallida",
                "comando_id": command_id,
                "error": str(exc),
            }
