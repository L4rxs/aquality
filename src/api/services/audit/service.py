# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
Orquestación de auditorías (Semana 3): persistencia aislada del proyecto,
ejecución del motor, hallazgos, huella y dictamen PDF.

Archivos (F11): en el almacén de objetos, ``auditoria/{proyecto_id}/proyecto.inp``
y ``auditoria/{proyecto_id}/dictamen_{id_visible}.pdf`` (``AUD-…``, no
secuencial); nunca junto a los modelos de las redes. La API y los workers no
comparten ningún volumen.
"""

from __future__ import annotations

import json
import logging
import os
import shutil
import tempfile
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy import text
from sqlalchemy.orm import Session

from api.core.column_lists import columns
from api.services import documentos, firma
from api.services.auditoria import dictamen, motor
from api.services.normativo import ServicioNormativo

logger = logging.getLogger(__name__)


def url_verificacion(huella: str) -> str:
    base = os.getenv("PUBLIC_API_URL", "http://localhost:8000").rstrip("/")
    return f"{base}/api/v1/auditoria/verificar/{huella}"


def reglas_actuales(db: Session) -> dict[str, dict]:
    """
    Reglas que evalúa la auditoría, leídas por el ServicioNormativo (F5).
    Las operativas (`escenario='operacion'`) no entran en el dictamen.
    """
    return ServicioNormativo(db).reglas_auditoria()


DATOS_DECLARADOS = (
    "zona",
    "tipo_zona",
    "distancia_hidrantes_m",
    "dotacion_neta",
    "k1",
    "k2",
    "perdidas_pct",
    "altitud_msnm",
    "diametro_hidrante_mm",
    "densidad_hab_ha",
)


def datos_declarados(pr: dict) -> dict:
    """Lo que el proyecto declara para las reglas por zona y las comprobaciones de diseño (F27)."""
    out: dict = {}
    for k in DATOS_DECLARADOS:
        v = pr.get(k)
        out[k] = float(v) if v is not None and k not in ("zona", "tipo_zona") else v
    return out


def demanda_reemplazada(pr: dict) -> list[str]:
    """Nudos existentes cuya demanda atiende el proyecto, confirmados por el usuario (F27b, D-F11-8)."""
    return [d["nodo"] for d in (pr.get("demanda_existente") or []) if d.get("confirmado")]


def crear_proyecto(db: Session, analisis: dict, meta: dict, contenido: bytes, usuario_id: int | None) -> int:
    pid = db.execute(
        text("""
            INSERT INTO audit_projects (
                name, type, target_network_id, design_population, contractor, supervising_engineer,
                file_name, file_sha256, file_path, source_crs, detected_crs,
                inp_units, headloss_formula, node_count, pipe_count, diagnosis, network_geojson,
                connections, existing_demand, connection_radius_m, created_by, zone, zone_type, hydrant_spacing_m,
                net_supply_rate, k1, k2, losses_pct, altitude_masl, hydrant_diameter_mm, density_pop_ha
            ) VALUES (
                :nombre, :tipo, :target, :pob, :contratista, :interventor,
                :archivo, :sha, '', :crs, :det, :uni, :hl, :nn, :nt,
                CAST(:diag AS jsonb), CAST(:geo AS jsonb), CAST(:emp AS jsonb), CAST(:dem AS jsonb), :radio, :usr,
                :zona, :tipo_zona, :distancia_hidrantes_m, :dotacion_neta, :k1, :k2, :perdidas_pct, :altitud_msnm,
                :diametro_hidrante_mm, :densidad_hab_ha
            ) RETURNING id
        """),
        {
            "nombre": meta["nombre"],
            "tipo": meta["tipo"],
            "target": meta.get("red_objetivo_id"),
            "pob": meta["poblacion_diseno"],
            "contratista": meta.get("contratista"),
            "interventor": meta.get("interventor"),
            "archivo": meta["archivo_nombre"],
            "sha": analisis["sha256"],
            "crs": analisis["crs"]["origen"],
            "det": analisis["crs"]["detectado"],
            "uni": analisis["unidades"],
            "hl": analisis["formula_perdidas"],
            "nn": analisis["diagnostico"]["resumen"]["nodos"],
            "nt": analisis["diagnostico"]["resumen"]["tuberias"],
            "diag": json.dumps(analisis["diagnostico"]),
            "geo": json.dumps(analisis["geojson"]),
            "emp": json.dumps(analisis["empalmes"]),
            "dem": json.dumps(analisis.get("demanda_existente") or []),
            "radio": meta.get("radio_empalme_m"),
            "usr": usuario_id,
            **{k: meta.get(k) for k in DATOS_DECLARADOS},
        },
    ).scalar_one()
    ruta = documentos.guardar_bytes(f"auditoria/{pid}/proyecto.inp", contenido, tipo_contenido="text/plain")
    db.execute(text("UPDATE audit_projects SET file_path = :r WHERE id = :i"), {"r": ruta, "i": pid})
    db.commit()
    return pid


def coordenadas_elementos(geojson: dict) -> dict[str, tuple]:
    """Punto de cada nodo y punto medio (por vértices) de cada tramo, en EPSG:4326."""
    out = {}
    for f in geojson.get("features", []):
        g, pid = f["geometry"], f["properties"]["id"]
        if g["type"] == "Point":
            out[pid] = tuple(g["coordinates"])
        elif g["type"] == "LineString" and g["coordinates"]:
            c = g["coordinates"]
            out[pid] = tuple(c[len(c) // 2]) if len(c) > 2 else ((c[0][0] + c[-1][0]) / 2, (c[0][1] + c[-1][1]) / 2)
    return out


def ejecutar_run(db: Session, run_id: int) -> dict:
    """
    Corre la auditoría completa de un audit_run. Idempotente por estado (F3):
    un run ya completado devuelve su resultado sin repetirse, y una reentrega
    de Celery (worker caído) borra los hallazgos parciales antes de rehacerlo.
    """
    run = (
        db.execute(text(f"SELECT {columns('audit_runs')} FROM audit_runs WHERE id = :i"), {"i": run_id})
        .mappings()
        .first()
    )
    if not run:
        raise ValueError(f"Auditoría {run_id} no encontrada")
    if run["estado"] == "completado":
        logger.info("Auditoría %s ya completada: no se repite", run_id)
        resumen = run["resumen"] or {}
        return {
            "run_id": run_id,
            "veredicto": run["veredicto"],
            "huella_sha256": run["huella_sha256"],
            "pdf_sha256": run["pdf_sha256"],
            "incumplimientos": resumen.get("incumplimientos"),
            "advertencias": resumen.get("advertencias"),
        }
    pr = dict(
        db.execute(
            text(f"SELECT {columns('audit_projects')} FROM audit_projects WHERE id = :i"), {"i": run["project_id"]}
        )
        .mappings()
        .one()
    )

    db.execute(text("DELETE FROM audit_findings WHERE run_id = :i"), {"i": run_id})
    db.execute(
        text("UPDATE audit_runs SET status='ejecutando', error=NULL, completed_at=NULL WHERE id=:i"),
        {"i": run_id},
    )
    db.execute(text("UPDATE audit_projects SET status='auditando' WHERE id=:i"), {"i": pr["id"]})
    db.commit()
    try:
        reglas = reglas_actuales(db)
        ruta_exist, pob_exist, nombre_exist = None, None, None
        if pr["tipo"] == "ampliacion":
            from epanet.simulator import get_default_inp_path

            m = db.execute(
                text("SELECT code AS codigo, name AS nombre, population AS poblacion FROM networks WHERE id=:m"),
                {"m": pr["red_objetivo_id"]},
            ).fetchone()
            if not m:
                raise ValueError("La red existente asociada ya no existe")
            ruta_exist = str(get_default_inp_path(m[0]))
            pob_exist, nombre_exist = m[2], m[1]
            if not os.path.exists(ruta_exist):
                raise ValueError(f"No existe el modelo activo de la red '{m[0]}'")

        res = motor.auditar(
            str(documentos.ruta_local(pr["archivo_ruta"], pr["archivo_sha256"], ".inp")),
            pr["tipo"],
            pr["poblacion_diseno"],
            reglas,
            coordenadas_elementos(pr["geojson_red"]),
            pr["diagnostico"],
            pr["empalmes"],
            ruta_existente=ruta_exist,
            poblacion_existente=pob_exist,
            datos=datos_declarados(pr),
            demanda_reemplazada=demanda_reemplazada(pr),
        )
        snapshot = [reglas[k] for k in reglas]
        contenido = {
            "proyecto": {
                "id": pr["id"],
                "nombre": pr["nombre"],
                "tipo": pr["tipo"],
                "archivo_sha256": pr["archivo_sha256"],
                "poblacion_diseno": pr["poblacion_diseno"],
                # Clave del formato del contenido firmado (entra en la huella): se conserva
                # el nombre anterior a F13 para que la misma auditoría dé el mismo SHA-256.
                "target_municipio_id": pr["red_objetivo_id"],
                "datos_declarados": datos_declarados(pr),
                **({"demanda_reemplazada": demanda_reemplazada(pr)} if demanda_reemplazada(pr) else {}),
            },
            "run_id": run_id,
            "reglas": snapshot,
            "modo": res["modo"],
            "escenarios": res["escenarios"],
            "hallazgos": res["hallazgos"],
            "resumen": res["resumen"],
            "veredicto": res["veredicto"],
        }
        hu = motor.huella(contenido)

        if res["hallazgos"]:
            db.execute(
                text("""
                    INSERT INTO audit_findings (run_id, project_id, scenario, rule_code, article, source_type,
                        severity, element_type, element_id, value, limit_value, unit, hour, message, lon, lat)
                    VALUES (:run, :pid, :escenario, :regla_codigo, :articulo, :tipo_fuente, :severidad,
                        :elemento_tipo, :elemento_id, :valor, :limite, :unidad, :hora, :mensaje, :lon, :lat)
                """),
                # elemento_id es VARCHAR(80): un identificador más largo (que
                # EPANET tampoco admite, ID_LARGO_EPANET) se recorta al guardarlo;
                # el mensaje y el dictamen lo conservan completo.
                [
                    {
                        **h,
                        "tipo_fuente": h.get("tipo_fuente"),
                        "elemento_id": str(h["elemento_id"])[:80],
                        "run": run_id,
                        "pid": pr["id"],
                    }
                    for h in res["hallazgos"]
                ],
            )

        id_vis = str(run["id_visible"])
        trabajo = Path(tempfile.mkdtemp(prefix="aq_dictamen_"))
        ruta_trabajo = str(trabajo / f"dictamen_{id_vis}.pdf")
        # F27: el dictamen nace "pendiente de firma"; los datos de dibujo se guardan para
        # volver a generarlo con el bloque de firma sin recalcular nada.
        reglas_version = firma.version_reglas(snapshot)
        datos_render = {
            "proyecto": {
                k: v for k, v in pr.items() if k not in ("geojson_red", "diagnostico", "empalmes", "demanda_existente")
            },
            "run": {"id": run_id, "id_visible": id_vis},
            "reglas": snapshot,
            "resultado": res,
            "huella": hu,
            "url_verificacion": url_verificacion(hu),
            "red_existente": nombre_exist,
            "generado": datetime.now(UTC).isoformat(),
        }
        datos_render = json.loads(json.dumps(datos_render, default=str))
        dictamen.generar_pdf(
            ruta_trabajo,
            {
                **datos_render,
                "firma": None,
                "aval": firma.estado_aval(db, reglas_version),
                "reglas_version": reglas_version,
            },
        )
        pdf_sha = dictamen.sha256_archivo(ruta_trabajo)
        ruta_pdf = documentos.guardar_archivo(
            ruta_trabajo, f"auditoria/{pr['id']}/dictamen_{id_vis}.pdf", tipo_contenido="application/pdf"
        )
        shutil.rmtree(trabajo, ignore_errors=True)

        db.execute(
            text("""
                UPDATE audit_runs SET status='completado', hydraulic_mode=:modo,
                    rules_snapshot=CAST(:reglas AS jsonb), scenarios=CAST(:esc AS jsonb),
                    summary=CAST(:res AS jsonb), verdict=:ver, fingerprint_sha256=:hu,
                    pdf_path=:pdf, pdf_sha256=:psha, completed_at=NOW(),
                    model_version_id=(SELECT model_version_id FROM networks WHERE id = :target)
                WHERE id=:i
            """),
            {
                "modo": res["modo"],
                "reglas": json.dumps(snapshot, default=str),
                "esc": json.dumps(res["escenarios"], default=str),
                "res": json.dumps(res["resumen"], default=str),
                "ver": res["veredicto"],
                "hu": hu,
                "pdf": ruta_pdf,
                "psha": pdf_sha,
                "target": pr["red_objetivo_id"],
                "i": run_id,
            },
        )
        db.execute(text("UPDATE audit_projects SET status='auditado' WHERE id=:i"), {"i": pr["id"]})
        firma.registrar_pendiente(
            db,
            tipo="dictamen_auditoria",
            referencia_id=run_id,
            titulo=f"Dictamen de auditoría {id_vis} · {pr['nombre']}",
            huella_contenido=hu,
            datos_render=datos_render,
            pdf_base_ruta=ruta_pdf,
            reglas_version=reglas_version,
        )
        db.commit()
        return {
            "run_id": run_id,
            "veredicto": res["veredicto"],
            "huella_sha256": hu,
            "pdf_sha256": pdf_sha,
            "incumplimientos": res["resumen"]["incumplimientos"],
            "advertencias": res["resumen"]["advertencias"],
        }
    except Exception as exc:
        db.rollback()
        logger.exception("Auditoría %s falló", run_id)
        db.execute(
            text("UPDATE audit_runs SET status='error', error=:e, completed_at=NOW() WHERE id=:i"),
            {"e": str(exc)[:2000], "i": run_id},
        )
        db.execute(text("UPDATE audit_projects SET status='error' WHERE id=:i"), {"i": pr["id"]})
        db.commit()
        raise
