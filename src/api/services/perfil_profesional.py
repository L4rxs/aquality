# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""Perfil profesional del ingeniero que firma (F27).

Un dictamen solo tiene valor técnico y legal si lo firma un ingeniero con
matrícula profesional vigente (Ley 842 de 2003, COPNIA). El ingeniero carga su
perfil (matrícula, certificado de vigencia en PDF y firma manuscrita escaneada)
y un ``admin`` distinto de él lo valida. Solo un perfil **validado y con el
certificado vigente** puede firmar (:func:`exigir_firmante`).

Datos personales (Ley 1581 de 2012):

- **finalidad declarada** (:data:`FINALIDAD`) que el titular acepta al guardar
  el perfil; se guardan la fecha y la versión del texto;
- **acceso por rol**: el titular ve y edita el suyo; un ``admin`` los ve y los
  valida; nadie más. La verificación pública del QR muestra solo lo que el
  documento firmado ya muestra (nombre, profesión y matrícula);
- **nada en los logs**: los mensajes de ``logging`` y el detalle de la bitácora
  llevan identificadores (usuario, perfil), nunca nombre, matrícula ni archivos.

Los archivos van al almacén de objetos (F11) con la clave
``auditoria/perfiles/<usuario_id>/…``, que entra en los respaldos de F7.
"""

from __future__ import annotations

import hashlib
import logging
import re
from datetime import UTC, date, datetime
from typing import Any

from sqlalchemy import text
from sqlalchemy.orm import Session

from api.core.column_lists import columns
from api.core.errores import ErrorDeDominio

logger = logging.getLogger(__name__)

FINALIDAD_VERSION = "2026-12-05"
FINALIDAD = (
    "Autorizo a Aquality y al prestador que opera esta instalación a tratar mi nombre, profesión, número y fecha "
    "de expedición de la matrícula profesional, mi certificado de vigencia y mi firma manuscrita escaneada con "
    "una única finalidad: identificarme como ingeniero responsable de los dictámenes y reportes que firme en la "
    "plataforma, permitir su verificación pública (nombre, profesión y matrícula, mediante el código QR del "
    "documento firmado) y conservar la trazabilidad exigida por la Ley 527 de 1999 y el Decreto 2364 de 2012. "
    "Solo un administrador de la instalación accede al certificado y a la firma para validarlos. Puedo conocer, "
    "actualizar y rectificar mis datos desde esta pantalla (Ley 1581 de 2012). Los documentos ya firmados se "
    "conservan con los datos con que se firmaron."
)
ESTADOS = ("pendiente_validacion", "validado", "rechazado")
DIAS_AVISO_VENCIMIENTO = 30
MAX_CERTIFICADO_BYTES = 5 * 1024 * 1024
MAX_FIRMA_BYTES = 1024 * 1024
_MATRICULA = re.compile(r"^[A-Za-z0-9][A-Za-z0-9 .\-/]{2,39}$")
_FIRMA_MAGIA = {b"\x89PNG\r\n\x1a\n": ("image/png", "png"), b"\xff\xd8\xff": ("image/jpeg", "jpg")}


def _hoy() -> date:
    return datetime.now(UTC).date()


def _sha(datos: bytes) -> str:
    return hashlib.sha256(datos).hexdigest()


def tipo_de_firma(datos: bytes) -> tuple[str, str]:
    """Tipo MIME y extensión de la imagen de la firma (PNG o JPEG); 422 si no es ninguno o no abre."""
    for magia, tipo in _FIRMA_MAGIA.items():
        if datos.startswith(magia):
            try:
                from io import BytesIO

                from PIL import Image

                with Image.open(BytesIO(datos)) as im:
                    im.verify()
            except Exception as exc:
                raise ErrorDeDominio(422, "La imagen de la firma está dañada o no se puede leer") from exc
            return tipo
    raise ErrorDeDominio(422, "La firma escaneada debe ser una imagen PNG o JPEG")


def _guardar(usuario_id: int, nombre: str, datos: bytes) -> str:
    """F11: certificado y firma en el almacén (``auditoria/perfiles/<usuario>/…``); devuelve la referencia."""
    from api.services import documentos

    return documentos.guardar_bytes(f"auditoria/perfiles/{usuario_id}/{nombre}", datos)


def estado_vigencia(perfil: dict[str, Any], hoy: date | None = None) -> dict[str, Any]:
    """Vigencia del certificado: ``vigente`` / ``por_vencer`` (≤ 30 días) / ``vencido`` / ``sin_certificado``."""
    hoy = hoy or _hoy()
    vence = perfil.get("certificado_vence")
    if isinstance(vence, str):
        vence = date.fromisoformat(vence)
    if not vence:
        return {"vigencia": "sin_certificado", "dias_para_vencer": None, "aviso": "Falta el certificado de vigencia."}
    dias = (vence - hoy).days
    if dias < 0:
        return {
            "vigencia": "vencido",
            "dias_para_vencer": dias,
            "aviso": "El certificado de vigencia de la matrícula está vencido: no puede firmar hasta cargar uno nuevo.",
        }
    if dias <= DIAS_AVISO_VENCIMIENTO:
        return {
            "vigencia": "por_vencer",
            "dias_para_vencer": dias,
            "aviso": f"El certificado de vigencia vence en {dias} días: cargue uno nuevo antes de esa fecha.",
        }
    return {"vigencia": "vigente", "dias_para_vencer": dias, "aviso": None}


def puede_firmar(perfil: dict[str, Any] | None, hoy: date | None = None) -> tuple[bool, str | None]:
    """Un perfil firma solo si está validado y su certificado está vigente."""
    if not perfil:
        return False, "No tiene un perfil profesional. Cárguelo en «Perfil profesional»."
    if perfil.get("activo") is False:
        return False, "Su perfil profesional está desactivado por un administrador."
    if perfil["estado"] != "validado":
        return False, "Su perfil profesional no está validado por un administrador."
    if estado_vigencia(perfil, hoy)["vigencia"] in ("vencido", "sin_certificado"):
        return False, "El certificado de vigencia de su matrícula está vencido."
    return True, None


def _fila(db: Session, usuario_id: int) -> dict[str, Any] | None:
    row = (
        db.execute(
            text(f"SELECT {columns('professional_profiles')} FROM professional_profiles WHERE user_id = :u"),
            {"u": usuario_id},
        )
        .mappings()
        .first()
    )
    return dict(row) if row else None


def _publico(p: dict[str, Any]) -> dict[str, Any]:
    """Lo que la API devuelve del perfil: sin rutas de archivo."""
    out = {
        k: (v.isoformat() if isinstance(v, (date, datetime)) else v)
        for k, v in p.items()
        if k not in ("certificado_ruta", "firma_ruta")
    }
    out["tiene_certificado"] = bool(p.get("certificado_ruta"))
    out["tiene_firma"] = bool(p.get("firma_ruta"))
    out.update(estado_vigencia(p))
    ok, motivo = puede_firmar(p)
    out["puede_firmar"], out["motivo_no_firma"] = ok, motivo
    return out


def obtener(db: Session, usuario_id: int) -> dict[str, Any]:
    """Perfil del usuario (o ``{"perfil": None}``), con la finalidad que debe aceptar."""
    p = _fila(db, usuario_id)
    return {
        "perfil": _publico(p) if p else None,
        "finalidad": FINALIDAD,
        "finalidad_version": FINALIDAD_VERSION,
    }


def perfil_firmante(db: Session, usuario_id: int) -> dict[str, Any] | None:
    """Fila completa del perfil (con rutas), para la firma."""
    return _fila(db, usuario_id)


def guardar(
    db: Session,
    usuario_id: int,
    datos: dict[str, Any],
    certificado: bytes | None,
    firma: bytes | None,
) -> dict[str, Any]:
    """Crea o actualiza el perfil del titular. Cualquier cambio lo devuelve a ``pendiente_validacion``.

    ``datos``: nombre_completo, profesion, matricula, matricula_expedida,
    certificado_expedido, certificado_vence, acepto_tratamiento (debe ser True).
    """
    if not datos.get("acepto_tratamiento"):
        raise ErrorDeDominio(422, "Debe aceptar la finalidad y el tratamiento de sus datos (Ley 1581 de 2012)")
    matricula = (datos.get("matricula") or "").strip()
    if not _MATRICULA.match(matricula):
        raise ErrorDeDominio(422, "Número de matrícula profesional inválido")
    hoy = _hoy()
    if datos["matricula_expedida"] > hoy:
        raise ErrorDeDominio(422, "La fecha de expedición de la matrícula no puede ser futura")
    exp, vence = datos.get("certificado_expedido"), datos.get("certificado_vence")
    if exp and exp > hoy:
        raise ErrorDeDominio(422, "La fecha de expedición del certificado no puede ser futura")
    if exp and vence and vence <= exp:
        raise ErrorDeDominio(422, "El vencimiento del certificado debe ser posterior a su expedición")
    previo = _fila(db, usuario_id)
    if certificado is not None:
        if len(certificado) > MAX_CERTIFICADO_BYTES:
            raise ErrorDeDominio(413, "El certificado supera 5 MB")
        if not certificado.startswith(b"%PDF-"):
            raise ErrorDeDominio(422, "El certificado de vigencia debe ser un PDF")
    if firma is not None and len(firma) > MAX_FIRMA_BYTES:
        raise ErrorDeDominio(413, "La firma escaneada supera 1 MB")
    if not previo and (certificado is None or firma is None):
        raise ErrorDeDominio(422, "Cargue el certificado de vigencia (PDF) y la firma escaneada (PNG o JPEG)")
    if certificado is not None and not (exp and vence):
        raise ErrorDeDominio(422, "Indique la fecha de expedición y de vencimiento del certificado")

    valores: dict[str, Any] = {
        "u": usuario_id,
        "nombre": datos["nombre_completo"].strip(),
        "profesion": datos["profesion"].strip(),
        "matricula": matricula,
        "m_exp": datos["matricula_expedida"],
        "c_exp": exp or (previo or {}).get("certificado_expedido"),
        "c_vence": vence or (previo or {}).get("certificado_vence"),
        "fv": FINALIDAD_VERSION,
        "c_ruta": (previo or {}).get("certificado_ruta"),
        "c_sha": (previo or {}).get("certificado_sha256"),
        "f_ruta": (previo or {}).get("firma_ruta"),
        "f_sha": (previo or {}).get("firma_sha256"),
        "f_tipo": (previo or {}).get("firma_tipo"),
    }
    if certificado is not None:
        valores["c_sha"] = _sha(certificado)
        valores["c_ruta"] = _guardar(usuario_id, f"certificado_{valores['c_sha'][:12]}.pdf", certificado)
    if firma is not None:
        tipo, ext = tipo_de_firma(firma)
        valores["f_sha"], valores["f_tipo"] = _sha(firma), tipo
        valores["f_ruta"] = _guardar(usuario_id, f"firma_{valores['f_sha'][:12]}.{ext}", firma)
    otro = db.execute(
        text("SELECT 1 FROM professional_profiles WHERE upper(license_number) = upper(:m) AND user_id <> :u"),
        {"m": matricula, "u": usuario_id},
    ).first()
    if otro:
        raise ErrorDeDominio(409, "Esa matrícula ya está registrada en otro perfil")
    db.execute(
        text("""
            INSERT INTO professional_profiles (
                user_id, full_name, profession, license_number, license_issued_on,
                certificate_path, certificate_sha256, certificate_issued_on, certificate_expires_on,
                signature_path, signature_sha256, signature_type, consented_at, purpose_version, status)
            VALUES (:u, :nombre, :profesion, :matricula, :m_exp, :c_ruta, :c_sha, :c_exp, :c_vence,
                    :f_ruta, :f_sha, :f_tipo, NOW(), :fv, 'pendiente_validacion')
            ON CONFLICT (user_id) DO UPDATE SET
                full_name = EXCLUDED.full_name, profession = EXCLUDED.profession,
                license_number = EXCLUDED.license_number, license_issued_on = EXCLUDED.license_issued_on,
                certificate_path = EXCLUDED.certificate_path, certificate_sha256 = EXCLUDED.certificate_sha256,
                certificate_issued_on = EXCLUDED.certificate_issued_on, certificate_expires_on = EXCLUDED.certificate_expires_on,
                signature_path = EXCLUDED.signature_path, signature_sha256 = EXCLUDED.signature_sha256,
                signature_type = EXCLUDED.signature_type, consented_at = NOW(),
                purpose_version = EXCLUDED.purpose_version, status = 'pendiente_validacion',
                validated_by = NULL, validated_at = NULL, rejection_reason = NULL, updated_at = NOW()
        """),
        valores,
    )
    db.commit()
    p = _fila(db, usuario_id)
    assert p is not None
    logger.info("Perfil profesional %s guardado (usuario %s): pendiente de validación", p["id"], usuario_id)
    return _publico(p)


def listar(db: Session) -> dict[str, Any]:
    """Todos los perfiles, para el admin: los pendientes primero."""
    filas = (
        db.execute(
            text(f"""
            SELECT {columns("professional_profiles", "p")}, u.username FROM professional_profiles p JOIN users u ON u.id = p.user_id
            ORDER BY (p.status = 'pendiente_validacion') DESC, p.updated_at DESC
        """)
        )
        .mappings()
        .all()
    )
    return {"perfiles": [_publico(dict(f)) for f in filas]}


def por_id(db: Session, perfil_id: int) -> dict[str, Any]:
    row = (
        db.execute(
            text(f"SELECT {columns('professional_profiles')} FROM professional_profiles WHERE id = :i"),
            {"i": perfil_id},
        )
        .mappings()
        .first()
    )
    if not row:
        raise ErrorDeDominio(404, "Perfil profesional no encontrado")
    return dict(row)


def validar(db: Session, perfil_id: int, admin_id: int, aprobar: bool, motivo: str | None) -> dict[str, Any]:
    """Un admin distinto del titular valida o rechaza el perfil (409 si no está pendiente)."""
    p = por_id(db, perfil_id)
    if p["usuario_id"] == admin_id:
        raise ErrorDeDominio(403, "Nadie puede validar su propio perfil profesional")
    if p["estado"] != "pendiente_validacion":
        raise ErrorDeDominio(409, "El perfil no está pendiente de validación")
    if aprobar:
        if not (p["certificado_ruta"] and p["firma_ruta"] and p["certificado_vence"]):
            raise ErrorDeDominio(422, "El perfil no tiene certificado de vigencia y firma")
        if estado_vigencia(p)["vigencia"] == "vencido":
            raise ErrorDeDominio(422, "El certificado de vigencia está vencido: no se puede validar")
    elif not (motivo or "").strip():
        raise ErrorDeDominio(422, "Indique el motivo del rechazo")
    db.execute(
        text("""
            UPDATE professional_profiles SET status = :e, validated_by = :a, validated_at = NOW(),
                   rejection_reason = :m, updated_at = NOW()
            WHERE id = :i
        """),
        {
            "e": "validado" if aprobar else "rechazado",
            "a": admin_id if aprobar else None,
            "m": None if aprobar else motivo,
            "i": perfil_id,
        },
    )
    db.commit()
    logger.info("Perfil profesional %s %s por el admin %s", perfil_id, "validado" if aprobar else "rechazado", admin_id)
    return _publico(por_id(db, perfil_id))


def cambiar_activo(db: Session, perfil_id: int, admin_id: int, activo: bool, motivo: str | None) -> dict[str, Any]:
    """F27b (D-F11-13): un admin desactiva (con motivo) o reactiva un perfil profesional.

    Desactivado, no firma ni avala dictámenes nuevos; sus documentos firmados y
    la bitácora se conservan. 409 si ya estaba en ese estado.
    """
    p = por_id(db, perfil_id)
    if bool(p.get("activo", True)) == activo:
        raise ErrorDeDominio(409, f"El perfil ya está {'activo' if activo else 'desactivado'}")
    if not activo and len((motivo or "").strip()) < 5:
        raise ErrorDeDominio(422, "Indique el motivo de la desactivación (al menos 5 caracteres)")
    db.execute(
        text("""
            UPDATE professional_profiles SET is_active = :act,
                   deactivated_at = CASE WHEN :act THEN NULL ELSE NOW() END,
                   deactivated_by = CASE WHEN :act THEN NULL ELSE CAST(:a AS INTEGER) END,
                   deactivation_reason = CASE WHEN :act THEN NULL ELSE CAST(:m AS TEXT) END,
                   updated_at = NOW()
            WHERE id = :i
        """),
        {"act": activo, "a": admin_id, "m": (motivo or "").strip() or None, "i": perfil_id},
    )
    db.commit()
    logger.info(
        "Perfil profesional %s %s por el admin %s", perfil_id, "reactivado" if activo else "desactivado", admin_id
    )
    return _publico(por_id(db, perfil_id))


def archivo(db: Session, perfil_id: int, cual: str, usuario_id: int, es_admin: bool) -> tuple[bytes, str, str]:
    """Contenido, tipo y nombre de descarga del certificado o la firma: solo el titular o un admin."""
    from api.services import documentos

    p = por_id(db, perfil_id)
    if not es_admin and p["usuario_id"] != usuario_id:
        raise ErrorDeDominio(403, "Solo el titular o un administrador pueden ver estos archivos")
    if cual == "certificado":
        ruta, tipo, nombre = p["certificado_ruta"], "application/pdf", f"certificado_perfil_{perfil_id}.pdf"
        sha = p["certificado_sha256"]
    else:
        ruta, tipo = p["firma_ruta"], p["firma_tipo"] or "image/png"
        nombre, sha = f"firma_perfil_{perfil_id}.{'png' if tipo == 'image/png' else 'jpg'}", p["firma_sha256"]
    try:
        contenido = documentos.leer(ruta) if ruta else None
    except documentos.DocumentoNoEncontrado:
        contenido = None
    if contenido is None:
        raise ErrorDeDominio(404, "El archivo no está disponible")
    if _sha(contenido) != sha:
        raise ErrorDeDominio(409, "El archivo no coincide con su SHA-256 registrado")
    return contenido, tipo, nombre


def por_vencer(db: Session, hoy: date | None = None) -> list[dict[str, Any]]:
    """Perfiles validados cuyo certificado vence en ≤ 30 días o ya venció (aviso del admin)."""
    filas = (
        db.execute(
            text(
                f"SELECT {columns('professional_profiles')} FROM professional_profiles WHERE status = 'validado' AND is_active ORDER BY certificate_expires_on"
            )
        )
        .mappings()
        .all()
    )
    return [
        {"perfil_id": f["id"], "usuario_id": f["usuario_id"], **estado_vigencia(dict(f), hoy)}
        for f in filas
        if estado_vigencia(dict(f), hoy)["vigencia"] in ("por_vencer", "vencido")
    ]
