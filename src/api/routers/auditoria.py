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
POST /auditoria/proyectos/{id}/auditorias/{run_id}/excepcion  excepción justificada (F24c)
GET  /auditoria/proyectos/{id}/dictamen.pdf  último dictamen
GET  /auditoria/reglas  ·  PUT /auditoria/reglas/{codigo}
GET  /auditoria/verificar/{huella}           verificación pública del dictamen (QR)
"""

from typing import Any, Literal

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Request, UploadFile
from fastapi.responses import JSONResponse, Response
from sqlalchemy.orm import Session

from api.core import bitacora, rls
from api.core.errores import ErrorDeDominio
from api.core.problemas import problema
from api.core.security import require_role
from api.deps import get_db
from api.schemas.auditoria import EmpalmesIn, ExcepcionIn, ReglaIn
from api.services.auditoria import excepcion, ingesta, proyectos, servicio
from api.services.normativo import ServicioNormativo

TipoZona = Literal["residencial_unifamiliar", "residencial_multifamiliar", "comercial", "industrial", "publica"]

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


@router.post("/diagnostico", response_model=None)
async def diagnostico(
    tipo: str = Form(...),
    crs: str | None = Form(None),
    red_objetivo_id: int | None = Form(None),
    target_municipio_id: int | None = Form(
        None, deprecated=True, description="Alias obsoleto de red_objetivo_id (F13)"
    ),
    radio_empalme_m: float = Form(ingesta.RADIO_EMPALME_POR_DEFECTO_M, gt=0, le=50),
    puntos_control: str | None = Form(None, description="JSON [{nodo|x,y, lon, lat}] para coordenadas locales"),
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_role(ROLES_EDICION)),
) -> dict[str, Any] | JSONResponse:
    """Saneamiento topológico, CRS y empalmes EN MEMORIA. No guarda nada."""
    contenido = await _leer(file)
    red_objetivo_id = red_objetivo_id if red_objetivo_id is not None else target_municipio_id
    try:
        a = ingesta.analizar(
            db, contenido, tipo, crs, red_objetivo_id, radio_empalme_m, ingesta.puntos_de_json(puntos_control)
        )
    except ingesta.IngestaError as e:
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


@router.post("/proyectos", status_code=201, response_model=None)
async def crear_proyecto(
    nombre: str = Form(..., min_length=3, max_length=200),
    tipo: str = Form(...),
    poblacion_diseno: int = Form(..., gt=0, description="Elige la presión mínima del Art. 61"),
    crs: str | None = Form(None),
    red_objetivo_id: int | None = Form(None),
    target_municipio_id: int | None = Form(
        None, deprecated=True, description="Alias obsoleto de red_objetivo_id (F13)"
    ),
    radio_empalme_m: float = Form(ingesta.RADIO_EMPALME_POR_DEFECTO_M, gt=0, le=50),
    puntos_control: str | None = Form(None, description="JSON [{nodo|x,y, lon, lat}] para coordenadas locales"),
    contratista: str | None = Form(None, max_length=200),
    interventor: str | None = Form(None, max_length=200),
    zona: Literal["urbana", "rural"] | None = Form(None, description="Diámetro mínimo del art. 63"),
    tipo_zona: TipoZona | None = Form(None, description="Hidrantes: arts. 70 y 71"),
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
    current_user: dict = Depends(require_role(ROLES_EDICION)),
) -> dict[str, Any] | JSONResponse:
    """
    Valida en memoria; si hay errores bloqueantes responde 422 con el
    diagnóstico y NO persiste nada. Si no, guarda el proyecto aislado.

    F27: zona, tipo de zona y los valores de diseño declarados (dotación, K1,
    K2, pérdidas, altitud, diámetro de hidrante y densidad) son opcionales; sin ellos las reglas por zona se
    aplican como observación y las comprobaciones de diseño quedan sin evaluar.
    """
    contenido = await _leer(file)
    red_objetivo_id = red_objetivo_id if red_objetivo_id is not None else target_municipio_id
    try:
        a = ingesta.analizar(
            db, contenido, tipo, crs, red_objetivo_id, radio_empalme_m, ingesta.puntos_de_json(puntos_control)
        )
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
        contenido,
        current_user["id"],
    )
    return {
        "id": pid,
        "crs": a["crs"],
        "diagnostico": a["diagnostico"],
        "empalmes": a["empalmes"],
        "demanda_existente": a["demanda_existente"],
    }


@router.get("/proyectos", response_model=None)
def listar_proyectos(
    db: Session = Depends(get_db), current_user: dict = Depends(require_role(ROLES_LECTURA))
) -> dict[str, Any]:
    """Proyectos, el más reciente primero, con el estado de su última auditoría."""
    return proyectos.listar(db)


@router.get("/proyectos/{pid}", response_model=None)
def detalle_proyecto(
    pid: int, db: Session = Depends(get_db), current_user: dict = Depends(require_role(ROLES_LECTURA))
) -> dict[str, Any]:
    """Detalle del proyecto: GeoJSON, diagnóstico, empalmes y última auditoría."""
    return proyectos.detalle(db, pid)


@router.put("/proyectos/{pid}/empalmes", response_model=None)
def confirmar_empalmes(
    pid: int, body: EmpalmesIn, db: Session = Depends(get_db), current_user: dict = Depends(require_role(ROLES_EDICION))
) -> dict[str, Any]:
    """Confirma los empalmes del proyecto con la red existente (422 si alguno no fue detectado)."""
    return proyectos.confirmar_empalmes(db, pid, body.confirmados, body.demanda_reemplazada)


@router.post("/proyectos/{pid}/ejecutar", status_code=202, response_model=None)
def ejecutar(
    pid: int, db: Session = Depends(get_db), current_user: dict = Depends(require_role(ROLES_EDICION))
) -> dict[str, Any]:
    """Encola la auditoría normativa en la cola `auditoria` (409 si ya hay una en curso)."""
    return proyectos.encolar_ejecucion(db, pid, current_user["id"])


@router.get("/proyectos/{pid}/auditorias/{run_id}", response_model=None)
def resultado(
    pid: int,
    run_id: int,
    severidad: str | None = Query(None, pattern="^(incumple|advertencia|informativo)$"),
    escenario: str | None = Query(None),
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_role(ROLES_LECTURA)),
) -> dict[str, Any]:
    """Resultado de una auditoría con sus hallazgos, filtrables por severidad y escenario."""
    return proyectos.resultado(db, pid, run_id, severidad, escenario)


@router.post("/proyectos/{pid}/auditorias/{run_id}/excepcion", response_model=None)
def excepcion_justificada(
    pid: int,
    run_id: int,
    body: ExcepcionIn,
    request: Request,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_role(ROLES_EDICION)),
) -> dict[str, Any]:
    """Excepción justificada del ingeniero firmante sobre un dictamen RECHAZADO solo por usuarios existentes (F24c).

    Exige su contraseña y un perfil profesional que pueda firmar; queda en la bitácora con nombre y matrícula.
    """
    try:
        exc = excepcion.emitir(db, pid, run_id, current_user["id"], body.justificacion, body.mitigacion, body.password)
    except ErrorDeDominio as e:
        bitacora.registrar(
            bitacora.EXCEPCION_JUSTIFICADA,
            request=request,
            usuario=current_user,
            exito=False,
            recurso=f"auditoria:{run_id}",
            detalle={"motivo": e.detalle},
        )
        raise
    bitacora.registrar(
        bitacora.EXCEPCION_JUSTIFICADA,
        request=request,
        usuario=current_user,
        recurso=f"auditoria:{run_id}",
        detalle={k: exc[k] for k in ("nombre", "matricula", "veredicto_automatico", "usuarios_existentes")}
        | {"justificacion": exc["justificacion"][:500], "mitigacion": exc["mitigacion"][:500]},
    )
    return exc


@router.get("/proyectos/{pid}/dictamen.pdf")
def dictamen_pdf(
    pid: int, db: Session = Depends(get_db), current_user: dict = Depends(require_role(ROLES_LECTURA))
) -> Response:
    """Último dictamen del proyecto en PDF, con su SHA-256 y su huella en las cabeceras."""
    d = proyectos.dictamen(db, pid)
    return Response(
        d["contenido"],
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="{d["nombre"]}"',
            "X-Content-SHA256": d["pdf_sha256"],
            "X-Huella-SHA256": d["huella_sha256"],
        },
    )


@router.get("/reglas", response_model=None)
def listar_reglas(
    db: Session = Depends(get_db), current_user: dict = Depends(require_role(ROLES_LECTURA))
) -> dict[str, Any]:
    """Todas las reglas, incluidas las operativas (escenarios y telecontrol, F5)."""
    return {"reglas": list(ServicioNormativo(db).reglas().values())}


@router.put("/reglas/{codigo}", response_model=None)
def actualizar_regla(
    codigo: str,
    body: ReglaIn,
    request: Request,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_role(ROLES_EDICION)),
) -> Any:
    """Ajuste de umbrales; cada cambio sube la versión de la regla y del conjunto (que pierde el aval).

    F24c: un requisito normativo (valores, estado o activación de una regla ``normativa``) solo lo
    cambia el administrador, con el artículo fuente y la justificación; el ingeniero ajusta los
    criterios técnicos.
    """
    try:
        version = proyectos.actualizar_regla(db, codigo, body, current_user["id"], current_user.get("rol_nombre"))
    except ErrorDeDominio as e:
        if e.status == 403:
            bitacora.registrar(
                bitacora.REGLA_NORMATIVA_DENEGADA,
                request=request,
                usuario=current_user,
                exito=False,
                detalle={"codigo": codigo, "motivo": e.detalle},
            )
        raise
    bitacora.registrar(
        bitacora.REGLA_EDITADA,
        request=request,
        usuario=current_user,
        detalle={"codigo": codigo, "version": version, **body.model_dump()},
    )
    return ServicioNormativo(db).reglas()[codigo]


@router.get("/verificar/{huella}", response_model=None)
def verificar(huella: str, db: Session = Depends(get_db)) -> dict[str, Any]:
    """
    Verificación pública del dictamen (destino del QR). Solo confirma
    autenticidad: proyecto, veredicto, fecha y SHA-256 del PDF. Sin datos de la red.
    """
    # F13: pública y sin organización; devuelve solo el documento de esa huella
    with rls.contexto(rls.SISTEMA):
        return proyectos.verificar(db, huella)
