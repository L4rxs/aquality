# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
Planes de visita de campo preparados desde la oficina (F12).

Roles: `ingeniero` y `admin` crean, editan, simulan, comparten y cierran;
`operador` los consulta (y registra lecturas en /campo contra el plan).

GET    /visitas/sugerencias?red_id=           puntos sugeridos con su porqué
GET    /visitas/planes?red_id=                planes de la red
POST   /visitas/planes                        crear (sugeridos o elegidos)
GET    /visitas/planes/{id}                   detalle: puntos, presión esperada, cobertura
PATCH  /visitas/planes/{id}                   nombre, fecha/hora, notas
POST   /visitas/planes/{id}/puntos            agregar un nodo a mano
PATCH  /visitas/planes/{id}/puntos/{pid}      acceso e instrumento
DELETE /visitas/planes/{id}/puntos/{pid}      quitar
POST   /visitas/planes/{id}/simular           simular de nuevo a la hora prevista
POST   /visitas/planes/{id}/enlaces           enlace de solo lectura (token una vez)
POST   /visitas/planes/{id}/enlaces/{eid}/revocar
POST   /visitas/planes/{id}/enlaces/renovar   "Generar enlace nuevo": revoca los vigentes y crea uno
POST   /visitas/planes/{id}/pdf               hoja imprimible con QR al enlace
POST   /visitas/planes/{id}/cerrar            cierre con lo cubierto, lo pendiente y la confianza
POST   /visitas/enlace                        PÚBLICA: el plan de un token vigente (solo lectura)
"""

import logging
from datetime import datetime
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from api.core import bitacora
from api.core.security import require_role
from api.deps import get_db
from api.services import visitas as svc

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/visitas", tags=["Visitas de campo"])

ROLES_EDICION = ["admin", "ingeniero"]
ROLES_LECTURA = ROLES_EDICION + ["operador"]


def _http(e: svc.PlanError) -> HTTPException:
    return HTTPException(status_code=e.http_status, detail=str(e))


def _encolar_simulacion(db: Session, plan_id: int, red_id: int) -> str | None:
    from sqlalchemy import text

    from core.tareas import encolar

    def vincular(tid):
        db.execute(
            text("UPDATE planes_visita SET simulacion_task_id = :t, simulacion_estado = 'pendiente' WHERE id = :p"),
            {"t": tid, "p": plan_id},
        )

    try:
        return encolar(
            db,
            "api.tasks.visitas_tasks.simular_plan_visita",
            tipo="plan_visita",
            referencia_id=plan_id,
            municipio_id=red_id,
            args=[plan_id],
            antes_de_enviar=vincular,
        )
    except Exception as exc:
        logger.error("No se pudo encolar la simulación del plan %s: %s", plan_id, exc, exc_info=True)
        db.rollback()
        db.execute(
            text("UPDATE planes_visita SET simulacion_estado = 'error', simulacion_error = :e WHERE id = :p"),
            {"e": "la cola de simulación no está disponible", "p": plan_id},
        )
        db.commit()
        return None


class PlanIn(BaseModel):
    red_id: int
    nombre: str = Field(..., min_length=3, max_length=160)
    fecha_visita: datetime = Field(..., description="Fecha y hora prevista, ISO 8601 con zona horaria")
    notas: str | None = Field(None, max_length=2000)
    nodos: list[str] | None = Field(
        None, max_length=svc.MAX_PUNTOS, description="Nodos elegidos; si se omite, se toman las sugerencias"
    )
    limite: int = Field(svc.SUGERENCIAS_POR_DEFECTO, ge=1, le=svc.MAX_PUNTOS)


class PlanPatch(BaseModel):
    nombre: str | None = Field(None, min_length=3, max_length=160)
    fecha_visita: datetime | None = None
    notas: str | None = Field(None, max_length=2000)


class PuntoIn(BaseModel):
    nodo_id: str = Field(..., min_length=1, max_length=50)
    acceso: str | None = Field(None, max_length=500)
    instrumento: str | None = Field(None, max_length=120)


class PuntoPatch(BaseModel):
    acceso: str | None = Field(None, max_length=500)
    instrumento: str | None = Field(None, max_length=120)


class EnlaceIn(BaseModel):
    dias: int = Field(svc.ENLACE_DIAS_POR_DEFECTO, ge=1, le=svc.ENLACE_DIAS_MAX)


class PdfIn(BaseModel):
    token: str | None = Field(None, max_length=200, description="Enlace vigente a usar en el QR; si no, uno nuevo")
    dias: int = Field(svc.ENLACE_DIAS_POR_DEFECTO, ge=1, le=svc.ENLACE_DIAS_MAX)


class CierreIn(BaseModel):
    confirmar_pendientes: bool = False


class TokenIn(BaseModel):
    token: str = Field(..., min_length=10, max_length=200)


@router.get("/sugerencias")
def sugerencias(
    red_id: int = Query(...),
    limite: int = Query(svc.SUGERENCIAS_POR_DEFECTO, ge=1, le=svc.MAX_PUNTOS),
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_role(ROLES_EDICION)),
):
    try:
        return svc.sugerir(db, red_id, limite)
    except svc.PlanError as e:
        raise _http(e) from e


@router.get("/planes")
def listar(
    red_id: int = Query(...), db: Session = Depends(get_db), current_user: dict = Depends(require_role(ROLES_LECTURA))
):
    try:
        svc.red(db, red_id)
    except svc.PlanError as e:
        raise _http(e) from e
    return {"red_id": red_id, "planes": svc.listar_planes(db, red_id)}


@router.post("/planes", status_code=201)
def crear(
    body: PlanIn,
    request: Request,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_role(ROLES_EDICION)),
):
    try:
        r = svc.crear_plan(
            db,
            red_id=body.red_id,
            nombre=body.nombre,
            fecha_visita=body.fecha_visita,
            notas=body.notas,
            nodos=body.nodos,
            limite=body.limite,
            usuario_id=current_user["id"],
        )
        db.commit()
    except svc.PlanError as e:
        db.rollback()
        raise _http(e) from e
    _encolar_simulacion(db, r["id"], body.red_id)
    bitacora.registrar(
        bitacora.PLAN_VISITA_CREADO,
        request=request,
        usuario=current_user,
        detalle={"plan_id": r["id"], "red_id": body.red_id},
    )
    return svc.detalle_plan(db, r["id"])


@router.get("/planes/{plan_id}")
def detalle(plan_id: int, db: Session = Depends(get_db), current_user: dict = Depends(require_role(ROLES_LECTURA))):
    try:
        return svc.detalle_plan(db, plan_id)
    except svc.PlanError as e:
        raise _http(e) from e


@router.patch("/planes/{plan_id}")
def editar(
    plan_id: int,
    body: PlanPatch,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_role(ROLES_EDICION)),
):
    try:
        resimular = svc.actualizar_plan(
            db,
            plan_id,
            nombre=body.nombre,
            fecha_visita=body.fecha_visita,
            notas=body.notas,
            notas_dadas="notas" in body.model_fields_set,
        )
        db.commit()
    except svc.PlanError as e:
        db.rollback()
        raise _http(e) from e
    if resimular:
        _encolar_simulacion(db, plan_id, svc._plan(db, plan_id)["red_id"])
    return svc.detalle_plan(db, plan_id)


@router.post("/planes/{plan_id}/puntos", status_code=201)
def agregar_punto(
    plan_id: int,
    body: PuntoIn,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_role(ROLES_EDICION)),
):
    try:
        svc.agregar_punto(db, plan_id, body.nodo_id, body.acceso, body.instrumento)
        db.commit()
    except svc.PlanError as e:
        db.rollback()
        raise _http(e) from e
    _encolar_simulacion(db, plan_id, svc._plan(db, plan_id)["red_id"])
    return svc.detalle_plan(db, plan_id)


@router.patch("/planes/{plan_id}/puntos/{punto_id}")
def editar_punto(
    plan_id: int,
    punto_id: int,
    body: PuntoPatch,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_role(ROLES_EDICION)),
):
    try:
        svc.actualizar_punto(db, plan_id, punto_id, body.acceso, "acceso" in body.model_fields_set, body.instrumento)
        db.commit()
    except svc.PlanError as e:
        db.rollback()
        raise _http(e) from e
    return svc.detalle_plan(db, plan_id)


@router.delete("/planes/{plan_id}/puntos/{punto_id}")
def quitar_punto(
    plan_id: int,
    punto_id: int,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_role(ROLES_EDICION)),
):
    try:
        svc.quitar_punto(db, plan_id, punto_id)
        db.commit()
    except svc.PlanError as e:
        db.rollback()
        raise _http(e) from e
    return svc.detalle_plan(db, plan_id)


@router.post("/planes/{plan_id}/simular", status_code=202)
def simular(plan_id: int, db: Session = Depends(get_db), current_user: dict = Depends(require_role(ROLES_EDICION))):
    try:
        p = svc._plan_abierto(db, plan_id)
    except svc.PlanError as e:
        raise _http(e) from e
    tid = _encolar_simulacion(db, plan_id, p["red_id"])
    if tid is None:
        raise HTTPException(status_code=503, detail="No se pudo encolar la simulación (cola no disponible)")
    return {"plan_id": plan_id, "task_id": tid}


@router.post("/planes/{plan_id}/enlaces", status_code=201)
def crear_enlace(
    plan_id: int,
    body: EnlaceIn,
    request: Request,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_role(ROLES_EDICION)),
):
    try:
        e = svc.crear_enlace(db, plan_id, body.dias, current_user["id"])
        db.commit()
    except svc.PlanError as ex:
        db.rollback()
        raise _http(ex) from ex
    bitacora.registrar(
        bitacora.ENLACE_VISITA_CREADO,
        request=request,
        usuario=current_user,
        detalle={"plan_id": plan_id, "enlace_id": e["id"], "vence_en": e["vence_en"]},
    )
    return {**e, "aviso": "Guarde o comparta el enlace ahora: el token no se vuelve a mostrar."}


@router.post("/planes/{plan_id}/enlaces/renovar", status_code=201)
def renovar_enlace(
    plan_id: int,
    body: EnlaceIn,
    request: Request,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_role(ROLES_EDICION)),
):
    """
    "Generar enlace nuevo" (paso 0 de F10a): revoca todos los enlaces vigentes
    del plan y crea uno. Es la única forma de cambiar el enlace que imprime la
    hoja del plan; queda en la bitácora (revocados y creado).
    """
    try:
        e = svc.renovar_enlace(db, plan_id, body.dias, current_user["id"])
        db.commit()
    except svc.PlanError as ex:
        db.rollback()
        raise _http(ex) from ex
    for rid in e["revocados"]:
        bitacora.registrar(
            bitacora.ENLACE_VISITA_REVOCADO,
            request=request,
            usuario=current_user,
            detalle={"plan_id": plan_id, "enlace_id": rid, "motivo": "renovado", "reemplazo": e["id"]},
        )
    bitacora.registrar(
        bitacora.ENLACE_VISITA_CREADO,
        request=request,
        usuario=current_user,
        detalle={"plan_id": plan_id, "enlace_id": e["id"], "vence_en": e["vence_en"], "reemplaza": e["revocados"]},
    )
    return {**e, "aviso": "El enlace anterior quedó revocado: imprima de nuevo la hoja del plan."}


@router.post("/planes/{plan_id}/enlaces/{enlace_id}/revocar")
def revocar_enlace(
    plan_id: int,
    enlace_id: int,
    request: Request,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_role(ROLES_EDICION)),
):
    try:
        svc.revocar_enlace(db, plan_id, enlace_id, current_user["id"])
        db.commit()
    except svc.PlanError as e:
        db.rollback()
        raise _http(e) from e
    bitacora.registrar(
        bitacora.ENLACE_VISITA_REVOCADO,
        request=request,
        usuario=current_user,
        detalle={"plan_id": plan_id, "enlace_id": enlace_id},
    )
    return svc.detalle_plan(db, plan_id)


@router.post("/planes/{plan_id}/pdf")
def pdf(
    plan_id: int,
    body: PdfIn,
    request: Request,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_role(ROLES_EDICION)),
):
    from api.services.visitas_pdf import generar_pdf_plan

    try:
        p = svc._plan_abierto(db, plan_id)
        token = body.token
        vigente = svc.enlace_de_token(db, plan_id, token) if token else None
        if token and not vigente:
            raise svc.PlanError("El enlace indicado no está vigente para este plan", 422)
        # Paso 0 de F10a: imprimir NO crea enlaces si el plan ya tiene uno
        # vigente. Se reutiliza; uno nuevo solo con "Generar enlace nuevo".
        nuevo = False
        enlace: dict[str, Any] | None
        if vigente and token:
            enlace = {"id": vigente["id"], "url": svc.url_enlace(token), "vence_en": vigente["vence_en"].isoformat()}
        else:
            enlace = svc.enlace_reimprimible(db, plan_id)
            if enlace is None and svc.enlaces_vigentes(db, plan_id):
                raise svc.PlanError(
                    "El plan tiene un enlace vigente creado antes de que la hoja se pudiera reimprimir con el "
                    "mismo enlace. Use «Generar enlace nuevo» (revoca el anterior) y vuelva a imprimir.",
                    409,
                )
            if enlace is None:
                enlace = svc.crear_enlace(db, plan_id, body.dias, current_user["id"])
                nuevo = True
                db.commit()
                bitacora.registrar(
                    bitacora.ENLACE_VISITA_CREADO,
                    request=request,
                    usuario=current_user,
                    detalle={
                        "plan_id": plan_id,
                        "enlace_id": enlace["id"],
                        "vence_en": enlace["vence_en"],
                        "para": "pdf",
                    },
                )
        if not nuevo:
            bitacora.registrar(
                bitacora.ENLACE_VISITA_REIMPRESO,
                request=request,
                usuario=current_user,
                detalle={"plan_id": plan_id, "enlace_id": enlace["id"], "para": "pdf"},
            )
        datos = svc.detalle_plan(db, plan_id)
        contenido = generar_pdf_plan(
            datos, svc.geometria_red(db, p["red_id"]), enlace, current_user.get("username") or ""
        )
    except svc.PlanError as e:
        db.rollback()
        raise _http(e) from e
    headers = {
        "Content-Disposition": f'attachment; filename="plan_visita_{plan_id}.pdf"',
        "X-Enlace-Visita-Id": str(enlace["id"]),
        "X-Enlace-Visita-Nuevo": "1" if nuevo else "0",
        "Cache-Control": "no-store",
        "X-Enlace-Visita": enlace["url"],
    }
    return Response(content=contenido, media_type="application/pdf", headers=headers)


@router.post("/planes/{plan_id}/cerrar")
def cerrar(
    plan_id: int,
    body: CierreIn,
    request: Request,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_role(ROLES_EDICION)),
):
    try:
        resumen = svc.cerrar_plan(db, plan_id, body.confirmar_pendientes, current_user["id"])
    except svc.PlanError as e:
        db.rollback()
        raise _http(e) from e
    bitacora.registrar(
        bitacora.PLAN_VISITA_CERRADO,
        request=request,
        usuario=current_user,
        detalle={
            "plan_id": plan_id,
            "cubiertos": resumen["cubiertos"],
            "pendientes": len(resumen["pendientes"]),
            "nuevos_n3": len(resumen["nuevos_n3"]),
            "enlaces_revocados": resumen["enlaces_revocados"],
        },
    )
    return svc.detalle_plan(db, plan_id)


@router.post("/enlace")
def ver_por_enlace(body: TokenIn, request: Request, db: Session = Depends(get_db)):
    """
    ÚNICA ruta pública de F12 (PLAN_MAESTRO §1.1). Devuelve solo el plan del
    token, si está vigente. El token llega en el cuerpo (nunca en la URL, que
    queda en los logs) y no sirve como sesión en ninguna otra ruta.
    """
    e = svc.resolver_token(db, body.token)
    if not e:
        bitacora.registrar(
            bitacora.ENLACE_VISITA_RECHAZADO,
            request=request,
            exito=False,
            detalle={"token_sha256_prefijo": svc.hash_token(body.token)[:12]},
        )
        raise HTTPException(
            status_code=404, detail="El enlace no existe, venció o fue revocado. Pida uno nuevo a la oficina."
        )
    bitacora.registrar(
        bitacora.ENLACE_VISITA_USADO, request=request, detalle={"plan_id": e["plan_id"], "enlace_id": e["id"]}
    )
    return svc.vista_publica(db, e["plan_id"], e["vence_en"])
