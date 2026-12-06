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

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import Response
from sqlalchemy.orm import Session

from api.core import bitacora, rls
from api.core.security import require_role
from api.deps import get_db
from api.schemas.visitas import CierreIn, EnlaceIn, PdfIn, PlanIn, PlanPatch, PuntoIn, PuntoPatch, TokenIn
from api.services import visitas as svc
from api.services import visitas_flujo as flujo

router = APIRouter(prefix="/visitas", tags=["Visitas de campo"])

ROLES_EDICION = ["admin", "ingeniero"]
ROLES_LECTURA = ROLES_EDICION + ["operador"]

# Las reglas incumplidas (svc.PlanError) llegan al cliente en RFC 9457 con su
# código; la sesión se cierra sin confirmar, así que lo no confirmado se descarta.


@router.get("/sugerencias", response_model=None)
def sugerencias(
    red_id: int = Query(...),
    limite: int = Query(svc.SUGERENCIAS_POR_DEFECTO, ge=1, le=svc.MAX_PUNTOS),
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_role(ROLES_EDICION)),
) -> dict[str, Any]:
    """Puntos sugeridos para medir en la red, con el porqué de cada uno."""
    return svc.sugerir(db, red_id, limite)


@router.get("/planes", response_model=None)
def listar(
    red_id: int = Query(...), db: Session = Depends(get_db), current_user: dict = Depends(require_role(ROLES_LECTURA))
) -> dict[str, Any]:
    """Planes de visita de la red."""
    svc.red(db, red_id)
    return {"red_id": red_id, "planes": svc.listar_planes(db, red_id)}


@router.post("/planes", status_code=201, response_model=None)
def crear(
    body: PlanIn,
    request: Request,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_role(ROLES_EDICION)),
) -> dict[str, Any]:
    """Crea un plan con los nodos elegidos o con las sugerencias y encola su simulación."""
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
    flujo.encolar_simulacion(db, r["id"], body.red_id)
    bitacora.registrar(
        bitacora.PLAN_VISITA_CREADO,
        request=request,
        usuario=current_user,
        detalle={"plan_id": r["id"], "red_id": body.red_id},
    )
    return svc.detalle_plan(db, r["id"])


@router.get("/planes/{plan_id}", response_model=None)
def detalle(
    plan_id: int, db: Session = Depends(get_db), current_user: dict = Depends(require_role(ROLES_LECTURA))
) -> dict[str, Any]:
    """Detalle del plan: puntos, presión esperada y cobertura."""
    return svc.detalle_plan(db, plan_id)


@router.patch("/planes/{plan_id}", response_model=None)
def editar(
    plan_id: int,
    body: PlanPatch,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_role(ROLES_EDICION)),
) -> dict[str, Any]:
    """Cambia nombre, fecha prevista o notas; si cambia la hora, vuelve a simular."""
    resimular = svc.actualizar_plan(
        db,
        plan_id,
        nombre=body.nombre,
        fecha_visita=body.fecha_visita,
        notas=body.notas,
        notas_dadas="notas" in body.model_fields_set,
    )
    db.commit()
    if resimular:
        flujo.resimular(db, plan_id)
    return svc.detalle_plan(db, plan_id)


@router.post("/planes/{plan_id}/puntos", status_code=201, response_model=None)
def agregar_punto(
    plan_id: int,
    body: PuntoIn,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_role(ROLES_EDICION)),
) -> dict[str, Any]:
    """Agrega un nodo a mano y vuelve a simular el plan."""
    svc.agregar_punto(db, plan_id, body.nodo_id, body.acceso, body.instrumento)
    db.commit()
    flujo.resimular(db, plan_id)
    return svc.detalle_plan(db, plan_id)


@router.patch("/planes/{plan_id}/puntos/{punto_id}", response_model=None)
def editar_punto(
    plan_id: int,
    punto_id: int,
    body: PuntoPatch,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_role(ROLES_EDICION)),
) -> dict[str, Any]:
    """Cambia el acceso o el instrumento de un punto."""
    svc.actualizar_punto(db, plan_id, punto_id, body.acceso, "acceso" in body.model_fields_set, body.instrumento)
    db.commit()
    return svc.detalle_plan(db, plan_id)


@router.delete("/planes/{plan_id}/puntos/{punto_id}", response_model=None)
def quitar_punto(
    plan_id: int,
    punto_id: int,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_role(ROLES_EDICION)),
) -> dict[str, Any]:
    """Quita un punto que aún no tiene lecturas registradas."""
    svc.quitar_punto(db, plan_id, punto_id)
    db.commit()
    return svc.detalle_plan(db, plan_id)


@router.post("/planes/{plan_id}/simular", status_code=202, response_model=None)
def simular(
    plan_id: int, db: Session = Depends(get_db), current_user: dict = Depends(require_role(ROLES_EDICION))
) -> dict[str, Any]:
    """Vuelve a simular el plan a la hora prevista (503 si la cola no responde)."""
    p = svc._plan_abierto(db, plan_id)
    tid = flujo.encolar_simulacion(db, plan_id, p["red_id"])
    if tid is None:
        raise HTTPException(status_code=503, detail="No se pudo encolar la simulación (cola no disponible)")
    return {"plan_id": plan_id, "task_id": tid}


@router.post("/planes/{plan_id}/enlaces", status_code=201, response_model=None)
def crear_enlace(
    plan_id: int,
    body: EnlaceIn,
    request: Request,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_role(ROLES_EDICION)),
) -> dict[str, Any]:
    """Enlace de solo lectura para la cuadrilla; el token se muestra una sola vez."""
    e = svc.crear_enlace(db, plan_id, body.dias, current_user["id"])
    db.commit()
    bitacora.registrar(
        bitacora.ENLACE_VISITA_CREADO,
        request=request,
        usuario=current_user,
        detalle={"plan_id": plan_id, "enlace_id": e["id"], "vence_en": e["vence_en"]},
    )
    return {**e, "aviso": "Guarde o comparta el enlace ahora: el token no se vuelve a mostrar."}


@router.post("/planes/{plan_id}/enlaces/renovar", status_code=201, response_model=None)
def renovar_enlace(
    plan_id: int,
    body: EnlaceIn,
    request: Request,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_role(ROLES_EDICION)),
) -> dict[str, Any]:
    """
    "Generar enlace nuevo" (paso 0 de F10a): revoca todos los enlaces vigentes
    del plan y crea uno. Es la única forma de cambiar el enlace que imprime la
    hoja del plan; queda en la bitácora (revocados y creado).
    """
    e = svc.renovar_enlace(db, plan_id, body.dias, current_user["id"])
    db.commit()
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


@router.post("/planes/{plan_id}/enlaces/{enlace_id}/revocar", response_model=None)
def revocar_enlace(
    plan_id: int,
    enlace_id: int,
    request: Request,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_role(ROLES_EDICION)),
) -> dict[str, Any]:
    """Revoca un enlace del plan."""
    svc.revocar_enlace(db, plan_id, enlace_id, current_user["id"])
    db.commit()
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
) -> Response:
    """Hoja imprimible del plan con QR al enlace vigente (o a uno nuevo si no hay)."""
    contenido, enlace, nuevo = flujo.hoja_pdf(db, request, plan_id, body.token, body.dias, current_user)
    headers = {
        "Content-Disposition": f'attachment; filename="plan_visita_{plan_id}.pdf"',
        "X-Enlace-Visita-Id": str(enlace["id"]),
        "X-Enlace-Visita-Nuevo": "1" if nuevo else "0",
        "Cache-Control": "no-store",
        "X-Enlace-Visita": enlace["url"],
    }
    return Response(content=contenido, media_type="application/pdf", headers=headers)


@router.post("/planes/{plan_id}/cerrar", response_model=None)
def cerrar(
    plan_id: int,
    body: CierreIn,
    request: Request,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_role(ROLES_EDICION)),
) -> dict[str, Any]:
    """Cierra el plan con lo cubierto, lo pendiente y la confianza ganada."""
    resumen = svc.cerrar_plan(db, plan_id, body.confirmar_pendientes, current_user["id"])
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


@router.post("/enlace", response_model=None)
def ver_por_enlace(body: TokenIn, request: Request, db: Session = Depends(get_db)) -> dict[str, Any]:
    """
    ÚNICA ruta pública de F12 (PLAN_MAESTRO §1.1). Devuelve solo el plan del
    token, si está vigente. El token llega en el cuerpo (nunca en la URL, que
    queda en los logs) y no sirve como sesión en ninguna otra ruta.
    """
    # F13: el token dice de qué organización es el plan; se busca en modo sistema y
    # el plan se lee ya en el contexto de su organización (transacción nueva).
    with rls.contexto(rls.SISTEMA):
        e = svc.resolver_token(db, body.token)
        organizacion = e["organizacion_id"] if e else None
        db.commit()
    if not e or organizacion is None:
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
    with rls.contexto(rls.de_organizacion(organizacion)):
        return svc.vista_publica(db, e["plan_id"], e["vence_en"])
