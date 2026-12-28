# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
Orchestration of audits (week 3): isolated persistence of the project, engine run,
findings, fingerprint and opinion PDF.

Files (F11): in the object storage, ``auditoria/{project_id}/proyecto.inp`` and
``auditoria/{project_id}/dictamen_{visible_id}.pdf`` (``AUD-…``, not sequential); never next
to the networks' models. The API and the workers share no volume.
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

from api.core.stored_json import PROJECT_STORED_KEYS
from api.services import documents, signature
from api.services.audit import opinion, rules_engine
from api.services.regulatory import RegulatoryService

logger = logging.getLogger(__name__)


def verification_url(fingerprint: str) -> str:
    """Address of the QR of the PDF: the printed one never changes (``audit.printed_links``)."""
    base = os.getenv("PUBLIC_API_URL", "http://localhost:8000").rstrip("/")
    return f"{base}/api/v1/auditoria/verificar/{fingerprint}"


def current_rules(db: Session) -> dict[str, dict]:
    """
    Rules the audit evaluates, read by the RegulatoryService (F5).
    The operational ones (`scenario='operacion'`) do not go into the opinion.
    """
    return RegulatoryService(db).audit_rules()


# Columns of `audit_projects`; the audit freezes them with the keys of `PROJECT_STORED_KEYS`.
DECLARED_DATA = (
    "zone",
    "zone_type",
    "hydrant_spacing_m",
    "net_supply_rate",
    "k1",
    "k2",
    "losses_pct",
    "altitude_masl",
    "hydrant_diameter_mm",
    "density_pop_ha",
)


def declared_data(pr: dict) -> dict:
    """What the project declares for the rules by zone and the design checks (F27)."""
    out: dict = {}
    for k in DECLARED_DATA:
        v = pr.get(k)
        out[PROJECT_STORED_KEYS.get(k, k)] = float(v) if v is not None and k not in ("zone", "zone_type") else v
    return out


def replaced_demand(pr: dict) -> list[str]:
    """Existing nodes whose demand the project serves, confirmed by the user (F27b, D-F11-8)."""
    return [d["nodo"] for d in (pr.get("existing_demand") or []) if d.get("confirmado")]


def create_project(db: Session, analysis: dict, meta: dict, content: bytes, user_id: int | None) -> int:
    pid = db.execute(
        text("""
            INSERT INTO audit_projects (
                name, type, target_network_id, design_population, contractor, supervising_engineer,
                file_name, file_sha256, file_path, source_crs, detected_crs,
                inp_units, headloss_formula, node_count, pipe_count, diagnosis, network_geojson,
                connections, existing_demand, connection_radius_m, created_by, zone, zone_type, hydrant_spacing_m,
                net_supply_rate, k1, k2, losses_pct, altitude_masl, hydrant_diameter_mm, density_pop_ha
            ) VALUES (
                :name, :type, :target, :pob, :contractor, :supervising_engineer,
                :file, :sha, '', :crs, :det, :uni, :hl, :nn, :nt,
                CAST(:diag AS jsonb), CAST(:geo AS jsonb), CAST(:emp AS jsonb), CAST(:dem AS jsonb), :radius, :usr,
                :zone, :zone_type, :hydrant_spacing_m, :net_supply_rate, :k1, :k2, :losses_pct, :altitude_masl,
                :hydrant_diameter_mm, :density_pop_ha
            ) RETURNING id
        """),
        {
            "name": meta["name"],
            "type": meta["type"],
            "target": meta.get("target_network_id"),
            "pob": meta["design_population"],
            "contractor": meta.get("contractor"),
            "supervising_engineer": meta.get("supervising_engineer"),
            "file": meta["file_name"],
            "sha": analysis["sha256"],
            "crs": analysis["crs"]["origen"],
            "det": analysis["crs"]["detectado"],
            "uni": analysis["unidades"],
            "hl": analysis["formula_perdidas"],
            "nn": analysis["diagnostico"]["resumen"]["nodos"],
            "nt": analysis["diagnostico"]["resumen"]["tuberias"],
            "diag": json.dumps(analysis["diagnostico"]),
            "geo": json.dumps(analysis["geojson"]),
            "emp": json.dumps(analysis["empalmes"]),
            "dem": json.dumps(analysis.get("demanda_existente") or []),
            "radius": meta.get("connection_radius_m"),
            "usr": user_id,
            **{k: meta.get(k) for k in DECLARED_DATA},
        },
    ).scalar_one()
    path = documents.save_bytes(f"auditoria/{pid}/proyecto.inp", content, content_type="text/plain")
    db.execute(text("UPDATE audit_projects SET file_path = :r WHERE id = :i"), {"r": path, "i": pid})
    db.commit()
    return pid


def element_coordinates(geojson: dict) -> dict[str, tuple]:
    """Point of each node and midpoint (by vertices) of each stretch, in EPSG:4326."""
    out = {}
    for f in geojson.get("features", []):
        g, pid = f["geometry"], f["properties"]["id"]
        if g["type"] == "Point":
            out[pid] = tuple(g["coordinates"])
        elif g["type"] == "LineString" and g["coordinates"]:
            c = g["coordinates"]
            out[pid] = tuple(c[len(c) // 2]) if len(c) > 2 else ((c[0][0] + c[-1][0]) / 2, (c[0][1] + c[-1][1]) / 2)
    return out


def execute_run(db: Session, run_id: int) -> dict:
    """
    Runs the full audit of an audit_run. Idempotent by status (F3): a completed run returns
    its result without repeating, and a Celery redelivery (dead worker) deletes the partial
    findings before redoing it.
    """
    run = db.execute(text("SELECT * FROM audit_runs WHERE id = :i"), {"i": run_id}).mappings().first()
    if not run:
        raise ValueError(f"Auditoría {run_id} no encontrada")
    if run["status"] == "completado":
        logger.info("Auditoría %s ya completada: no se repite", run_id)
        summary = run["summary"] or {}
        return {
            "run_id": run_id,
            "veredicto": run["verdict"],
            "huella_sha256": run["fingerprint_sha256"],
            "pdf_sha256": run["pdf_sha256"],
            "incumplimientos": summary.get("incumplimientos"),
            "advertencias": summary.get("advertencias"),
        }
    pr = dict(db.execute(text("SELECT * FROM audit_projects WHERE id = :i"), {"i": run["project_id"]}).mappings().one())

    db.execute(text("DELETE FROM audit_findings WHERE run_id = :i"), {"i": run_id})
    db.execute(
        text("UPDATE audit_runs SET status='ejecutando', error=NULL, completed_at=NULL WHERE id=:i"),
        {"i": run_id},
    )
    db.execute(text("UPDATE audit_projects SET status='auditando' WHERE id=:i"), {"i": pr["id"]})
    db.commit()
    try:
        rules = current_rules(db)
        existing_path, existing_population, existing_name, existing_demo = None, None, None, False
        if pr["type"] == "ampliacion":
            from epanet.simulator import get_default_inp_path

            m = db.execute(
                text("SELECT code, name, population, is_demo FROM networks WHERE id=:m"),
                {"m": pr["target_network_id"]},
            ).fetchone()
            if not m:
                raise ValueError("La red existente asociada ya no existe")
            existing_path = str(get_default_inp_path(m[0]))
            existing_population, existing_name, existing_demo = m[2], m[1], bool(m[3])
            if not os.path.exists(existing_path):
                raise ValueError(f"No existe el modelo activo de la red '{m[0]}'")

        res = rules_engine.run_audit(
            str(documents.local_path(pr["file_path"], pr["file_sha256"], ".inp")),
            pr["type"],
            pr["design_population"],
            rules,
            element_coordinates(pr["network_geojson"]),
            pr["diagnosis"],
            pr["connections"],
            existing_path=existing_path,
            existing_population=existing_population,
            data=declared_data(pr),
            replaced_demand=replaced_demand(pr),
        )
        snapshot = [rules[k] for k in rules]
        content = {
            "proyecto": {
                "id": pr["id"],
                "nombre": pr["name"],
                "tipo": pr["type"],
                "archivo_sha256": pr["file_sha256"],
                "poblacion_diseno": pr["design_population"],
                # Key of the signed content's format (it is part of the fingerprint): the name from before F13 is kept
                # so the same audit gives the same SHA-256.
                "target_municipio_id": pr["target_network_id"],
                "datos_declarados": declared_data(pr),
                **({"demanda_reemplazada": replaced_demand(pr)} if replaced_demand(pr) else {}),
            },
            "run_id": run_id,
            "reglas": snapshot,
            "modo": res["modo"],
            "escenarios": res["escenarios"],
            "hallazgos": res["hallazgos"],
            "resumen": res["resumen"],
            "veredicto": res["veredicto"],
        }
        fp = rules_engine.fingerprint(content)

        if res["hallazgos"]:
            db.execute(
                text("""
                    INSERT INTO audit_findings (run_id, project_id, scenario, rule_code, article, source_type,
                        severity, element_type, element_id, value, limit_value, unit, hour, message, lon, lat)
                    VALUES (:run, :pid, :escenario, :regla_codigo, :articulo, :tipo_fuente, :severidad,
                        :elemento_tipo, :elemento_id, :valor, :limite, :unidad, :hora, :mensaje, :lon, :lat)
                """),
                # element_id is VARCHAR(80): a longer identifier (which EPANET does not allow either) is trimmed when
                # stored; the message and the opinion keep it whole.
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

        visible_id = str(run["public_id"])
        work = Path(tempfile.mkdtemp(prefix="aq_dictamen_"))
        work_path = str(work / f"dictamen_{visible_id}.pdf")
        # F27: the opinion is born "pending signature"; the drawing data are stored to generate it again with the
        # signature block without recomputing anything.
        rules_version = signature.rules_version(snapshot)
        render_data = {
            "proyecto": {
                PROJECT_STORED_KEYS.get(k, k): v
                for k, v in pr.items()
                if k not in ("network_geojson", "diagnosis", "connections", "existing_demand")
            },
            "run": {"id": run_id, "id_visible": visible_id},
            "reglas": snapshot,
            "resultado": res,
            "huella": fp,
            "url_verificacion": verification_url(fp),
            "red_existente": existing_name,
            "red_existente_demostracion": existing_demo,
            "generado": datetime.now(UTC).isoformat(),
        }
        render_data = json.loads(json.dumps(render_data, default=str))
        opinion.generate_pdf(
            work_path,
            {
                **render_data,
                "firma": None,
                "aval": signature.endorsement_status(db, rules_version),
                "reglas_version": rules_version,
            },
        )
        pdf_sha = opinion.file_sha256(work_path)
        pdf_path = documents.save_file(
            work_path, f"auditoria/{pr['id']}/dictamen_{visible_id}.pdf", content_type="application/pdf"
        )
        shutil.rmtree(work, ignore_errors=True)

        db.execute(
            text("""
                UPDATE audit_runs SET status='completado', hydraulic_mode=:mode,
                    rules_snapshot=CAST(:rules AS jsonb), scenarios=CAST(:esc AS jsonb),
                    summary=CAST(:res AS jsonb), verdict=:ver, fingerprint_sha256=:hu,
                    pdf_path=:pdf, pdf_sha256=:psha, completed_at=NOW(),
                    model_version_id=(SELECT model_version_id FROM networks WHERE id = :target)
                WHERE id=:i
            """),
            {
                "mode": res["modo"],
                "rules": json.dumps(snapshot, default=str),
                "esc": json.dumps(res["escenarios"], default=str),
                "res": json.dumps(res["resumen"], default=str),
                "ver": res["veredicto"],
                "hu": fp,
                "pdf": pdf_path,
                "psha": pdf_sha,
                "target": pr["target_network_id"],
                "i": run_id,
            },
        )
        db.execute(text("UPDATE audit_projects SET status='auditado' WHERE id=:i"), {"i": pr["id"]})
        signature.register_pending(
            db,
            kind="dictamen_auditoria",
            reference_id=run_id,
            title=f"Dictamen de auditoría {visible_id} · {pr['name']}",
            content_hash=fp,
            render_data=render_data,
            base_pdf_path=pdf_path,
            rules_version=rules_version,
        )
        db.commit()
        return {
            "run_id": run_id,
            "veredicto": res["veredicto"],
            "huella_sha256": fp,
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
