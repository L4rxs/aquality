# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""Proyectos de auditoría: consultas, empalmes, ejecución, reglas y verificación pública (F10a).

Antes vivía en ``api/routers/auditoria.py``. La ingesta del ``.inp`` sigue en
``ingesta.py``, la persistencia y el motor en ``servicio.py``; aquí quedan las
reglas de los endpoints: qué empalmes se pueden confirmar, cuándo se puede
ejecutar una auditoría, los límites al editar una regla normativa y qué datos
muestra la verificación pública del dictamen (solo autenticidad, nada de la red).
"""

from __future__ import annotations

import json
from typing import Any

from sqlalchemy import text
from sqlalchemy.orm import Session

from api.core.column_lists import columns
from api.core.errores import ErrorDeDominio
from api.schemas.auditoria import ReglaIn
from api.services import firma
from api.services.normativo import ServicioNormativo

CAMPOS_RUN_PUBLICO = (
    "id",
    "estado",
    "veredicto",
    "huella_sha256",
    "pdf_sha256",
    "modo_hidraulico",
    "escenarios",
    "resumen",
    "error",
    # F24c: excepción justificada del ingeniero firmante y el veredicto automático que conserva
    "veredicto_automatico",
    "excepcion",
)


def _f(v: Any) -> float | None:
    return float(v) if v is not None else None


def proyecto(db: Session, pid: int) -> dict[str, Any]:
    """Fila del proyecto; 404 si no existe."""
    row = (
        db.execute(text(f"SELECT {columns('audit_projects')} FROM audit_projects WHERE id = :i"), {"i": pid})
        .mappings()
        .first()
    )
    if not row:
        raise ErrorDeDominio(404, "Proyecto de auditoría no encontrado")
    return dict(row)


def run_publico(run: dict[str, Any]) -> dict[str, Any]:
    """Campos de una auditoría que se muestran al cliente, con fechas ISO."""
    out = {k: run.get(k) for k in CAMPOS_RUN_PUBLICO}
    out["iniciado_en"] = run["iniciado_en"].isoformat() if run.get("iniciado_en") else None
    out["completado_en"] = run["completado_en"].isoformat() if run.get("completado_en") else None
    return out


def listar(db: Session) -> dict[str, Any]:
    """Proyectos, el más reciente primero, con el estado de su última auditoría."""
    rows = (
        db.execute(
            text("""
        SELECT p.id, p.name AS nombre, p.type AS tipo, p.status AS estado, p.target_network_id AS red_objetivo_id,
               m.name AS red_existente,
               p.node_count AS n_nodos, p.pipe_count AS n_tuberias, p.source_crs AS crs_origen,
               p.created_at AS creado_en,
               r.id AS run_id, r.status AS run_estado, r.verdict AS veredicto
        FROM audit_projects p
        LEFT JOIN networks m ON m.id = p.target_network_id
        LEFT JOIN LATERAL (SELECT id, status, verdict FROM audit_runs WHERE project_id = p.id
                           ORDER BY started_at DESC LIMIT 1) r ON true
        ORDER BY p.created_at DESC
    """)
        )
        .mappings()
        .all()
    )
    return {"proyectos": [{**dict(r), "creado_en": r["creado_en"].isoformat()} for r in rows]}


def detalle(db: Session, pid: int) -> dict[str, Any]:
    """Proyecto (sin la ruta del archivo) con su red existente y su última auditoría."""
    p = proyecto(db, pid)
    run = (
        db.execute(
            text(
                f"SELECT {columns('audit_runs')} FROM audit_runs WHERE project_id = :i ORDER BY started_at DESC LIMIT 1"
            ),
            {"i": pid},
        )
        .mappings()
        .first()
    )
    red = None
    if p["red_objetivo_id"]:
        red = db.execute(
            text("SELECT name AS nombre FROM networks WHERE id = :m"), {"m": p["red_objetivo_id"]}
        ).scalar()
    p.pop("archivo_ruta", None)
    p["creado_en"] = p["creado_en"].isoformat()
    p["red_existente"] = red
    p["ultima_auditoria"] = run_publico(dict(run)) if run else None
    return p


def confirmar_empalmes(
    db: Session, pid: int, confirmados: list[str], demanda_reemplazada: list[str] | None = None
) -> dict[str, Any]:
    """Marca como confirmados los empalmes indicados y, si viene, la demanda existente que reemplaza el proyecto.

    422 si algún empalme o nudo no fue detectado en el informe previo (F27b, D-F11-8).
    """
    p = proyecto(db, pid)
    disponibles = {e["nodo_proyecto"] for e in p["empalmes"]}
    desconocidos = set(confirmados) - disponibles
    if desconocidos:
        raise ErrorDeDominio(422, f"No son empalmes detectados: {sorted(desconocidos)}")
    empalmes = [{**e, "confirmado": e["nodo_proyecto"] in set(confirmados)} for e in p["empalmes"]]
    demanda = list(p.get("demanda_existente") or [])
    if demanda_reemplazada is not None:
        candidatos = {d["nodo"] for d in demanda}
        ajenos = set(demanda_reemplazada) - candidatos
        if ajenos:
            raise ErrorDeDominio(422, f"No son nudos con demanda dentro del área del proyecto: {sorted(ajenos)[:20]}")
        demanda = [{**d, "confirmado": d["nodo"] in set(demanda_reemplazada)} for d in demanda]
    db.execute(
        text(
            "UPDATE audit_projects SET connections = CAST(:e AS jsonb), existing_demand = CAST(:d AS jsonb) WHERE id = :i"
        ),
        {"e": json.dumps(empalmes), "d": json.dumps(demanda), "i": pid},
    )
    db.commit()
    return {"id": pid, "empalmes": empalmes, "demanda_existente": demanda}


def encolar_ejecucion(db: Session, pid: int, usuario_id: int) -> dict[str, Any]:
    """Crea la auditoría y la encola en la cola ``auditoria``.

    409 si ya hay una en curso; 422 si es una ampliación sin empalmes
    confirmados; 503 si el broker no responde.
    """
    from core.tareas import encolar

    p = proyecto(db, pid)
    if p["estado"] == "auditando":
        raise ErrorDeDominio(409, "Ya hay una auditoría en curso para este proyecto")
    if p["tipo"] == "ampliacion" and not any(e.get("confirmado") for e in p["empalmes"]):
        raise ErrorDeDominio(422, "Confirme al menos un empalme con la red existente")
    run_id = db.execute(
        text("INSERT INTO audit_runs (project_id, status, started_by) VALUES (:p, 'pendiente', :u) RETURNING id"),
        {"p": pid, "u": usuario_id},
    ).scalar_one()

    def _vincular(task_id: str) -> None:
        db.execute(text("UPDATE audit_runs SET task_id = :t WHERE id = :i"), {"t": task_id, "i": run_id})

    # F3: el run, su task_id y el registro en async_tasks se confirman juntos
    # antes de enviar la tarea (la limpieza los encuentra si el worker muere).
    try:
        task_id = encolar(
            db,
            "api.tasks.auditoria_tasks.ejecutar_auditoria_task",
            tipo="auditoria",
            referencia_id=run_id,
            red_id=p.get("red_objetivo_id"),
            args=[run_id],
            antes_de_enviar=_vincular,
        )
    except Exception as exc:
        raise ErrorDeDominio(503, "No se pudo encolar la auditoría; intente de nuevo") from exc
    return {"project_id": pid, "run_id": run_id, "task_id": task_id}


def resultado(db: Session, pid: int, run_id: int, severidad: str | None, escenario: str | None) -> dict[str, Any]:
    """Auditoría con sus hallazgos (los que incumplen primero), con filtros opcionales."""
    run = (
        db.execute(
            text(f"SELECT {columns('audit_runs')} FROM audit_runs WHERE id = :r AND project_id = :p"),
            {"r": run_id, "p": pid},
        )
        .mappings()
        .first()
    )
    if not run:
        raise ErrorDeDominio(404, "Auditoría no encontrada")
    filtro = ""
    params: dict[str, Any] = {"r": run_id}
    if severidad:
        filtro += " AND severity = :s"
        params["s"] = severidad
    if escenario:
        filtro += " AND scenario = :e"
        params["e"] = escenario
    hallazgos = (
        db.execute(
            text(f"""
        SELECT scenario AS escenario, rule_code AS regla_codigo, article AS articulo, source_type AS tipo_fuente, severity AS severidad, element_type AS elemento_tipo, element_id AS elemento_id,
               value AS valor, limit_value AS limite, unit AS unidad, hour AS hora, message AS mensaje, lon, lat
        FROM audit_findings WHERE run_id = :r {filtro}
        ORDER BY CASE severity WHEN 'incumple' THEN 0 WHEN 'advertencia' THEN 1 ELSE 2 END, scenario, element_id
    """),
            params,
        )
        .mappings()
        .all()
    )
    doc = firma.de_referencia(db, "dictamen_auditoria", run_id)
    return {
        **run_publico(dict(run)),
        # F27: estado de la firma del dictamen de este run
        "firma": (
            {
                "documento_id": doc["id"],
                "estado": doc["estado"],
                "huella_firma": doc["huella_firma"],
                "reglas_version": doc["reglas_version"],
                "firmante": firma.detalle(db, doc["id"])["firmante"],
            }
            if doc
            else None
        ),
        "hallazgos": [
            {**dict(h), "valor": _f(h["valor"]), "limite": _f(h["limite"]), "hora": _f(h["hora"])} for h in hallazgos
        ],
    }


def _contenido_verificado(ref: str, sha: str | None) -> bytes:
    """PDF del almacén (o de una ruta anterior a F11) comprobado contra su SHA-256; 404 o 409 si no."""
    from api.services import documentos

    try:
        contenido = documentos.leer(ref)
    except documentos.DocumentoNoEncontrado as exc:
        raise ErrorDeDominio(404, "El PDF del dictamen no está disponible") from exc
    if sha and documentos.sha256_bytes(contenido) != sha:
        raise ErrorDeDominio(409, "El PDF no coincide con su SHA-256 registrado: el archivo fue alterado")
    return contenido


def dictamen(db: Session, pid: int) -> dict[str, Any]:
    """Contenido verificado, huellas y nombre de descarga (``dictamen_AUD-….pdf``) del último dictamen."""
    proyecto(db, pid)  # 404 si el proyecto no existe
    run = db.execute(
        text("""
        SELECT id, pdf_path AS pdf_ruta, pdf_sha256, fingerprint_sha256 AS huella_sha256,
               public_id AS id_visible FROM audit_runs
        WHERE project_id = :p AND status = 'completado' ORDER BY completed_at DESC LIMIT 1
    """),
        {"p": pid},
    ).fetchone()
    if not run or not run[1]:
        raise ErrorDeDominio(404, "El proyecto aún no tiene un dictamen generado")
    # F27: si el dictamen ya está firmado, se descarga el PDF firmado (verificado contra su SHA-256)
    doc = firma.de_referencia(db, "dictamen_auditoria", run[0])
    if doc and doc["estado"] == "firmado":
        contenido, sha, _ = firma.pdf(db, doc["id"])
        return {
            "contenido": contenido,
            "nombre": f"dictamen_{run[4]}_firmado.pdf",
            "pdf_sha256": sha,
            "huella_sha256": doc["huella_firma"],
            "documento_id": doc["id"],
            "estado_firma": "firmado",
        }
    return {
        "documento_id": doc["id"] if doc else None,
        "estado_firma": doc["estado"] if doc else None,
        "contenido": _contenido_verificado(run[1], run[2]),
        "nombre": f"dictamen_{run[4]}.pdf",
        "pdf_sha256": run[2],
        "huella_sha256": run[3],
    }


def _cambia_requisito_normativo(actual: dict[str, Any], body: ReglaIn) -> bool:
    """¿El cambio toca un requisito normativo (valores, estado o activación)? El artículo y la nota no."""

    def _num(v: Any) -> float | None:
        return None if v is None else round(float(v), 4)

    return (
        _num(actual["valor_min"]) != _num(body.valor_min)
        or _num(actual["valor_max"]) != _num(body.valor_max)
        or actual["estado_confirmacion"] != body.estado_confirmacion
        or bool(actual["activo"]) != bool(body.activo)
    )


def actualizar_regla(db: Session, codigo: str, body: ReglaIn, usuario_id: int, rol: str | None = "admin") -> int:
    """Ajusta los umbrales de una regla y sube su versión; devuelve la versión nueva.

    Guardar la regla es la decisión del ingeniero: borra su ``aviso_revision``
    (paso 0 de F26, p. ej. la discrepancia del caudal de incendio).

    422 si el rango no es válido, si se confirma sin valor (salvo
    ``CONTINUIDAD_TANQUES``) o hay umbrales negativos; 404 si la regla no existe.
    """
    if body.valor_min is not None and body.valor_max is not None and body.valor_min > body.valor_max:
        raise ErrorDeDominio(422, "valor_min no puede ser mayor que valor_max")
    if (
        body.estado_confirmacion == "confirmado"
        and body.valor_min is None
        and body.valor_max is None
        and codigo != "CONTINUIDAD_TANQUES"
    ):
        raise ErrorDeDominio(422, "No se puede confirmar una regla sin valor")
    for v in (body.valor_min, body.valor_max):
        if v is not None and v < 0:
            raise ErrorDeDominio(422, "Los umbrales no pueden ser negativos")
    # Un solo lector de la tabla (F5): el servicio normativo; reglas() incluye las inactivas
    actual = ServicioNormativo(db).reglas().get(codigo)
    if not actual:
        raise ErrorDeDominio(404, "Regla no encontrada")
    # F24c (D-M2-5, punto 5): los requisitos normativos (p. ej. 15/12/10 mca del art. 61) no los cambia
    # el ingeniero. Solo el administrador, como versión nueva del conjunto (sin aval hasta que se avale),
    # con el artículo fuente y la justificación (para otra norma u otro país).
    if actual["tipo_fuente"] == "normativa" and _cambia_requisito_normativo(dict(actual), body):
        if rol != "admin":
            raise ErrorDeDominio(
                403,
                "Es un requisito normativo: solo el administrador lo cambia, como versión nueva del conjunto de "
                "reglas con su artículo fuente y su justificación. El ingeniero ajusta los criterios técnicos",
            )
        if not (body.articulo or actual["articulo"]) or len((body.justificacion_cambio or "").strip()) < 10:
            raise ErrorDeDominio(
                422,
                "Para cambiar un requisito normativo indique el artículo fuente y la justificación del cambio "
                "(justificacion_cambio, al menos 10 caracteres): queda en la bitácora",
            )
    row = db.execute(
        text("""
        UPDATE audit_rules SET min_value = :vmin, max_value = :vmax, confirmation_status = :est,
               article = COALESCE(:art, article), note = COALESCE(:nota, note), is_active = :act,
               review_notice = NULL, version = version + 1, updated_by = :u, updated_at = NOW()
        WHERE code = :c RETURNING code AS codigo, version
    """),
        {
            "vmin": body.valor_min,
            "vmax": body.valor_max,
            "est": body.estado_confirmacion,
            "art": body.articulo,
            "nota": body.nota,
            "act": body.activo,
            "u": usuario_id,
            "c": codigo,
        },
    ).fetchone()
    if not row:
        raise ErrorDeDominio(404, "Regla no encontrada")
    db.commit()
    return int(row[1])


def verificar(db: Session, huella: str) -> dict[str, Any]:
    """Autenticidad de un dictamen por su huella (destino del QR); sin datos de la red."""
    if len(huella) != 64 or any(c not in "0123456789abcdef" for c in huella.lower()):
        raise ErrorDeDominio(400, "Huella inválida")
    # F27: la huella del QR de un documento firmado (dictamen o reporte) muestra firmante y estado
    firmado = firma.verificar(db, huella.lower())
    if firmado:
        return firmado
    row = db.execute(
        text("""
        SELECT r.id, r.verdict AS veredicto, r.completed_at AS completado_en, r.pdf_sha256, p.name AS nombre,
               p.file_sha256 AS archivo_sha256
        FROM audit_runs r JOIN audit_projects p ON p.id = r.project_id
        WHERE r.fingerprint_sha256 = :h AND r.status = 'completado'
    """),
        {"h": huella.lower()},
    ).fetchone()
    if not row:
        raise ErrorDeDominio(404, "No existe un dictamen con esa huella")
    doc = firma.de_referencia(db, "dictamen_auditoria", row[0])
    return {
        # F27: sin firma, el dictamen auténtico aún no tiene validez técnica
        "estado_firma": doc["estado"] if doc else "sin_documento_firmable",
        "huella_firma": doc["huella_firma"] if doc else None,
        "valido": True,
        "auditoria_id": row[0],
        "proyecto": row[4],
        "veredicto": row[1],
        "emitido_en": row[2].isoformat() if row[2] else None,
        "pdf_sha256": row[3],
        "archivo_auditado_sha256": row[5],
        "huella_sha256": huella.lower(),
    }
