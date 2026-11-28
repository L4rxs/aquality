# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
Auditoría e interventoría de proyectos nuevos y ampliaciones (Semana 3).

POST /auditoria/diagnostico                  diagnóstico en memoria (no persiste)
POST /auditoria/proyectos                    crea el proyecto si no hay bloqueantes
GET  /auditoria/proyectos                    lista
GET  /auditoria/proyectos/{id}               detalle (geojson, diagnóstico, empalmes, última auditoría)
PUT  /auditoria/proyectos/{id}/empalmes      confirma los empalmes con la red existente
POST /auditoria/proyectos/{id}/ejecutar      encola la auditoría normativa (cola 'auditoria')
GET  /auditoria/proyectos/{id}/auditorias/{run_id}  resultado y hallazgos
GET  /auditoria/proyectos/{id}/dictamen.pdf  último dictamen
GET  /auditoria/reglas  ·  PUT /auditoria/reglas/{codigo}
GET  /auditoria/verificar/{huella}           verificación pública del dictamen (QR)
"""

import json
from typing import Any

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, Field
from sqlalchemy import text
from sqlalchemy.orm import Session

from api.core import bitacora
from api.core.problemas import problema
from api.core.security import require_role
from api.deps import get_db
from api.services.auditoria import ingesta, servicio
from api.services.normativo import ServicioNormativo

router = APIRouter(prefix="/auditoria", tags=["Auditoría de proyectos"])

ROLES_EDICION = ["admin", "ingeniero"]
ROLES_LECTURA = ["admin", "ingeniero", "gerencia"]


def _error(e: ingesta.IngestaError) -> JSONResponse:
    """Error de ingesta en formato RFC 9457, con sus datos extra como extensiones."""
    return problema(None, e.http_status, str(e), **e.extra)


async def _leer(file: UploadFile) -> bytes:
    if not (file.filename or "").lower().endswith(".inp"):
        raise HTTPException(status_code=400, detail="Suba un archivo EPANET .inp")
    return await file.read()


@router.post("/diagnostico")
async def diagnostico(
    tipo: str = Form(...),
    crs: str | None = Form(None),
    target_municipio_id: int | None = Form(None),
    radio_empalme_m: float = Form(5.0, gt=0, le=50),
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_role(ROLES_EDICION)),
):
    """Saneamiento topológico, CRS y empalmes EN MEMORIA. No guarda nada."""
    contenido = await _leer(file)
    try:
        a = ingesta.analizar(db, contenido, tipo, crs, target_municipio_id, radio_empalme_m)
    except ingesta.IngestaError as e:
        return _error(e)
    return {
        "archivo": file.filename,
        "sha256": a["sha256"],
        "crs": a["crs"],
        "diagnostico": a["diagnostico"],
        "empalmes": a["empalmes"],
        "geojson": a["geojson"],
        "radio_empalme_m": radio_empalme_m,
    }


@router.post("/proyectos", status_code=201)
async def crear_proyecto(
    nombre: str = Form(..., min_length=3, max_length=200),
    tipo: str = Form(...),
    poblacion_diseno: int = Form(..., gt=0, description="Elige la presión mínima del Art. 61"),
    crs: str | None = Form(None),
    target_municipio_id: int | None = Form(None),
    radio_empalme_m: float = Form(5.0, gt=0, le=50),
    contratista: str | None = Form(None, max_length=200),
    interventor: str | None = Form(None, max_length=200),
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_role(ROLES_EDICION)),
):
    """
    Valida en memoria; si hay errores bloqueantes responde 422 con el
    diagnóstico y NO persiste nada. Si no, guarda el proyecto aislado.
    """
    contenido = await _leer(file)
    try:
        a = ingesta.analizar(db, contenido, tipo, crs, target_municipio_id, radio_empalme_m)
    except ingesta.IngestaError as e:
        return _error(e)
    if not a["diagnostico"]["apto_para_auditoria"]:
        return problema(
            None,
            422,
            "El proyecto tiene errores bloqueantes; corríjalos antes de auditarlo",
            **{
                "diagnostico": a["diagnostico"],
                "crs": a["crs"],
                "empalmes": a["empalmes"],
            },
        )
    pid = servicio.crear_proyecto(
        db,
        a,
        {
            "nombre": nombre.strip(),
            "tipo": tipo,
            "target_municipio_id": target_municipio_id,
            "poblacion_diseno": poblacion_diseno,
            "contratista": contratista,
            "interventor": interventor,
            "archivo_nombre": file.filename,
            "radio_empalme_m": radio_empalme_m,
        },
        contenido,
        current_user["id"],
    )
    return {"id": pid, "crs": a["crs"], "diagnostico": a["diagnostico"], "empalmes": a["empalmes"]}


def _proyecto(db: Session, pid: int) -> dict:
    row = db.execute(text("SELECT * FROM audit_projects WHERE id = :i"), {"i": pid}).mappings().first()
    if not row:
        raise HTTPException(status_code=404, detail="Proyecto de auditoría no encontrado")
    return dict(row)


def _run_publico(run: dict) -> dict:
    out = {
        k: run[k]
        for k in (
            "id",
            "estado",
            "veredicto",
            "huella_sha256",
            "pdf_sha256",
            "modo_hidraulico",
            "escenarios",
            "resumen",
            "error",
        )
    }
    out["iniciado_en"] = run["iniciado_en"].isoformat() if run.get("iniciado_en") else None
    out["completado_en"] = run["completado_en"].isoformat() if run.get("completado_en") else None
    return out


@router.get("/proyectos")
def listar_proyectos(db: Session = Depends(get_db), current_user: dict = Depends(require_role(ROLES_LECTURA))):
    rows = (
        db.execute(
            text("""
        SELECT p.id, p.nombre, p.tipo, p.estado, p.target_municipio_id, m.nombre AS red_existente,
               p.n_nodos, p.n_tuberias, p.crs_origen, p.creado_en,
               r.id AS run_id, r.estado AS run_estado, r.veredicto
        FROM audit_projects p
        LEFT JOIN municipios m ON m.id = p.target_municipio_id
        LEFT JOIN LATERAL (SELECT id, estado, veredicto FROM audit_runs WHERE project_id = p.id
                           ORDER BY iniciado_en DESC LIMIT 1) r ON true
        ORDER BY p.creado_en DESC
    """)
        )
        .mappings()
        .all()
    )
    return {"proyectos": [{**dict(r), "creado_en": r["creado_en"].isoformat()} for r in rows]}


@router.get("/proyectos/{pid}")
def detalle_proyecto(
    pid: int, db: Session = Depends(get_db), current_user: dict = Depends(require_role(ROLES_LECTURA))
):
    p = _proyecto(db, pid)
    run = (
        db.execute(
            text("""
        SELECT * FROM audit_runs WHERE project_id = :i ORDER BY iniciado_en DESC LIMIT 1
    """),
            {"i": pid},
        )
        .mappings()
        .first()
    )
    red = None
    if p["target_municipio_id"]:
        red = db.execute(text("SELECT nombre FROM municipios WHERE id = :m"), {"m": p["target_municipio_id"]}).scalar()
    p.pop("archivo_ruta", None)
    p["creado_en"] = p["creado_en"].isoformat()
    p["red_existente"] = red
    p["ultima_auditoria"] = _run_publico(dict(run)) if run else None
    return p


class EmpalmesIn(BaseModel):
    confirmados: list[str] = Field(..., description="IDs de nodos del proyecto cuyo empalme se confirma")


@router.put("/proyectos/{pid}/empalmes")
def confirmar_empalmes(
    pid: int, body: EmpalmesIn, db: Session = Depends(get_db), current_user: dict = Depends(require_role(ROLES_EDICION))
):
    p = _proyecto(db, pid)
    disponibles = {e["nodo_proyecto"] for e in p["empalmes"]}
    desconocidos = set(body.confirmados) - disponibles
    if desconocidos:
        raise HTTPException(status_code=422, detail=f"No son empalmes detectados: {sorted(desconocidos)}")
    empalmes = [{**e, "confirmado": e["nodo_proyecto"] in set(body.confirmados)} for e in p["empalmes"]]
    db.execute(
        text("UPDATE audit_projects SET empalmes = CAST(:e AS jsonb) WHERE id = :i"),
        {"e": json.dumps(empalmes), "i": pid},
    )
    db.commit()
    return {"id": pid, "empalmes": empalmes}


@router.post("/proyectos/{pid}/ejecutar", status_code=202)
def ejecutar(pid: int, db: Session = Depends(get_db), current_user: dict = Depends(require_role(ROLES_EDICION))):
    from core.tareas import encolar

    p = _proyecto(db, pid)
    if p["estado"] == "auditando":
        raise HTTPException(status_code=409, detail="Ya hay una auditoría en curso para este proyecto")
    if p["tipo"] == "ampliacion" and not any(e.get("confirmado") for e in p["empalmes"]):
        raise HTTPException(status_code=422, detail="Confirme al menos un empalme con la red existente")
    run_id = db.execute(
        text("""
        INSERT INTO audit_runs (project_id, estado, iniciado_por) VALUES (:p, 'pendiente', :u) RETURNING id
    """),
        {"p": pid, "u": current_user["id"]},
    ).scalar_one()

    def _vincular(task_id: str) -> None:
        db.execute(text("UPDATE audit_runs SET task_id = :t WHERE id = :i"), {"t": task_id, "i": run_id})

    # F3: el run, su task_id y el registro en tareas_async se confirman juntos
    # antes de enviar la tarea (la limpieza los encuentra si el worker muere).
    try:
        task_id = encolar(
            db,
            "api.tasks.auditoria_tasks.ejecutar_auditoria_task",
            tipo="auditoria",
            referencia_id=run_id,
            municipio_id=p.get("target_municipio_id"),
            args=[run_id],
            antes_de_enviar=_vincular,
        )
    except Exception as exc:
        raise HTTPException(status_code=503, detail="No se pudo encolar la auditoría; intente de nuevo") from exc
    return {"project_id": pid, "run_id": run_id, "task_id": task_id}


@router.get("/proyectos/{pid}/auditorias/{run_id}")
def resultado(
    pid: int,
    run_id: int,
    severidad: str | None = Query(None, pattern="^(incumple|advertencia|informativo)$"),
    escenario: str | None = Query(None),
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_role(ROLES_LECTURA)),
):
    run = (
        db.execute(text("SELECT * FROM audit_runs WHERE id = :r AND project_id = :p"), {"r": run_id, "p": pid})
        .mappings()
        .first()
    )
    if not run:
        raise HTTPException(status_code=404, detail="Auditoría no encontrada")
    filtro = ""
    params: dict[str, Any] = {"r": run_id}
    if severidad:
        filtro += " AND severidad = :s"
        params["s"] = severidad
    if escenario:
        filtro += " AND escenario = :e"
        params["e"] = escenario
    hall = (
        db.execute(
            text(f"""
        SELECT escenario, regla_codigo, articulo, severidad, elemento_tipo, elemento_id,
               valor, limite, unidad, hora, mensaje, lon, lat
        FROM audit_findings WHERE run_id = :r {filtro}
        ORDER BY CASE severidad WHEN 'incumple' THEN 0 WHEN 'advertencia' THEN 1 ELSE 2 END, escenario, elemento_id
    """),
            params,
        )
        .mappings()
        .all()
    )
    f = lambda v: float(v) if v is not None else None  # noqa: E731
    return {
        **_run_publico(dict(run)),
        "hallazgos": [
            {**dict(h), "valor": f(h["valor"]), "limite": f(h["limite"]), "hora": f(h["hora"])} for h in hall
        ],
    }


@router.get("/proyectos/{pid}/dictamen.pdf")
def dictamen_pdf(pid: int, db: Session = Depends(get_db), current_user: dict = Depends(require_role(ROLES_LECTURA))):
    _proyecto(db, pid)  # 404 si el proyecto no existe
    run = db.execute(
        text("""
        SELECT id, pdf_ruta, pdf_sha256, huella_sha256 FROM audit_runs
        WHERE project_id = :p AND estado = 'completado' ORDER BY completado_en DESC LIMIT 1
    """),
        {"p": pid},
    ).fetchone()
    if not run or not run[1]:
        raise HTTPException(status_code=404, detail="El proyecto aún no tiene un dictamen generado")
    return FileResponse(
        run[1],
        media_type="application/pdf",
        filename=f"dictamen_auditoria_{pid}_run{run[0]}.pdf",
        headers={"X-Content-SHA256": run[2], "X-Huella-SHA256": run[3]},
    )


@router.get("/reglas")
def listar_reglas(db: Session = Depends(get_db), current_user: dict = Depends(require_role(ROLES_LECTURA))):
    """Todas las reglas, incluidas las operativas (escenarios y telecontrol, F5)."""
    return {"reglas": list(ServicioNormativo(db).reglas().values())}


class ReglaIn(BaseModel):
    valor_min: float | None = None
    valor_max: float | None = None
    estado_confirmacion: str = Field(..., pattern="^(confirmado|pendiente_revision_ingeniero)$")
    articulo: str | None = Field(None, max_length=60)
    nota: str | None = Field(None, max_length=1000)
    activo: bool = True


@router.put("/reglas/{codigo}")
def actualizar_regla(
    codigo: str,
    body: ReglaIn,
    request: Request,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_role(ROLES_EDICION)),
):
    """Ajuste de umbrales por un ingeniero; cada cambio sube la versión de la regla."""
    if body.valor_min is not None and body.valor_max is not None and body.valor_min > body.valor_max:
        raise HTTPException(status_code=422, detail="valor_min no puede ser mayor que valor_max")
    if (
        body.estado_confirmacion == "confirmado"
        and body.valor_min is None
        and body.valor_max is None
        and codigo != "CONTINUIDAD_TANQUES"
    ):
        raise HTTPException(status_code=422, detail="No se puede confirmar una regla sin valor")
    for v in (body.valor_min, body.valor_max):
        if v is not None and v < 0:
            raise HTTPException(status_code=422, detail="Los umbrales no pueden ser negativos")
    row = db.execute(
        text("""
        UPDATE audit_rules SET valor_min = :vmin, valor_max = :vmax, estado_confirmacion = :est,
               articulo = COALESCE(:art, articulo), nota = COALESCE(:nota, nota), activo = :act,
               version = version + 1, actualizado_por = :u, actualizado_en = NOW()
        WHERE codigo = :c RETURNING codigo, version
    """),
        {
            "vmin": body.valor_min,
            "vmax": body.valor_max,
            "est": body.estado_confirmacion,
            "art": body.articulo,
            "nota": body.nota,
            "act": body.activo,
            "u": current_user["id"],
            "c": codigo,
        },
    ).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Regla no encontrada")
    db.commit()
    bitacora.registrar(
        bitacora.REGLA_EDITADA,
        request=request,
        usuario=current_user,
        detalle={"codigo": codigo, "version": row[1], **body.model_dump()},
    )
    return ServicioNormativo(db).reglas()[codigo]


@router.get("/verificar/{huella}")
def verificar(huella: str, db: Session = Depends(get_db)):
    """
    Verificación pública del dictamen (destino del QR). Solo confirma
    autenticidad: proyecto, veredicto, fecha y SHA-256 del PDF. Sin datos de la red.
    """
    if len(huella) != 64 or any(c not in "0123456789abcdef" for c in huella.lower()):
        raise HTTPException(status_code=400, detail="Huella inválida")
    row = db.execute(
        text("""
        SELECT r.id, r.veredicto, r.completado_en, r.pdf_sha256, p.nombre, p.archivo_sha256
        FROM audit_runs r JOIN audit_projects p ON p.id = r.project_id
        WHERE r.huella_sha256 = :h AND r.estado = 'completado'
    """),
        {"h": huella.lower()},
    ).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="No existe un dictamen con esa huella")
    return {
        "valido": True,
        "auditoria_id": row[0],
        "proyecto": row[4],
        "veredicto": row[1],
        "emitido_en": row[2].isoformat() if row[2] else None,
        "pdf_sha256": row[3],
        "archivo_auditado_sha256": row[5],
        "huella_sha256": huella.lower(),
    }
