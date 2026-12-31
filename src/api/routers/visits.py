# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
Field visit plans prepared from the office (F12).

Roles: `ingeniero` and `admin` create, edit, simulate, share and close;
`operador` reads them (and records readings in /field against the plan).

GET    /visits/suggestions?network_id=           suggested points with their reasons
GET    /visits/plans?network_id=                 plans of the network
POST   /visits/plans                        create (suggested or chosen points)
GET    /visits/plans/{id}                   detail: points, expected pressure, coverage
PATCH  /visits/plans/{id}                   name, date/time, notes
POST   /visits/plans/{id}/points            add a node by hand
PATCH  /visits/plans/{id}/points/{pid}      access and instrument
DELETE /visits/plans/{id}/points/{pid}      remove
POST   /visits/plans/{id}/simulate           simulate again at the planned time
POST   /visits/plans/{id}/links           read-only link (token shown once)
POST   /visits/plans/{id}/links/{eid}/revoke
POST   /visits/plans/{id}/links/renew   "Generar enlace nuevo": revokes the current ones and creates one
POST   /visits/plans/{id}/pdf               printable sheet with a QR to the link
POST   /visits/plans/{id}/close            closing with what was covered, what is pending and the confidence
POST   /visits/link                        PUBLIC: the plan of a valid token (read only)
"""

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import Response
from sqlalchemy.orm import Session

from api.core import access_log, rls
from api.core.security import require_role
from api.core.stored_json import to_api
from api.deps import get_db
from api.schemas.tool_endpoint_contracts import VisitSuggestionsOut
from api.schemas.visits import ClosePlanIn, LinkIn, PdfIn, PlanIn, PlanPatch, PointIn, PointPatch, TokenIn
from api.services import visit_workflow as flow
from api.services import visits as svc

router = APIRouter(prefix="/visits", tags=["Visitas de campo"])

EDIT_ROLES = ["admin", "ingeniero"]
READ_ROLES = EDIT_ROLES + ["operador"]

# The broken rules (svc.PlanError) reach the client in RFC 9457 with their code; the session is closed without
# committing, so whatever was not committed is discarded.


@router.get("/suggestions", response_model=VisitSuggestionsOut, summary="Sugerencias")
def suggestions(
    network_id: int = Query(...),
    limit: int = Query(svc.DEFAULT_SUGGESTIONS, ge=1, le=svc.MAX_POINTS),
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_role(EDIT_ROLES)),
) -> dict[str, Any]:
    """Puntos sugeridos para medir en la red, con el porqué de cada uno."""
    return to_api(svc.suggest(db, network_id, limit))


@router.get("/plans", response_model=None, summary="Listar")
def list_items(
    network_id: int = Query(...), db: Session = Depends(get_db), current_user: dict = Depends(require_role(READ_ROLES))
) -> dict[str, Any]:
    """Planes de visita de la red."""
    svc.network(db, network_id)
    return {"network_id": network_id, "plans": svc.list_plans(db, network_id)}


@router.post("/plans", status_code=201, response_model=None, summary="Crear")
def create(
    body: PlanIn,
    request: Request,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_role(EDIT_ROLES)),
) -> dict[str, Any]:
    """Crea un plan con los nodos elegidos o con las sugerencias y encola su simulación."""
    r = svc.create_plan(
        db,
        network_id=body.network_id,
        name=body.name,
        visit_date=body.visit_date,
        notes=body.notes,
        nodes=body.nodes,
        limit=body.limit,
        user_id=current_user["id"],
    )
    db.commit()
    flow.enqueue_simulation(db, r["id"], body.network_id)
    access_log.register(
        access_log.VISIT_PLAN_CREATED,
        request=request,
        user=current_user,
        detail={"plan_id": r["id"], "red_id": body.network_id},
    )
    return svc.plan_detail(db, r["id"])


@router.get("/plans/{plan_id}", response_model=None, summary="Detalle")
def detail(
    plan_id: int, db: Session = Depends(get_db), current_user: dict = Depends(require_role(READ_ROLES))
) -> dict[str, Any]:
    """Detalle del plan: puntos, presión esperada y cobertura."""
    return svc.plan_detail(db, plan_id)


@router.patch("/plans/{plan_id}", response_model=None, summary="Editar")
def edit(
    plan_id: int,
    body: PlanPatch,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_role(EDIT_ROLES)),
) -> dict[str, Any]:
    """Cambia nombre, fecha prevista o notas; si cambia la hora, vuelve a simular."""
    resimulate = svc.update_plan(
        db,
        plan_id,
        name=body.name,
        visit_date=body.visit_date,
        notes=body.notes,
        given_notes="notes" in body.model_fields_set,
    )
    db.commit()
    if resimulate:
        flow.resimulate(db, plan_id)
    return svc.plan_detail(db, plan_id)


@router.post("/plans/{plan_id}/points", status_code=201, response_model=None, summary="Agregar Punto")
def add_point(
    plan_id: int,
    body: PointIn,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_role(EDIT_ROLES)),
) -> dict[str, Any]:
    """Agrega un nodo a mano y vuelve a simular el plan."""
    svc.add_point(db, plan_id, body.node_id, body.access, body.instrument)
    db.commit()
    flow.resimulate(db, plan_id)
    return svc.plan_detail(db, plan_id)


@router.patch("/plans/{plan_id}/points/{point_id}", response_model=None, summary="Editar Punto")
def edit_point(
    plan_id: int,
    point_id: int,
    body: PointPatch,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_role(EDIT_ROLES)),
) -> dict[str, Any]:
    """Cambia el acceso o el instrumento de un punto."""
    svc.update_point(db, plan_id, point_id, body.access, "access" in body.model_fields_set, body.instrument)
    db.commit()
    return svc.plan_detail(db, plan_id)


@router.delete("/plans/{plan_id}/points/{point_id}", response_model=None, summary="Quitar Punto")
def remove_point(
    plan_id: int,
    point_id: int,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_role(EDIT_ROLES)),
) -> dict[str, Any]:
    """Quita un punto que aún no tiene lecturas registradas."""
    svc.remove_point(db, plan_id, point_id)
    db.commit()
    return svc.plan_detail(db, plan_id)


@router.post("/plans/{plan_id}/simulate", status_code=202, response_model=None, summary="Simular")
def simulate(
    plan_id: int, db: Session = Depends(get_db), current_user: dict = Depends(require_role(EDIT_ROLES))
) -> dict[str, Any]:
    """Vuelve a simular el plan a la hora prevista (503 si la cola no responde)."""
    p = svc._open_plan(db, plan_id)
    tid = flow.enqueue_simulation(db, plan_id, p["network_id"])
    if tid is None:
        raise HTTPException(status_code=503, detail="No se pudo encolar la simulación (cola no disponible)")
    return {"plan_id": plan_id, "task_id": tid}


@router.post("/plans/{plan_id}/links", status_code=201, response_model=None, summary="Crear Enlace")
def create_link(
    plan_id: int,
    body: LinkIn,
    request: Request,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_role(EDIT_ROLES)),
) -> dict[str, Any]:
    """Enlace de solo lectura para la cuadrilla; el token se muestra una sola vez."""
    e = svc.create_link(db, plan_id, body.days, current_user["id"])
    db.commit()
    access_log.register(
        access_log.VISIT_LINK_CREATED,
        request=request,
        user=current_user,
        detail={"plan_id": plan_id, "enlace_id": e["id"], "vence_en": e["expires_at"]},
    )
    return {**e, "notice": "Guarde o comparta el enlace ahora: el token no se vuelve a mostrar."}


@router.post("/plans/{plan_id}/links/renew", status_code=201, response_model=None, summary="Renovar Enlace")
def renew_link(
    plan_id: int,
    body: LinkIn,
    request: Request,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_role(EDIT_ROLES)),
) -> dict[str, Any]:
    """
    "Generar enlace nuevo" (paso 0 de F10a): revoca todos los enlaces vigentes
    del plan y crea uno. Es la única forma de cambiar el enlace que imprime la
    hoja del plan; queda en la bitácora (revocados y creado).
    """
    e = svc.renew_link(db, plan_id, body.days, current_user["id"])
    db.commit()
    for rid in e["revoked"]:
        access_log.register(
            access_log.VISIT_LINK_REVOKED,
            request=request,
            user=current_user,
            detail={"plan_id": plan_id, "enlace_id": rid, "motivo": "renovado", "reemplazo": e["id"]},
        )
    access_log.register(
        access_log.VISIT_LINK_CREATED,
        request=request,
        user=current_user,
        detail={"plan_id": plan_id, "enlace_id": e["id"], "vence_en": e["expires_at"], "reemplaza": e["revoked"]},
    )
    return {**e, "notice": "El enlace anterior quedó revocado: imprima de nuevo la hoja del plan."}


@router.post("/plans/{plan_id}/links/{link_id}/revoke", response_model=None, summary="Revocar Enlace")
def revoke_link(
    plan_id: int,
    link_id: int,
    request: Request,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_role(EDIT_ROLES)),
) -> dict[str, Any]:
    """Revoca un enlace del plan."""
    svc.revoke_link(db, plan_id, link_id, current_user["id"])
    db.commit()
    access_log.register(
        access_log.VISIT_LINK_REVOKED,
        request=request,
        user=current_user,
        detail={"plan_id": plan_id, "enlace_id": link_id},
    )
    return svc.plan_detail(db, plan_id)


@router.post("/plans/{plan_id}/pdf")
def pdf(
    plan_id: int,
    body: PdfIn,
    request: Request,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_role(EDIT_ROLES)),
) -> Response:
    """Hoja imprimible del plan con QR al enlace vigente (o a uno nuevo si no hay)."""
    content, link, new_item = flow.pdf_sheet(db, request, plan_id, body.token, body.days, current_user)
    headers = {
        "Content-Disposition": f'attachment; filename="plan_visita_{plan_id}.pdf"',
        "X-Visit-Link-Id": str(link["id"]),
        "X-Visit-Link-New": "1" if new_item else "0",
        "Cache-Control": "no-store",
        "X-Visit-Link": link["url"],
    }
    return Response(content=content, media_type="application/pdf", headers=headers)


@router.post("/plans/{plan_id}/close", response_model=None, summary="Cerrar")
def close(
    plan_id: int,
    body: ClosePlanIn,
    request: Request,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_role(EDIT_ROLES)),
) -> dict[str, Any]:
    """Cierra el plan con lo cubierto, lo pendiente y la confianza ganada."""
    summary = svc.close_plan(db, plan_id, body.confirm_pending, current_user["id"])
    access_log.register(
        access_log.VISIT_PLAN_CLOSED,
        request=request,
        user=current_user,
        detail={
            "plan_id": plan_id,
            "cubiertos": summary["cubiertos"],
            "pendientes": len(summary["pendientes"]),
            "nuevos_n3": len(summary["nuevos_n3"]),
            "enlaces_revocados": summary["enlaces_revocados"],
        },
    )
    return svc.plan_detail(db, plan_id)


@router.post("/link", response_model=None, summary="Ver Por Enlace")
def view_by_link(body: TokenIn, request: Request, db: Session = Depends(get_db)) -> dict[str, Any]:
    """
    ÚNICA ruta pública de F12 (PLAN_MAESTRO §1.1). Devuelve solo el plan del
    token, si está vigente. El token llega en el cuerpo (nunca en la URL, que
    queda en los logs) y no sirve como sesión en ninguna otra ruta.
    """
    # F13: the token tells which organization the plan belongs to; it is looked up in system mode and the plan is then
    # read in the context of its organization (new transaction).
    with rls.context(rls.SYSTEM):
        e = svc.resolve_token(db, body.token)
        organization = e["organization_id"] if e else None
        db.commit()
    if not e or organization is None:
        access_log.register(
            access_log.VISIT_LINK_REJECTED,
            request=request,
            success=False,
            detail={"token_sha256_prefijo": svc.hash_token(body.token)[:12]},
        )
        raise HTTPException(
            status_code=404, detail="El enlace no existe, venció o fue revocado. Pida uno nuevo a la oficina."
        )
    access_log.register(
        access_log.VISIT_LINK_USED, request=request, detail={"plan_id": e["plan_id"], "enlace_id": e["id"]}
    )
    with rls.context(rls.for_organization(organization)):
        return svc.public_view(db, e["plan_id"], e["expires_at"])
