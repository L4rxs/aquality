# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
Phase 4B: simulation task of the what-if hydraulic scenarios.

This module runs comparative simulations:
1. Loads the BASE model (calibrated)
2. Creates a temporary copy (tempfile.mkdtemp)
3. Applies the scenario's modifications
4. Simulates BOTH models with WNTR (EpanetSimulator)
5. Computes the pressure delta per node and hour
6. Stores the results with a traffic light of colours

CRITICAL: this task goes to the "simulation_interactive" queue (concurrency=1)
because it uses WNTR, which is NOT thread-safe.

Traffic light:
    🟢 GREEN:  delta > 0       → the modification IMPROVES the pressure
    🟡 YELLOW: -5 < delta ≤ 0  → slight degradation, acceptable
    🔴 RED:    delta ≤ -5 mwc  → critical drop, service at risk

Date: 2026-05
Version: 1.0.0
"""

import hashlib
import json
import logging
import os
import shutil
import tempfile
from typing import Any

import numpy as np
from celery import shared_task
from sqlalchemy import text

from api.core.bulk_copy import copy_rows, create_temp_table
from api.core.database import task_session
from api.services.regulatory import RegulatoryService
from api.services.supply import or_none, simulate_pressures

logger = logging.getLogger(__name__)

# ─── Model paths from the environment (pattern inherited from calibration.py) ───
# Margin of the shutdown zone around the pipes of the isolated segment (m; F27 step 0A)
SHUTDOWN_ZONE_MARGIN_M = 15.0

# Columns of the bulk load of a scenario's results
_RESULT_COLUMNS = (
    ("node_id", "text"),
    ("simulation_hour", "integer"),
    ("base_pressure_mwc", "float8"),
    ("modified_pressure_mwc", "float8"),
    ("pressure_delta_mwc", "float8"),
    ("raised_alert", "boolean"),
)


# ─── Celery entry point ──────────────────────────────────────────────────────


@shared_task(name="api.tasks.scenarios.run_scenario_simulation")
def run_scenario_simulation(
    scenario_id: int,
    network_id: int,
    network_code: str,
    user_id: int,
) -> dict[str, Any]:
    """
    Runs the full simulation of a what-if scenario.

    Pipeline:
        STEP 1: Read modifications from the database
        STEP 2: Get the BASE .inp path (do not modify the original)
        STEP 3: Create a TEMPORARY copy (tempfile.mkdtemp)
        STEP 4: Apply modifications to the copy
        STEP 5: Simulate BOTH models (base and modified)
        STEP 6: Compute deltas per node and hour
        STEP 7: Update the status → 'completado'

    Args:
        scenario_id: ID of the scenario in the database
        network_id: ID of the network
        network_code: Code of the network (e.g. 'cerete')
        user_id: ID of the user who started the simulation

    Returns:
        Dict with the result: {"estado": "completado"/"error", "resumen": {...}}
    """
    with task_session() as db:
        temp_dir = None

        try:
            # =============================================================================
            # STEP 1 — Read the scenario's data and modifications
            # =============================================================================
            logger.info("[ESC %d] Paso 1: Leyendo datos del escenario...", scenario_id)

            scenario_row = db.execute(
                text("""
                    SELECT e.id, e.name, m.code
                    FROM scenarios e
                    JOIN networks m ON e.network_id = m.id
                    WHERE e.id = :id
                """),
                {"id": scenario_id},
            ).fetchone()

            if not scenario_row:
                raise ValueError(f"Escenario {scenario_id} no encontrado en BD")

            # Obtener modificaciones
            mods_rows = db.execute(
                text("""
                    SELECT type, element_id, parameters
                    FROM scenario_changes
                    WHERE scenario_id = :id
                    ORDER BY id
                """),
                {"id": scenario_id},
            ).fetchall()

            if not mods_rows:
                raise ValueError(f"Escenario {scenario_id} no tiene modificaciones")

            logger.info("[ESC %d] %d modificaciones a aplicar", scenario_id, len(mods_rows))

            # ══════════════════════════════════════════════════════════════════
            # PASO 2 — Obtener ruta .inp BASE
            # ══════════════════════════════════════════════════════════════════
            logger.info("[ESC %d] Paso 2: Localizando modelo base...", scenario_id)

            inp_base_path = _get_base_inp_path(network_code)

            if not inp_base_path or not os.path.exists(inp_base_path):
                raise FileNotFoundError(f"La red '{network_code}' no tiene modelo activo en el repositorio de modelos")

            logger.info("[ESC %d] Modelo base: %s", scenario_id, inp_base_path)

            # =============================================================================
            # STEP 3 — Create a TEMPORARY copy (NEVER modify the base .inp)
            # =============================================================================
            logger.info("[ESC %d] Paso 3: Creando copia temporal...", scenario_id)

            # 7.5-hardening: transactional lock of the .inp using the Session's implicit transaction.
            db.execute(
                text("SELECT pg_advisory_xact_lock(hashtext('inp_lock_' || :mun))"),
                {"mun": network_code},
            )
            temp_dir = tempfile.mkdtemp(prefix=f"escenario_{scenario_id}_")
            temp_inp_path = os.path.join(temp_dir, "escenario.inp")
            shutil.copyfile(inp_base_path, temp_inp_path)
            db.commit()

            logger.info("[ESC %d] Copia temporal: %s", scenario_id, temp_inp_path)

            # =============================================================================
            # STEP 4 — Apply modifications to the temporary model
            # =============================================================================
            logger.info("[ESC %d] Paso 4: Aplicando modificaciones...", scenario_id)

            import wntr  # noqa: PLC0415
            from wntr.network import WaterNetworkModel  # noqa: PLC0415

            wn_mod = WaterNetworkModel(temp_inp_path)

            applied_mods = 0
            for mod_row in mods_rows:
                kind = mod_row[0]
                elem_id = mod_row[1]
                params = mod_row[2]

                # Parse JSONB → dict if it comes as a string
                if isinstance(params, str):
                    try:
                        params = json.loads(params)
                    except json.JSONDecodeError, TypeError:
                        params = {}
                elif not isinstance(params, dict):
                    params = {}

                _apply_change(wn_mod, kind, elem_id, params)
                applied_mods += 1

            # Guardar modelo modificado — WNTR 1.2.0 usa InpFile().write()
            wntr.epanet.InpFile().write(temp_inp_path, wn_mod)
            logger.info(
                "[ESC %d] Modelo modificado guardado (%d mods aplicadas)",
                scenario_id,
                applied_mods,
            )

            # =============================================================================
            # STEP 5 — Simulate BOTH models (base and modified)
            # =============================================================================
            logger.info("[ESC %d] Paso 5: Simulando ambos modelos...", scenario_id)

            # Simulate the BASE model (without modifications)
            wn_base = WaterNetworkModel(inp_base_path)
            base_pressures = simulate_pressures(wn_base, os.path.join(temp_dir, "base"))

            # Simulate the MODIFIED model (with changes)
            wn_mod_sim = WaterNetworkModel(temp_inp_path)
            mod_pressures = simulate_pressures(wn_mod_sim, os.path.join(temp_dir, "mod"))

            logger.info("[ESC %d] Simulación completada", scenario_id)

            # =============================================================================
            # STEP 6 — Compute deltas per node and hour and store them
            # =============================================================================
            logger.info("[ESC %d] Paso 6: Calculando deltas...", scenario_id)

            # Clear previous results if this is a re-simulation
            db.execute(
                text("DELETE FROM scenario_results WHERE scenario_id = :id"),
                {"id": scenario_id},
            )

            # Critical drop (RED light) from audit_rules (F5): without an active rule with a value no alert is marked.
            drop = RegulatoryService(db).critical_drop()
            critical_drop = drop["valor"]
            if critical_drop is None:
                logger.warning("[ESC %d] %s", scenario_id, drop["nota"])

            node_ids = [n for n in mod_pressures.columns if n in base_pressures.columns]
            # Hours that both simulations have
            num_timesteps = min(len(base_pressures), len(mod_pressures))
            before = base_pressures[node_ids].to_numpy(dtype=float)[:num_timesteps]
            after = mod_pressures[node_ids].to_numpy(dtype=float)[:num_timesteps]
            delta = after - before
            alerts = delta <= -critical_drop if critical_drop is not None else np.zeros(delta.shape, dtype=bool)
            # Losing every source is critical without any threshold; its pressure is stored as NULL ("Sin datos")
            lost = np.isnan(after) & ~np.isnan(before)
            alerts = alerts | lost
            nodes_without_supply = int(lost.any(axis=0).sum())

            processed_nodes = len(node_ids)
            # Nodes, not hours: a node that drops all day counts once
            critical_nodes = int(alerts.any(axis=0).sum())
            # COPY to a temporary table (E0e): with one INSERT per node and hour, a network of 1,592 nodes and
            # 49 hours kept the user waiting for minutes after a simulation of half a second.
            create_temp_table(db, "_carga_escenario", _RESULT_COLUMNS)
            inserted_records = copy_rows(
                db,
                "_carga_escenario",
                _RESULT_COLUMNS,
                (
                    (
                        str(node_id),
                        hour,
                        or_none(before[hour, k]),
                        or_none(after[hour, k]),
                        or_none(delta[hour, k]),
                        bool(alerts[hour, k]),
                    )
                    for k, node_id in enumerate(node_ids)
                    for hour in range(num_timesteps)
                ),
            )
            db.execute(
                text("""
                    INSERT INTO scenario_results
                        (scenario_id, node_id, simulation_hour,
                         base_pressure_mwc, modified_pressure_mwc,
                         pressure_delta_mwc, raised_alert)
                    SELECT :esc_id, node_id, simulation_hour, base_pressure_mwc, modified_pressure_mwc,
                           pressure_delta_mwc, raised_alert
                      FROM _carga_escenario
                """),
                {"esc_id": scenario_id},
            )

            logger.info(
                "[ESC %d] Deltas calculados: %d nodos, %d registros, %d alertas",
                scenario_id,
                processed_nodes,
                inserted_records,
                critical_nodes,
            )

            # =============================================================================
            # STEP 7 — Update the status and clean up
            # =============================================================================
            logger.info("[ESC %d] Paso 7: Finalizando...", scenario_id)

            notes = f"Nodos procesados: {processed_nodes}, Registros: {inserted_records}, " + (
                f"Nodos con caída crítica (de {critical_drop:g} mca o más): {critical_nodes}"
                if critical_drop is not None
                else "Caída crítica: sin regla vigente"
            )
            if nodes_without_supply:
                notes += f", Nodos que se quedan sin suministro: {nodes_without_supply}"

            db.execute(
                text("""
                    UPDATE scenarios
                    SET status = 'completado',
                        simulated_at = NOW(),
                        result_notes = :notes
                    WHERE id = :id
                """),
                {"id": scenario_id, "notes": notes},
            )
            db.commit()

            # Limpiar archivo temporal
            if temp_dir and os.path.exists(temp_dir):
                shutil.rmtree(temp_dir, ignore_errors=True)
                logger.info("[ESC %d] Temporal limpiado: %s", scenario_id, temp_dir)

            result = {
                "estado": "completado",
                "escenario_id": scenario_id,
                "nodos_procesados": processed_nodes,
                "registros_insertados": inserted_records,
                "nodos_criticos": critical_nodes,
                "mensaje": f"Simulación completada. {critical_nodes} nodos con caída crítica."
                + (f" {nodes_without_supply} se quedan sin suministro." if nodes_without_supply else ""),
            }

            logger.info("[ESC %d] ✅ COMPLETADO: %s", scenario_id, result)
            return result

        except Exception as exc:
            db.rollback()
            logger.error("[ESC %d] ❌ ERROR: %s", scenario_id, exc, exc_info=True)

            # Actualizar estado a error
            try:
                db.execute(
                    text("""
                        UPDATE scenarios
                        SET status = 'error', result_notes = :error
                        WHERE id = :id
                    """),
                    {"id": scenario_id, "error": str(exc)[:500]},
                )
                db.commit()
            except Exception:
                logger.error("[ESC %d] No se pudo actualizar estado a error", scenario_id, exc_info=True)

            # Clean up the temporary folder even if it failed
            if temp_dir and os.path.exists(temp_dir):
                shutil.rmtree(temp_dir, ignore_errors=True)

            return {"estado": "error", "escenario_id": scenario_id, "mensaje": str(exc)}


# ─── Funciones auxiliares ────────────────────────────────────────────────────


def _get_base_inp_path(network_code: str) -> str | None:
    """Local path of the network's active model (F11: ``ModelStore``, no shared volume) or None."""
    from api.tasks.active_model import active_path

    path = active_path(network_code)
    return str(path) if path.is_file() else None


def _apply_change(wn: Any, kind: str, elem_id: str, params: dict[str, Any]) -> None:
    """
    Applies a modification to the WNTR model.

    CRITICAL:
    - Use the LinkStatus enum, NEVER strings.
    - Only initial_status: in WNTR 1.5 `link.status` is read-only (in 1.2 it had a setter).
      initial_status is what is written to [STATUS] and what EpanetSimulator uses.
    - Use demand_timeseries_list[0].base_value for demands.
    - Diameters in WNTR are metres (mm / 1000).
    """
    from wntr.network import LinkStatus  # noqa: PLC0415

    logger.debug("[ESC MOD] %s en %s con params=%s", kind, elem_id, params)

    if kind in ("cerrar_valvula", "cerrar_tuberia"):
        # Any link (valve or pipe); F4 closes only the pipes when the model has no valves that isolate them.
        link = wn.get_link(elem_id)
        link.initial_status = LinkStatus.Closed

    elif kind == "abrir_valvula":
        link = wn.get_link(elem_id)
        link.initial_status = LinkStatus.Open

    elif kind == "cambiar_diametro":
        link = wn.get_link(elem_id)
        new_diameter_mm = params.get("diametro_mm", 150)
        link.diameter = float(new_diameter_mm) / 1000  # mm → m

    elif kind == "cambiar_rugosidad":
        link = wn.get_link(elem_id)
        new_roughness = params.get("rugosidad", 120)
        link.roughness = float(new_roughness)

    elif kind == "agregar_demanda":
        node = wn.get_node(elem_id)
        new_demand = float(params.get("demanda_ls", 1.0))
        # WNTR 1.x: demand_timeseries_list[0].base_value (public, NOT _base_value)
        tsl = getattr(node, "demand_timeseries_list", None)
        if tsl and len(tsl) > 0:
            # base_value is in m3/s (WNTR's SI); demand_ls arrives in L/s
            current = float(tsl[0].base_value)
            tsl[0].base_value = current + new_demand / 1000.0
        else:
            logger.warning("[ESC MOD] Nodo %s sin demand_timeseries_list. Saltando.", elem_id)

    elif kind == "quitar_demanda":
        node = wn.get_node(elem_id)
        tsl = getattr(node, "demand_timeseries_list", None)
        if tsl and len(tsl) > 0:
            tsl[0].base_value = 0.0

    elif kind == "cambiar_elevacion":
        node = wn.get_node(elem_id)
        new_elevation = float(params.get("elevacion_m", 50.0))
        node.elevation = new_elevation

    elif kind == "cerrar_bomba":
        link = wn.get_link(elem_id)
        link.initial_status = LinkStatus.Closed

    else:
        raise ValueError(f"Tipo de modificación no soportado: {kind}")

    logger.debug("[ESC MOD] ✅ Aplicada: %s en %s", kind, elem_id)


# =============================================================================
# F4: shutdown analysis of a pipe ("Analizar un cierre", /watermain)
# =============================================================================


@shared_task(name="api.tasks.scenarios.analyze_shutdown", bind=True)
def analyze_shutdown(self: Any, network_id: int, pipe_id: str, user_id: int | None = None) -> dict[str, Any]:
    """
    Analyses the shutdown of a pipe on the network's complete active model.

    It goes to the `simulation_interactive` queue through `task_routes` (`api.tasks.scenarios.*`), with
    its limit in `LIMITS`. The result (every node, no limit) is stored in `async_tasks` through
    TrackedTask and is read with GET /tasks/{task_id}.
    """
    import time

    from api.services.shutdown import analyze_shutdown as _analyze
    from api.tasks.progress import report

    t0 = time.monotonic()
    with task_session() as db:
        temp_dir = None
        try:
            network = (
                db.execute(
                    text("SELECT id, code, name, population FROM networks WHERE id = :id"),
                    {"id": network_id},
                )
                .mappings()
                .first()
            )
            if not network:
                return {"estado": "error", "mensaje": f"La red {network_id} no existe"}

            report(self, 10, "modelo", "Copiando el modelo activo de la red")
            inp_base = _get_base_inp_path(network["code"])
            if not inp_base or not os.path.exists(inp_base):
                return {
                    "estado": "error",
                    "mensaje": f"No se encontró el modelo activo de la red '{network['code']}'",
                }

            # Copy under the same lock as the scenarios: a half-promoted red_activa.inp is never read nor written.
            db.execute(text("SELECT pg_advisory_xact_lock(hashtext('inp_lock_' || :mun))"), {"mun": network["code"]})
            temp_dir = tempfile.mkdtemp(prefix=f"cierre_{network_id}_")
            copied = os.path.join(temp_dir, "modelo.inp")
            shutil.copyfile(inp_base, copied)
            with open(copied, "rb") as fh:
                model_sha256 = hashlib.file_digest(fh, "sha256").hexdigest()
            db.commit()
            # F24c (D-M2-7): breakdown of the whole task (the screen adds the queue and the polling)
            stages = {"copia_modelo": round(time.monotonic() - t0, 2)}
            wait_s = db.execute(
                text("SELECT EXTRACT(EPOCH FROM (now() - created_at)) FROM async_tasks WHERE id = :id"),
                {"id": self.request.id},
            ).scalar()
            if wait_s is not None:
                stages["cola_y_arranque"] = round(max(0.0, float(wait_s) - (time.monotonic() - t0)), 2)

            # Art. 61 minimum pressure for the population: RegulatoryService (F5), the same reader used by the audit
            # and the alerts.
            regulatory = RegulatoryService(db)
            minimum = regulatory.min_pressure(network["population"])
            # Drop that makes "affected" a node already below the minimum (F6 step 0): the same operational rule as the
            # scenarios.
            drop = regulatory.critical_drop()
            report(self, 30, "simulacion", "Aislando el tramo y simulando la red completa")
            try:
                result = _analyze(copied, pipe_id, minimum["valor"], temp_dir, drop["valor"])
            except ValueError as exc:
                return {"estado": "error", "mensaje": str(exc)}

            stages["motor"] = result["simulacion"]["segundos"]["total_motor"]
            t_location = time.monotonic()
            report(self, 85, "ubicacion", "Ubicando los nudos y la zona afectada")
            # Location of each node from the database (the same import of the .inp)
            coords = {
                f["id"]: (f["lon"], f["lat"])
                for f in db.execute(
                    text("""
                    SELECT id, ST_X(geom) AS lon, ST_Y(geom) AS lat
                      FROM nodes WHERE network_id = :mun
                """),
                    {"mun": network_id},
                ).mappings()
            }
            # F27 step 0A: shutdown zone = convex hull of the pipes of the isolated segment, with a 15 m margin (a
            # single pipe gives a strip).
            segment_pipes = result["aislamiento"]["segmento"]["tuberias"]
            zone = db.execute(
                text("""
                SELECT ST_AsGeoJSON(ST_Buffer(ST_ConvexHull(ST_Collect(geom))::geography, :margen)::geometry, 6),
                       count(*)
                  FROM pipes WHERE network_id = :mun AND id = ANY(:ids) AND geom IS NOT NULL
            """),
                {"mun": network_id, "ids": segment_pipes, "margen": SHUTDOWN_ZONE_MARGIN_M},
            ).one()
            result["zona_cierre"] = {
                "geometria": json.loads(zone[0]) if zone[0] else None,
                "tuberias_con_geometria": int(zone[1]),
                "tuberias_segmento": len(segment_pipes),
                "criterio": (
                    f"Envolvente convexa de las tuberías del segmento aislado, con {SHUTDOWN_ZONE_MARGIN_M:.0f} m de margen"
                ),
            }
            without_location = 0
            for n in result["nodos"]:
                lon, lat = coords.get(n["id"], (None, None))
                n["lon"] = float(lon) if lon is not None else None
                n["lat"] = float(lat) if lat is not None else None
                without_location += lon is None

            result.update(
                {
                    "estado": "completado",
                    "red": {"id": network["id"], "codigo": network["code"], "nombre": network["name"]},
                    "tuberia_id": pipe_id,
                    "modelo_sha256": model_sha256,  # E2a: the model that was really simulated
                    "regla_presion_minima": minimum,
                    "regla_caida": drop,
                    "nodos_sin_ubicacion": without_location,
                    # Neither the model nor the database stores users or population per node: they are not estimated.
                    "usuarios_afectados": None,
                    "poblacion_afectada": None,
                    "nota_usuarios": (
                        "Sin datos: el modelo no tiene usuarios ni población por nodo. "
                        "Se informa la demanda base del modelo en los nodos sin servicio."
                    ),
                    "duracion_s": round(time.monotonic() - t0, 2),
                }
            )
            stages["ubicacion"] = round(time.monotonic() - t_location, 2)
            stages["total_tarea"] = result["duracion_s"]
            result["simulacion"]["segundos_tarea"] = stages
            logger.info(
                "[CIERRE] red=%s tubería=%s modo=%s nodos=%d en %.2fs (base reutilizada: %s; motor: %s; tarea: %s)",
                network["code"],
                pipe_id,
                result["aislamiento"]["modo"],
                result["resumen"]["total_nodos"],
                result["duracion_s"],
                result["simulacion"]["base_reutilizada"],
                result["simulacion"].get("segundos"),
                stages,
            )
            return result
        except Exception as exc:
            db.rollback()
            logger.error("[CIERRE] red=%s tubería=%s: %s", network_id, pipe_id, exc, exc_info=True)
            return {"estado": "error", "mensaje": f"No se pudo simular el cierre: {exc}"}
        finally:
            if temp_dir:
                shutil.rmtree(temp_dir, ignore_errors=True)
