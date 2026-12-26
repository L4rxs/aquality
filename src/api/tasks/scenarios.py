# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
Fase 4B: Task de Simulación de Escenarios Hidráulicos What-If.

Este módulo ejecuta simulaciones comparativas:
1. Carga modelo BASE (calibrado)
2. Crea copia temporal (tempfile.mkdtemp)
3. Aplica modificaciones del escenario
4. Simula AMBOS modelos con WNTR (EpanetSimulator)
5. Calcula delta presión por nodo por hora
6. Guarda resultados con semáforo de colores

CRÍTICO: Esta tarea va al queue "simulacion_interactiva" (concurrency=1)
porque usa WNTR que NO es thread-safe.

Semáforo de colores:
    🟢 VERDE:    delta > 0       → La modificación MEJORA presión
    🟡 AMARILLO: -5 < delta ≤ 0  → Leve degradación, aceptable
    🔴 ROJO:     delta ≤ -5 mca  → Caída crítica, riesgo servicio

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

# ─── Rutas de modelos desde entorno (patrón heredado de calibration.py) ──────
# Margen de la zona de cierre alrededor de las tuberías del segmento aislado (m; paso 0A de F27)
MARGEN_ZONA_CIERRE_M = 15.0


# ─── Punto de entrada Celery ─────────────────────────────────────────────────


@shared_task(name="api.tasks.scenarios.run_scenario_simulation")
def run_scenario_simulation(
    escenario_id: int,
    red_id: int,
    red_codigo: str,
    usuario_id: int,
) -> dict[str, Any]:
    """
    Ejecutar simulación completa de un escenario what-if.

    Pipeline:
        PASO 1: Leer modificaciones desde BD
        PASO 2: Obtener ruta .inp BASE (no modificar el original)
        PASO 3: Crear copia TEMPORAL (tempfile.mkdtemp)
        PASO 4: Aplicar modificaciones a la copia
        PASO 5: Simular AMBOS modelos (base y modificado)
        PASO 6: Calcular deltas por nodo por hora
        PASO 7: Actualizar estado → 'completado'

    Args:
        escenario_id: ID del escenario en BD
        red_id: ID de la red
        red_codigo: Código de la red (ej: 'cerete')
        usuario_id: ID del usuario que inició la simulación

    Returns:
        Dict con resultado: {"estado": "completado"/"error", "resumen": {...}}
    """
    with sesion_de_tarea() as db:
        temp_dir = None

        try:
            # ══════════════════════════════════════════════════════════════════
            # PASO 1 — Leer datos del escenario y modificaciones
            # ══════════════════════════════════════════════════════════════════
            logger.info("[ESC %d] Paso 1: Leyendo datos del escenario...", escenario_id)

            esc_row = db.execute(
                text("""
                    SELECT e.id, e.name AS nombre, m.code AS codigo
                    FROM scenarios e
                    JOIN networks m ON e.network_id = m.id
                    WHERE e.id = :id
                """),
                {"id": escenario_id},
            ).fetchone()

            if not esc_row:
                raise ValueError(f"Escenario {escenario_id} no encontrado en BD")

            # Obtener modificaciones
            mods_rows = db.execute(
                text("""
                    SELECT type AS tipo, element_id AS elemento_id, parameters AS parametros
                    FROM scenario_changes
                    WHERE scenario_id = :id
                    ORDER BY id
                """),
                {"id": escenario_id},
            ).fetchall()

            if not mods_rows:
                raise ValueError(f"Escenario {escenario_id} no tiene modificaciones")

            logger.info("[ESC %d] %d modificaciones a aplicar", escenario_id, len(mods_rows))

            # ══════════════════════════════════════════════════════════════════
            # PASO 2 — Obtener ruta .inp BASE
            # ══════════════════════════════════════════════════════════════════
            logger.info("[ESC %d] Paso 2: Localizando modelo base...", escenario_id)

            inp_base_path = _obtener_ruta_inp_base(red_codigo)

            if not inp_base_path or not os.path.exists(inp_base_path):
                raise FileNotFoundError(f"La red '{red_codigo}' no tiene modelo activo en el repositorio de modelos")

            logger.info("[ESC %d] Modelo base: %s", escenario_id, inp_base_path)

            # ══════════════════════════════════════════════════════════════════
            # PASO 3 — Crear copia TEMPORAL (NUNCA modificar .inp base)
            # ══════════════════════════════════════════════════════════════════
            logger.info("[ESC %d] Paso 3: Creando copia temporal...", escenario_id)

            # 7.5-hardening: lock transaccional del .inp usando la transaccion implicita de la Session.
            db.execute(
                text("SELECT pg_advisory_xact_lock(hashtext('inp_lock_' || :mun))"),
                {"mun": red_codigo},
            )
            temp_dir = tempfile.mkdtemp(prefix=f"escenario_{escenario_id}_")
            temp_inp_path = os.path.join(temp_dir, "escenario.inp")
            shutil.copyfile(inp_base_path, temp_inp_path)
            db.commit()

            logger.info("[ESC %d] Copia temporal: %s", escenario_id, temp_inp_path)

            # ══════════════════════════════════════════════════════════════════
            # PASO 4 — Aplicar modificaciones al modelo temporal
            # ══════════════════════════════════════════════════════════════════
            logger.info("[ESC %d] Paso 4: Aplicando modificaciones...", escenario_id)

            import wntr  # noqa: PLC0415
            from wntr.network import WaterNetworkModel  # noqa: PLC0415

            wn_mod = WaterNetworkModel(temp_inp_path)

            mods_aplicadas = 0
            for mod_row in mods_rows:
                tipo = mod_row[0]
                elem_id = mod_row[1]
                params = mod_row[2]

                # Parsear JSONB → dict si viene como string
                if isinstance(params, str):
                    try:
                        params = json.loads(params)
                    except json.JSONDecodeError, TypeError:
                        params = {}
                elif not isinstance(params, dict):
                    params = {}

                _aplicar_modificacion(wn_mod, tipo, elem_id, params)
                mods_aplicadas += 1

            # Guardar modelo modificado — WNTR 1.2.0 usa InpFile().write()
            wntr.epanet.InpFile().write(temp_inp_path, wn_mod)
            logger.info(
                "[ESC %d] Modelo modificado guardado (%d mods aplicadas)",
                escenario_id,
                mods_aplicadas,
            )

            # ══════════════════════════════════════════════════════════════════
            # PASO 5 — Simular AMBOS modelos (base y modificado)
            # ══════════════════════════════════════════════════════════════════
            logger.info("[ESC %d] Paso 5: Simulando ambos modelos...", escenario_id)

            from wntr.sim import EpanetSimulator  # noqa: PLC0415

            # Simular modelo BASE (sin modificaciones)
            wn_base = WaterNetworkModel(inp_base_path)
            res_base = EpanetSimulator(wn_base).run_sim(file_prefix=os.path.join(temp_dir, "base"))

            # Simular modelo MODIFICADO (con cambios)
            wn_mod_sim = WaterNetworkModel(temp_inp_path)
            res_mod = EpanetSimulator(wn_mod_sim).run_sim(file_prefix=os.path.join(temp_dir, "mod"))

            logger.info("[ESC %d] Simulación completada", escenario_id)

            # ══════════════════════════════════════════════════════════════════
            # PASO 6 — Calcular deltas por nodo por hora y guardar en BD
            # ══════════════════════════════════════════════════════════════════
            logger.info("[ESC %d] Paso 6: Calculando deltas...", escenario_id)

            presiones_base = res_base.node["pressure"]
            presiones_mod = res_mod.node["pressure"]

            # Limpiar resultados anteriores si estamos re-simulando
            db.execute(
                text("DELETE FROM scenario_results WHERE scenario_id = :id"),
                {"id": escenario_id},
            )

            nodos_procesados = 0
            nodos_criticos = 0
            registros_insertados = 0

            # Caída crítica (semáforo ROJO) desde audit_rules (F5): sin regla
            # activa con valor no se marca ninguna alerta.
            caida = ServicioNormativo(db).caida_critica()
            caida_critica = caida["valor"]
            if caida_critica is None:
                logger.warning("[ESC %d] %s", escenario_id, caida["nota"])

            # Determinar horas disponibles (timesteps de la simulación)
            num_timesteps = min(len(presiones_base), len(presiones_mod))

            for nodo_id in presiones_mod.columns:
                if nodo_id not in presiones_base.columns:
                    continue

                for hora_idx in range(num_timesteps):
                    try:
                        pres_base = float(presiones_base.iloc[hora_idx][nodo_id])
                        pres_mod = float(presiones_mod.iloc[hora_idx][nodo_id])
                    except KeyError, IndexError, ValueError:
                        continue

                    delta = pres_mod - pres_base
                    alerta = caida_critica is not None and delta <= -caida_critica

                    if alerta:
                        nodos_criticos += 1

                    db.execute(
                        text("""
                            INSERT INTO scenario_results
                                (scenario_id, node_id, simulation_hour,
                                 base_pressure_mwc, modified_pressure_mwc,
                                 pressure_delta_mwc, raised_alert)
                            VALUES
                                (:esc_id, :nodo, :hora,
                                 :pres_base, :pres_mod,
                                 :delta, :alerta)
                        """),
                        {
                            "esc_id": escenario_id,
                            "nodo": str(nodo_id),
                            "hora": hora_idx,
                            "pres_base": round(pres_base, 4),
                            "pres_mod": round(pres_mod, 4),
                            "delta": round(delta, 4),
                            "alerta": alerta,
                        },
                    )
                    registros_insertados += 1

                nodos_procesados += 1

            logger.info(
                "[ESC %d] Deltas calculados: %d nodos, %d registros, %d alertas",
                escenario_id,
                nodos_procesados,
                registros_insertados,
                nodos_criticos,
            )

            # ══════════════════════════════════════════════════════════════════
            # PASO 7 — Actualizar estado y limpiar temporal
            # ══════════════════════════════════════════════════════════════════
            logger.info("[ESC %d] Paso 7: Finalizando...", escenario_id)

            notas = (
                f"Nodos procesados: {nodos_procesados}, "
                f"Registros: {registros_insertados}, "
                f"Nodos críticos (delta <= -5mca): {nodos_criticos}"
            )

            db.execute(
                text("""
                    UPDATE scenarios
                    SET status = 'completado',
                        simulated_at = NOW(),
                        result_notes = :notas
                    WHERE id = :id
                """),
                {"id": escenario_id, "notas": notas},
            )
            db.commit()

            # Limpiar archivo temporal
            if temp_dir and os.path.exists(temp_dir):
                shutil.rmtree(temp_dir, ignore_errors=True)
                logger.info("[ESC %d] Temporal limpiado: %s", escenario_id, temp_dir)

            resultado = {
                "estado": "completado",
                "escenario_id": escenario_id,
                "nodos_procesados": nodos_procesados,
                "registros_insertados": registros_insertados,
                "nodos_criticos": nodos_criticos,
                "mensaje": f"Simulación completada. {nodos_criticos} nodos con caída crítica.",
            }

            logger.info("[ESC %d] ✅ COMPLETADO: %s", escenario_id, resultado)
            return resultado

        except Exception as exc:
            db.rollback()
            logger.error("[ESC %d] ❌ ERROR: %s", escenario_id, exc, exc_info=True)

            # Actualizar estado a error
            try:
                db.execute(
                    text("""
                        UPDATE scenarios
                        SET status = 'error', result_notes = :error
                        WHERE id = :id
                    """),
                    {"id": escenario_id, "error": str(exc)[:500]},
                )
                db.commit()
            except Exception:
                logger.error("[ESC %d] No se pudo actualizar estado a error", escenario_id, exc_info=True)

            # Limpiar temporal incluso si falló
            if temp_dir and os.path.exists(temp_dir):
                shutil.rmtree(temp_dir, ignore_errors=True)

            return {"estado": "error", "escenario_id": escenario_id, "mensaje": str(exc)}


# ─── Funciones auxiliares ────────────────────────────────────────────────────


def _obtener_ruta_inp_base(red_codigo: str) -> str | None:
    """Ruta local del modelo activo de la red (F11: ``ModelStore``, sin volumen compartido) o None."""
    from api.tasks.modelo_activo import ruta_activa

    ruta = ruta_activa(red_codigo)
    return str(ruta) if ruta.is_file() else None


def _aplicar_modificacion(wn: Any, tipo: str, elem_id: str, params: dict[str, Any]) -> None:
    """
    Aplicar una modificación al modelo WNTR.

    CRÍTICO:
    - Usar LinkStatus enum, NUNCA strings.
    - Solo initial_status: en WNTR 1.5 `link.status` es de solo lectura (en
      1.2 tenía setter). initial_status es lo que se escribe en [STATUS] y lo
      que usa EpanetSimulator.
    - Usar demand_timeseries_list[0].base_value para demandas.
    - Diámetros en WNTR son metros (mm / 1000).
    """
    from wntr.network import LinkStatus  # noqa: PLC0415

    logger.debug("[ESC MOD] %s en %s con params=%s", tipo, elem_id, params)

    if tipo in ("cerrar_valvula", "cerrar_tuberia"):
        # Cualquier enlace (válvula o tubería); F4 cierra tuberías solas
        # cuando el modelo no tiene válvulas que las aíslen.
        link = wn.get_link(elem_id)
        link.initial_status = LinkStatus.Closed

    elif tipo == "abrir_valvula":
        link = wn.get_link(elem_id)
        link.initial_status = LinkStatus.Open

    elif tipo == "cambiar_diametro":
        link = wn.get_link(elem_id)
        nuevo_diam_mm = params.get("diametro_mm", 150)
        link.diameter = float(nuevo_diam_mm) / 1000  # mm → m

    elif tipo == "cambiar_rugosidad":
        link = wn.get_link(elem_id)
        nueva_rug = params.get("rugosidad", 120)
        link.roughness = float(nueva_rug)

    elif tipo == "agregar_demanda":
        nodo = wn.get_node(elem_id)
        nueva_dem = float(params.get("demanda_ls", 1.0))
        # WNTR 1.x: demand_timeseries_list[0].base_value (público, NO _base_value)
        tsl = getattr(nodo, "demand_timeseries_list", None)
        if tsl and len(tsl) > 0:
            # base_value está en m3/s (SI de WNTR); demanda_ls llega en L/s
            actual = float(tsl[0].base_value)
            tsl[0].base_value = actual + nueva_dem / 1000.0
        else:
            logger.warning("[ESC MOD] Nodo %s sin demand_timeseries_list. Saltando.", elem_id)

    elif tipo == "quitar_demanda":
        nodo = wn.get_node(elem_id)
        tsl = getattr(nodo, "demand_timeseries_list", None)
        if tsl and len(tsl) > 0:
            tsl[0].base_value = 0.0

    elif tipo == "cambiar_elevacion":
        nodo = wn.get_node(elem_id)
        nueva_elev = float(params.get("elevacion_m", 50.0))
        nodo.elevation = nueva_elev

    elif tipo == "cerrar_bomba":
        link = wn.get_link(elem_id)
        link.initial_status = LinkStatus.Closed

    else:
        raise ValueError(f"Tipo de modificación no soportado: {tipo}")

    logger.debug("[ESC MOD] ✅ Aplicada: %s en %s", tipo, elem_id)


# ═══════════════════════════════════════════════════════════════════════════
# F4: análisis de cierre de una tubería ("Analizar un cierre", /watermain)
# ═══════════════════════════════════════════════════════════════════════════


@shared_task(name="api.tasks.scenarios.analizar_cierre", bind=True)
def analizar_cierre(self: Any, red_id: int, tuberia_id: str, usuario_id: int | None = None) -> dict[str, Any]:
    """
    Analiza el cierre de una tubería sobre el modelo activo completo de la red.

    Va a la cola `simulacion_interactiva` por `task_routes`
    (`api.tasks.scenarios.*`), con su límite en `LIMITES`. El resultado
    (todos los nodos, sin límite) queda en `async_tasks.resultado` a través
    de TareaRastreada y se consulta con GET /tareas/{task_id}.
    """
    import time

    from api.services.cierre import analizar_cierre as _analizar
    from api.tasks.progreso import informar

    t0 = time.monotonic()
    with sesion_de_tarea() as db:
        temp_dir = None
        try:
            red = (
                db.execute(
                    text(
                        "SELECT id, code AS codigo, name AS nombre, population AS poblacion FROM networks WHERE id = :id"
                    ),
                    {"id": red_id},
                )
                .mappings()
                .first()
            )
            if not red:
                return {"estado": "error", "mensaje": f"La red {red_id} no existe"}

            informar(self, 10, "modelo", "Copiando el modelo activo de la red")
            inp_base = _obtener_ruta_inp_base(red["codigo"])
            if not inp_base or not os.path.exists(inp_base):
                return {
                    "estado": "error",
                    "mensaje": f"No se encontró el modelo activo de la red '{red['codigo']}'",
                }

            # Copia bajo el mismo candado que los escenarios: nunca se lee un
            # red_activa.inp a medio promover ni se escribe en él.
            db.execute(text("SELECT pg_advisory_xact_lock(hashtext('inp_lock_' || :mun))"), {"mun": red["codigo"]})
            temp_dir = tempfile.mkdtemp(prefix=f"cierre_{red_id}_")
            copia = os.path.join(temp_dir, "modelo.inp")
            shutil.copyfile(inp_base, copia)
            db.commit()
            # F24c (D-M2-7): desglose de la tarea completa (la pantalla suma la cola y el sondeo)
            etapas = {"copia_modelo": round(time.monotonic() - t0, 2)}
            espera = db.execute(
                text("SELECT EXTRACT(EPOCH FROM (now() - created_at)) FROM async_tasks WHERE id = :id"),
                {"id": self.request.id},
            ).scalar()
            if espera is not None:
                etapas["cola_y_arranque"] = round(max(0.0, float(espera) - (time.monotonic() - t0)), 2)

            # Presión mínima del Art. 61 según la población: ServicioNormativo (F5),
            # el mismo lector que usan la auditoría y las alertas.
            normativo = ServicioNormativo(db)
            minimo = normativo.presion_minima(red["poblacion"])
            # Caída que hace "afectado" a un nodo que ya estaba bajo la mínima
            # (paso 0 de F6): la misma regla operativa de los escenarios.
            caida = normativo.caida_critica()
            informar(self, 30, "simulacion", "Aislando el tramo y simulando la red completa")
            try:
                resultado = _analizar(copia, tuberia_id, minimo["valor"], temp_dir, caida["valor"])
            except ValueError as exc:
                return {"estado": "error", "mensaje": str(exc)}

            etapas["motor"] = resultado["simulacion"]["segundos"]["total_motor"]
            t_ubicacion = time.monotonic()
            informar(self, 85, "ubicacion", "Ubicando los nudos y la zona afectada")
            # Ubicación de cada nodo desde la base (la misma importación del .inp)
            coords = {
                f["id"]: (f["lon"], f["lat"])
                for f in db.execute(
                    text("""
                    SELECT id, ST_X(geom) AS lon, ST_Y(geom) AS lat
                      FROM nodes WHERE network_id = :mun
                """),
                    {"mun": red_id},
                ).mappings()
            }
            # Paso 0A de F27: zona de cierre = envolvente convexa de las tuberías del
            # segmento aislado, con un margen de 15 m (una sola tubería da una franja).
            tuberias_segmento = resultado["aislamiento"]["segmento"]["tuberias"]
            zona = db.execute(
                text("""
                SELECT ST_AsGeoJSON(ST_Buffer(ST_ConvexHull(ST_Collect(geom))::geography, :margen)::geometry, 6),
                       count(*)
                  FROM pipes WHERE network_id = :mun AND id = ANY(:ids) AND geom IS NOT NULL
            """),
                {"mun": red_id, "ids": tuberias_segmento, "margen": MARGEN_ZONA_CIERRE_M},
            ).one()
            resultado["zona_cierre"] = {
                "geometria": json.loads(zona[0]) if zona[0] else None,
                "tuberias_con_geometria": int(zona[1]),
                "tuberias_segmento": len(tuberias_segmento),
                "criterio": (
                    f"Envolvente convexa de las tuberías del segmento aislado, con {MARGEN_ZONA_CIERRE_M:.0f} m de margen"
                ),
            }
            sin_ubicacion = 0
            for n in resultado["nodos"]:
                lon, lat = coords.get(n["id"], (None, None))
                n["lon"] = float(lon) if lon is not None else None
                n["lat"] = float(lat) if lat is not None else None
                sin_ubicacion += lon is None

            resultado.update(
                {
                    "estado": "completado",
                    "red": {"id": red["id"], "codigo": red["codigo"], "nombre": red["nombre"]},
                    "tuberia_id": tuberia_id,
                    "regla_presion_minima": minimo,
                    "regla_caida": caida,
                    "nodos_sin_ubicacion": sin_ubicacion,
                    # Ni el modelo ni la base guardan usuarios o población por nodo:
                    # no se estiman.
                    "usuarios_afectados": None,
                    "poblacion_afectada": None,
                    "nota_usuarios": (
                        "Sin datos: el modelo no tiene usuarios ni población por nodo. "
                        "Se informa la demanda base del modelo en los nodos sin servicio."
                    ),
                    "duracion_s": round(time.monotonic() - t0, 2),
                }
            )
            etapas["ubicacion"] = round(time.monotonic() - t_ubicacion, 2)
            etapas["total_tarea"] = resultado["duracion_s"]
            resultado["simulacion"]["segundos_tarea"] = etapas
            logger.info(
                "[CIERRE] red=%s tubería=%s modo=%s nodos=%d en %.2fs (base reutilizada: %s; motor: %s; tarea: %s)",
                red["codigo"],
                tuberia_id,
                resultado["aislamiento"]["modo"],
                resultado["resumen"]["total_nodos"],
                resultado["duracion_s"],
                resultado["simulacion"]["base_reutilizada"],
                resultado["simulacion"].get("segundos"),
                etapas,
            )
            return resultado
        except Exception as exc:
            db.rollback()
            logger.error("[CIERRE] red=%s tubería=%s: %s", red_id, tuberia_id, exc, exc_info=True)
            return {"estado": "error", "mensaje": f"No se pudo simular el cierre: {exc}"}
        finally:
            if temp_dir:
                shutil.rmtree(temp_dir, ignore_errors=True)
