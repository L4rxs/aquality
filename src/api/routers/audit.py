# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
Audit and technical supervision of new projects and extensions (Week 3).
POST /audits/diagnosis                  diagnosis in memory (nothing is stored)
POST /audits/projects                    creates the project if nothing blocks it
GET  /audits/projects                    list
GET  /audits/projects/{id}               detail (geojson, diagnosis, tie-ins, last audit)
PUT  /audits/projects/{id}/connections      confirms the tie-ins with the existing network
POST /audits/projects/{id}/execute      enqueues the regulatory audit (queue `audit`)
GET  /audits/projects/{id}/runs/{run_id}  result and findings
POST /audits/projects/{id}/runs/{run_id}/exception  justified exception (F24c)
GET  /audits/projects/{id}/opinion.pdf  last audit opinion
GET  /audits/rules  ·  PUT /audits/rules/{code}
GET  /audits/verify/{fingerprint}           public verification of the audit opinion (QR)
"""

from typing import Any, Literal

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Request, UploadFile
from fastapi.responses import JSONResponse, Response
from sqlalchemy.orm import Session

from api.core import access_log, rls
from api.core.errors import DomainError
from api.core.problems import problem
from api.core.security import require_role
from api.core.stored_json import to_api, to_stored
from api.deps import get_db
from api.schemas.audit import ConnectionsIn, ExceptionIn, RuleIn
from api.schemas.tool_endpoint_contracts import AuditRulesListOut, AuditRunResultOut, AuditVerificationOut
from api.services.audit import ingestion, justified_exception, projects, service
from api.services.regulatory import RegulatoryService

ZoneType = Literal["residencial_unifamiliar", "residencial_multifamiliar", "comercial", "industrial", "publica"]

router = APIRouter(prefix="/audits", tags=["Auditoría de proyectos"])
# Address printed in the QR of every PDF already delivered: it is never renamed or removed (E0i4).
printed_links = APIRouter(prefix="/auditoria", tags=["Auditoría de proyectos"])

EDIT_ROLES = ["admin", "ingeniero"]
READ_ROLES = ["admin", "ingeniero", "gerencia"]


def _error(e: ingestion.IngestionError) -> JSONResponse:
    """Ingestion error in RFC 9457 format, with its extra data as extensions."""
    return problem(None, e.http_status, str(e), **e.extra)


async def _read(file: UploadFile) -> bytes:
    if not (file.filename or "").lower().endswith(".inp"):
        raise HTTPException(status_code=400, detail="Suba un archivo EPANET .inp")
    return await file.read()


@router.post("/diagnosis", response_model=None, summary="Diagnostico")
async def diagnosis(
    type: str = Form(...),
    crs: str | None = Form(None),
    target_network_id: int | None = Form(None),
    connection_radius_m: float = Form(ingestion.DEFAULT_CONNECTION_RADIUS_M, gt=0, le=50),
    control_points: str | None = Form(None, description="JSON [{node|x,y, lon, lat}] para coordenadas locales"),
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_role(EDIT_ROLES)),
) -> dict[str, Any] | JSONResponse:
    """Saneamiento topológico, CRS y empalmes EN MEMORIA. No guarda nada."""
    content = await _read(file)
    try:
        a = ingestion.analyze(
            db, content, type, crs, target_network_id, connection_radius_m, ingestion.points_from_json(control_points)
        )
    except ingestion.IngestionError as e:
        return _error(e)
    return {
        "file": file.filename,
        "sha256": a["sha256"],
        "crs": to_api(a["crs"]),
        "diagnosis": to_api(a["diagnostico"]),
        "connections": to_api(a["empalmes"]),
        "existing_demand": to_api(a["demanda_existente"]),
        "geojson": to_api(a["geojson"]),
        "connection_radius_m": connection_radius_m,
    }


@router.post("/projects", status_code=201, response_model=None, summary="Crear Proyecto")
async def create_project(
    name: str = Form(..., min_length=3, max_length=200),
    type: str = Form(...),
    design_population: int = Form(..., gt=0, description="Elige la presión mínima del Art. 61"),
    crs: str | None = Form(None),
    target_network_id: int | None = Form(None),
    connection_radius_m: float = Form(ingestion.DEFAULT_CONNECTION_RADIUS_M, gt=0, le=50),
    control_points: str | None = Form(None, description="JSON [{node|x,y, lon, lat}] para coordenadas locales"),
    contractor: str | None = Form(None, max_length=200),
    supervising_engineer: str | None = Form(None, max_length=200),
    zone: Literal["urbana", "rural"] | None = Form(None, description="Diámetro mínimo del art. 63"),
    zone_type: ZoneType | None = Form(None, description="Hidrantes: arts. 70 y 71"),
    hydrant_spacing_m: float | None = Form(
        None, gt=0, le=2000, description="Cuerpo de bomberos o prestador (zonas no residenciales, art. 71)"
    ),
    net_supply_rate: float | None = Form(None, gt=0, le=1000, description="L/hab·día (art. 43)"),
    k1: float | None = Form(None, gt=0, le=5),
    k2: float | None = Form(None, gt=0, le=5),
    losses_pct: float | None = Form(None, ge=0, lt=100, description="Pérdidas técnicas de diseño (art. 44)"),
    altitude_masl: float | None = Form(None, ge=-100, le=6000, description="Elige la dotación del art. 43"),
    hydrant_diameter_mm: float | None = Form(None, gt=0, le=600, description="Diámetro de los hidrantes (art. 72)"),
    density_pop_ha: float | None = Form(None, gt=0, le=5000, description="Densidad residencial (art. 72, 200 hab/ha)"),
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_role(EDIT_ROLES)),
) -> dict[str, Any] | JSONResponse:
    """
    Valida en memoria; si hay errores bloqueantes responde 422 con el
    diagnóstico y NO persiste nada. Si no, guarda el proyecto aislado.

    F27: zona, tipo de zona y los valores de diseño declarados (dotación, K1,
    K2, pérdidas, altitud, diámetro de hidrante y densidad) son opcionales; sin ellos las reglas por zona se
    aplican como observación y las comprobaciones de diseño quedan sin evaluar.
    """
    content = await _read(file)
    try:
        a = ingestion.analyze(
            db, content, type, crs, target_network_id, connection_radius_m, ingestion.points_from_json(control_points)
        )
    except ingestion.IngestionError as e:
        return _error(e)
    if not a["diagnostico"]["apto_para_auditoria"]:
        return problem(
            None,
            422,
            "El proyecto tiene errores bloqueantes; corríjalos antes de auditarlo",
            diagnosis=a["diagnostico"],
            crs=a["crs"],
            connections=a["empalmes"],
        )
    pid = service.create_project(
        db,
        a,
        {
            "name": name.strip(),
            "type": type,
            "target_network_id": target_network_id,
            "design_population": design_population,
            "contractor": contractor,
            "supervising_engineer": supervising_engineer,
            "file_name": file.filename,
            "connection_radius_m": connection_radius_m,
            "zone": zone,
            "zone_type": zone_type,
            "hydrant_spacing_m": hydrant_spacing_m,
            "net_supply_rate": net_supply_rate,
            "k1": k1,
            "k2": k2,
            "losses_pct": losses_pct,
            "altitude_masl": altitude_masl,
            "hydrant_diameter_mm": hydrant_diameter_mm,
            "density_pop_ha": density_pop_ha,
        },
        content,
        current_user["id"],
    )
    return {
        "id": pid,
        "crs": to_api(a["crs"]),
        "diagnosis": to_api(a["diagnostico"]),
        "connections": to_api(a["empalmes"]),
        "existing_demand": to_api(a["demanda_existente"]),
    }


@router.get("/projects", response_model=None, summary="Listar Proyectos")
def list_projects(
    db: Session = Depends(get_db), current_user: dict = Depends(require_role(READ_ROLES))
) -> dict[str, Any]:
    """Proyectos, el más reciente primero, con el estado de su última auditoría."""
    return projects.list_items(db)


@router.get("/projects/{pid}", response_model=None, summary="Detalle Proyecto")
def project_detail(
    pid: int, db: Session = Depends(get_db), current_user: dict = Depends(require_role(READ_ROLES))
) -> dict[str, Any]:
    """Detalle del proyecto: GeoJSON, diagnóstico, empalmes y última auditoría."""
    return projects.detail(db, pid)


@router.put("/projects/{pid}/connections", response_model=None, summary="Confirmar Empalmes")
def confirm_connections(
    pid: int,
    body: ConnectionsIn,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_role(EDIT_ROLES)),
) -> dict[str, Any]:
    """Confirma los empalmes del proyecto con la red existente (422 si alguno no fue detectado)."""
    return projects.confirm_connections(db, pid, body.confirmed, body.replaced_demand)


@router.post("/projects/{pid}/execute", status_code=202, response_model=None, summary="Ejecutar")
def execute(
    pid: int, db: Session = Depends(get_db), current_user: dict = Depends(require_role(EDIT_ROLES))
) -> dict[str, Any]:
    """Encola la auditoría normativa en la cola `auditoria` (409 si ya hay una en curso)."""
    return projects.enqueue_execution(db, pid, current_user["id"])


@router.get("/projects/{pid}/runs/{run_id}", response_model=AuditRunResultOut, summary="Resultado")
def result(
    pid: int,
    run_id: int,
    severity: str | None = Query(None, pattern="^(incumple|advertencia|informativo)$"),
    scenario: str | None = Query(None),
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_role(READ_ROLES)),
) -> dict[str, Any]:
    """Resultado de una auditoría con sus hallazgos, filtrables por severidad y escenario."""
    return projects.result(db, pid, run_id, severity, scenario)


@router.post("/projects/{pid}/runs/{run_id}/exception", response_model=None, summary="Excepcion Justificada")
def create_justified_exception(
    pid: int,
    run_id: int,
    body: ExceptionIn,
    request: Request,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_role(EDIT_ROLES)),
) -> dict[str, Any]:
    """Excepción justificada del ingeniero firmante sobre un dictamen RECHAZADO solo por usuarios existentes (F24c).

    Exige su contraseña y un perfil profesional que pueda firmar; queda en la bitácora con nombre y matrícula.
    """
    try:
        exc = justified_exception.issue(
            db, pid, run_id, current_user["id"], body.justification, body.mitigation, body.password
        )
    except DomainError as e:
        access_log.register(
            access_log.EXCEPTION_JUSTIFIED,
            request=request,
            user=current_user,
            success=False,
            resource=f"auditoria:{run_id}",
            detail={"motivo": e.detail},
        )
        raise
    access_log.register(
        access_log.EXCEPTION_JUSTIFIED,
        request=request,
        user=current_user,
        resource=f"auditoria:{run_id}",
        detail={k: exc[k] for k in ("nombre", "matricula", "veredicto_automatico", "usuarios_existentes")}
        | {"justificacion": exc["justificacion"][:500], "mitigacion": exc["mitigacion"][:500]},
    )
    return to_api(exc)


@router.get("/projects/{pid}/opinion.pdf", summary="Dictamen Pdf")
def opinion_pdf(
    pid: int, db: Session = Depends(get_db), current_user: dict = Depends(require_role(READ_ROLES))
) -> Response:
    """Último dictamen del proyecto en PDF, con su SHA-256 y su huella en las cabeceras."""
    d = projects.opinion(db, pid)
    return Response(
        d["content"],
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="{d["name"]}"',
            "X-Content-SHA256": d["pdf_sha256"],
            "X-Fingerprint-SHA256": d["fingerprint_sha256"],
        },
    )


@router.get("/rules", response_model=AuditRulesListOut, summary="Listar Reglas")
def list_rules(db: Session = Depends(get_db), current_user: dict = Depends(require_role(READ_ROLES))) -> dict[str, Any]:
    """Todas las reglas, incluidas las operativas (escenarios y telecontrol, F5)."""
    return {"rules": to_api(list(RegulatoryService(db).rules().values()))}


@router.put("/rules/{code}", response_model=None, summary="Actualizar Regla")
def update_rule(
    code: str,
    body: RuleIn,
    request: Request,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_role(EDIT_ROLES)),
) -> Any:
    """Ajuste de umbrales; cada cambio sube la versión de la regla y del conjunto (que pierde el aval).

    F24c: un requisito normativo (valores, estado o activación de una regla ``normativa``) solo lo
    cambia el administrador, con el artículo fuente y la justificación; el ingeniero ajusta los
    criterios técnicos.
    """
    try:
        version = projects.update_rule(db, code, body, current_user["id"], current_user.get("role_name"))
    except DomainError as e:
        if e.status == 403:
            access_log.register(
                access_log.REGULATORY_RULE_DENIED,
                request=request,
                user=current_user,
                success=False,
                detail={"codigo": code, "motivo": e.detail},
            )
        raise
    access_log.register(
        access_log.RULE_EDITED,
        request=request,
        user=current_user,
        detail={"codigo": code, "version": version, **to_stored(body.model_dump())},
    )
    return to_api(RegulatoryService(db).rules()[code])


@router.get("/verify/{fingerprint}", response_model=AuditVerificationOut, summary="Verificar")
def verify(fingerprint: str, db: Session = Depends(get_db)) -> dict[str, Any]:
    """Verificación pública del dictamen (QR): confirma autenticidad y SHA-256 sin datos de la red."""
    # F13: public and with no organization; it only returns the document of that hash
    with rls.context(rls.SYSTEM):
        return projects.verify(db, fingerprint)


@printed_links.get("/verificar/{huella}", response_model=None, summary="Verificar (dirección impresa en el QR)")
def verify_printed(huella: str, db: Session = Depends(get_db)) -> dict[str, Any]:
    """Dirección impresa en el QR de los PDF: funciona siempre, con las claves con que se imprimió."""
    with rls.context(rls.SYSTEM):
        return projects.printed_verification(db, huella)
