# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
Audit and technical supervision of new projects and extensions (Week 3).

POST /auditoria/diagnostico                  diagnosis in memory (nothing is stored)
POST /auditoria/proyectos                    creates the project if nothing blocks it
GET  /auditoria/proyectos                    list
GET  /auditoria/proyectos/{id}               detail (geojson, diagnosis, tie-ins, last audit)
PUT  /auditoria/proyectos/{id}/empalmes      confirms the tie-ins with the existing network
POST /auditoria/proyectos/{id}/ejecutar      enqueues the regulatory audit (queue `audit`)
GET  /auditoria/proyectos/{id}/auditorias/{run_id}  result and findings
POST /auditoria/proyectos/{id}/auditorias/{run_id}/excepcion  justified exception (F24c)
GET  /auditoria/proyectos/{id}/dictamen.pdf  last audit opinion
GET  /auditoria/reglas  ·  PUT /auditoria/reglas/{codigo}
GET  /auditoria/verificar/{huella}           public verification of the audit opinion (QR)
"""

from typing import Any, Literal

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Request, UploadFile
from fastapi.responses import JSONResponse, Response
from sqlalchemy.orm import Session

from api.core import access_log, rls
from api.core.errors import DomainError
from api.core.problems import problem
from api.core.security import require_role
from api.deps import get_db
from api.schemas.audit import ConnectionsIn, ExceptionIn, RuleIn
from api.services.audit import ingestion, justified_exception, projects, service
from api.services.regulatory import RegulatoryService

ZoneType = Literal["residencial_unifamiliar", "residencial_multifamiliar", "comercial", "industrial", "publica"]

router = APIRouter(prefix="/auditoria", tags=["Auditoría de proyectos"])

EDIT_ROLES = ["admin", "ingeniero"]
READ_ROLES = ["admin", "ingeniero", "gerencia"]


def _error(e: ingestion.IngestionError) -> JSONResponse:
    """Ingestion error in RFC 9457 format, with its extra data as extensions."""
    return problem(None, e.http_status, str(e), **e.extra)


async def _read(file: UploadFile) -> bytes:
    if not (file.filename or "").lower().endswith(".inp"):
        raise HTTPException(status_code=400, detail="Suba un archivo EPANET .inp")
    return await file.read()


@router.post("/diagnostico", response_model=None, summary="Diagnostico")
async def diagnosis(
    tipo: str = Form(...),
    crs: str | None = Form(None),
    red_objetivo_id: int | None = Form(None),
    target_municipio_id: int | None = Form(
        None, deprecated=True, description="Alias obsoleto de red_objetivo_id (F13)"
    ),
    radio_empalme_m: float = Form(ingestion.DEFAULT_CONNECTION_RADIUS_M, gt=0, le=50),
    puntos_control: str | None = Form(None, description="JSON [{nodo|x,y, lon, lat}] para coordenadas locales"),
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_role(EDIT_ROLES)),
) -> dict[str, Any] | JSONResponse:
    """Saneamiento topológico, CRS y empalmes EN MEMORIA. No guarda nada."""
    content = await _read(file)
    red_objetivo_id = red_objetivo_id if red_objetivo_id is not None else target_municipio_id
    try:
        a = ingestion.analyze(
            db, content, tipo, crs, red_objetivo_id, radio_empalme_m, ingestion.points_from_json(puntos_control)
        )
    except ingestion.IngestionError as e:
        return _error(e)
    return {
        "archivo": file.filename,
        "sha256": a["sha256"],
        "crs": a["crs"],
        "diagnostico": a["diagnostico"],
        "empalmes": a["empalmes"],
        "demanda_existente": a["demanda_existente"],
        "geojson": a["geojson"],
        "radio_empalme_m": radio_empalme_m,
    }


@router.post("/proyectos", status_code=201, response_model=None, summary="Crear Proyecto")
async def create_project(
    nombre: str = Form(..., min_length=3, max_length=200),
    tipo: str = Form(...),
    poblacion_diseno: int = Form(..., gt=0, description="Elige la presión mínima del Art. 61"),
    crs: str | None = Form(None),
    red_objetivo_id: int | None = Form(None),
    target_municipio_id: int | None = Form(
        None, deprecated=True, description="Alias obsoleto de red_objetivo_id (F13)"
    ),
    radio_empalme_m: float = Form(ingestion.DEFAULT_CONNECTION_RADIUS_M, gt=0, le=50),
    puntos_control: str | None = Form(None, description="JSON [{nodo|x,y, lon, lat}] para coordenadas locales"),
    contratista: str | None = Form(None, max_length=200),
    interventor: str | None = Form(None, max_length=200),
    zona: Literal["urbana", "rural"] | None = Form(None, description="Diámetro mínimo del art. 63"),
    tipo_zona: ZoneType | None = Form(None, description="Hidrantes: arts. 70 y 71"),
    distancia_hidrantes_m: float | None = Form(
        None, gt=0, le=2000, description="Cuerpo de bomberos o prestador (zonas no residenciales, art. 71)"
    ),
    dotacion_neta: float | None = Form(None, gt=0, le=1000, description="L/hab·día (art. 43)"),
    k1: float | None = Form(None, gt=0, le=5),
    k2: float | None = Form(None, gt=0, le=5),
    perdidas_pct: float | None = Form(None, ge=0, lt=100, description="Pérdidas técnicas de diseño (art. 44)"),
    altitud_msnm: float | None = Form(None, ge=-100, le=6000, description="Elige la dotación del art. 43"),
    diametro_hidrante_mm: float | None = Form(None, gt=0, le=600, description="Diámetro de los hidrantes (art. 72)"),
    densidad_hab_ha: float | None = Form(None, gt=0, le=5000, description="Densidad residencial (art. 72, 200 hab/ha)"),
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
    red_objetivo_id = red_objetivo_id if red_objetivo_id is not None else target_municipio_id
    try:
        a = ingestion.analyze(
            db, content, tipo, crs, red_objetivo_id, radio_empalme_m, ingestion.points_from_json(puntos_control)
        )
    except ingestion.IngestionError as e:
        return _error(e)
    if not a["diagnostico"]["apto_para_auditoria"]:
        return problem(
            None,
            422,
            "El proyecto tiene errores bloqueantes; corríjalos antes de auditarlo",
            **{"diagnostico": a["diagnostico"], "crs": a["crs"], "empalmes": a["empalmes"]},
        )
    pid = service.create_project(
        db,
        a,
        {
            "nombre": nombre.strip(),
            "tipo": tipo,
            "red_objetivo_id": red_objetivo_id,
            "poblacion_diseno": poblacion_diseno,
            "contratista": contratista,
            "interventor": interventor,
            "archivo_nombre": file.filename,
            "radio_empalme_m": radio_empalme_m,
            "zona": zona,
            "tipo_zona": tipo_zona,
            "distancia_hidrantes_m": distancia_hidrantes_m,
            "dotacion_neta": dotacion_neta,
            "k1": k1,
            "k2": k2,
            "perdidas_pct": perdidas_pct,
            "altitud_msnm": altitud_msnm,
            "diametro_hidrante_mm": diametro_hidrante_mm,
            "densidad_hab_ha": densidad_hab_ha,
        },
        content,
        current_user["id"],
    )
    return {
        "id": pid,
        "crs": a["crs"],
        "diagnostico": a["diagnostico"],
        "empalmes": a["empalmes"],
        "demanda_existente": a["demanda_existente"],
    }


@router.get("/proyectos", response_model=None, summary="Listar Proyectos")
def list_projects(
    db: Session = Depends(get_db), current_user: dict = Depends(require_role(READ_ROLES))
) -> dict[str, Any]:
    """Proyectos, el más reciente primero, con el estado de su última auditoría."""
    return projects.list_items(db)


@router.get("/proyectos/{pid}", response_model=None, summary="Detalle Proyecto")
def project_detail(
    pid: int, db: Session = Depends(get_db), current_user: dict = Depends(require_role(READ_ROLES))
) -> dict[str, Any]:
    """Detalle del proyecto: GeoJSON, diagnóstico, empalmes y última auditoría."""
    return projects.detail(db, pid)


@router.put("/proyectos/{pid}/empalmes", response_model=None, summary="Confirmar Empalmes")
def confirm_connections(
    pid: int,
    body: ConnectionsIn,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_role(EDIT_ROLES)),
) -> dict[str, Any]:
    """Confirma los empalmes del proyecto con la red existente (422 si alguno no fue detectado)."""
    return projects.confirm_connections(db, pid, body.confirmados, body.demanda_reemplazada)


@router.post("/proyectos/{pid}/ejecutar", status_code=202, response_model=None, summary="Ejecutar")
def execute(
    pid: int, db: Session = Depends(get_db), current_user: dict = Depends(require_role(EDIT_ROLES))
) -> dict[str, Any]:
    """Encola la auditoría normativa en la cola `auditoria` (409 si ya hay una en curso)."""
    return projects.enqueue_execution(db, pid, current_user["id"])


@router.get("/proyectos/{pid}/auditorias/{run_id}", response_model=None, summary="Resultado")
def result(
    pid: int,
    run_id: int,
    severidad: str | None = Query(None, pattern="^(incumple|advertencia|informativo)$"),
    escenario: str | None = Query(None),
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_role(READ_ROLES)),
) -> dict[str, Any]:
    """Resultado de una auditoría con sus hallazgos, filtrables por severidad y escenario."""
    return projects.result(db, pid, run_id, severidad, escenario)


@router.post("/proyectos/{pid}/auditorias/{run_id}/excepcion", response_model=None, summary="Excepcion Justificada")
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
            db, pid, run_id, current_user["id"], body.justificacion, body.mitigacion, body.password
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
    return exc


@router.get("/proyectos/{pid}/dictamen.pdf", summary="Dictamen Pdf")
def opinion_pdf(
    pid: int, db: Session = Depends(get_db), current_user: dict = Depends(require_role(READ_ROLES))
) -> Response:
    """Último dictamen del proyecto en PDF, con su SHA-256 y su huella en las cabeceras."""
    d = projects.opinion(db, pid)
    return Response(
        d["contenido"],
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="{d["nombre"]}"',
            "X-Content-SHA256": d["pdf_sha256"],
            "X-Huella-SHA256": d["huella_sha256"],
        },
    )


@router.get("/reglas", response_model=None, summary="Listar Reglas")
def list_rules(db: Session = Depends(get_db), current_user: dict = Depends(require_role(READ_ROLES))) -> dict[str, Any]:
    """Todas las reglas, incluidas las operativas (escenarios y telecontrol, F5)."""
    return {"reglas": list(RegulatoryService(db).rules().values())}


@router.put("/reglas/{codigo}", response_model=None, summary="Actualizar Regla")
def update_rule(
    codigo: str,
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
        version = projects.update_rule(db, codigo, body, current_user["id"], current_user.get("rol_nombre"))
    except DomainError as e:
        if e.status == 403:
            access_log.register(
                access_log.REGULATORY_RULE_DENIED,
                request=request,
                user=current_user,
                success=False,
                detail={"codigo": codigo, "motivo": e.detail},
            )
        raise
    access_log.register(
        access_log.RULE_EDITED,
        request=request,
        user=current_user,
        detail={"codigo": codigo, "version": version, **body.model_dump()},
    )
    return RegulatoryService(db).rules()[codigo]


@router.get("/verificar/{huella}", response_model=None, summary="Verificar")
def verify(huella: str, db: Session = Depends(get_db)) -> dict[str, Any]:
    """
    Verificación pública del dictamen (destino del QR). Solo confirma
    autenticidad: proyecto, veredicto, fecha y SHA-256 del PDF. Sin datos de la red.
    """
    # F13: public and with no organization; it only returns the document of that hash
    with rls.context(rls.SYSTEM):
        return projects.verify(db, huella)
