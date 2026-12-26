# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""Firma electrónica de dictámenes y reportes (F27; Ley 527 de 1999 y Decreto 2364 de 2012).

Flujo:

1. Al generarse, el dictamen de auditoría o el reporte regulatorio queda en
   ``signed_documents`` como **pendiente de firma** (:func:`registrar_pendiente`),
   con su PDF base y los datos para volver a dibujarlo.
2. El ingeniero lo revisa, **acepta la declaración de responsabilidad**, **vuelve
   a escribir su contraseña** y firma (:func:`firmar`). Solo firma un perfil
   profesional validado y con el certificado vigente.
3. La **huella SHA-256 de la firma** cubre el contenido del documento, los datos
   del firmante (nombre, profesión, matrícula), la declaración, la versión del
   conjunto de reglas y su aval, y la fecha de la firma. El PDF firmado lleva
   el bloque de firma y un QR a la verificación pública.
4. Un documento firmado es **inmutable** (disparador en la base): corregirlo
   exige **anularlo con motivo y reemplazarlo** (:func:`anular_y_reemplazar`).

Firmar, fallar la reautenticación, anular e intentar modificar quedan en la
bitácora (la escribe el router). Ningún mensaje de ``logging`` lleva nombre,
matrícula ni contraseña.

La firma es **electrónica** (``firma_tipo = 'electronica'``). La firma digital
PAdES con un certificado de una entidad acreditada por ONAC entra por
:mod:`api.services.firma_digital` sin cambiar este flujo.
"""

from __future__ import annotations

import hashlib
import json
import logging
import os
import tempfile
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session

from api.core.column_lists import columns
from api.core.errores import ErrorDeDominio
from api.core.security import verify_password
from api.services import documentos, perfil_profesional
from api.services.firma_pdf import TEXTO_RESPONSABILIDAD, texto_responsabilidad

logger = logging.getLogger(__name__)

TIPOS = ("dictamen_auditoria", "reporte_regulatorio")
DECLARACION = (
    "Declaro que revisé este documento, sus datos de entrada, los escenarios y los resultados, y que asumo la "
    "responsabilidad técnica de su contenido. " + TEXTO_RESPONSABILIDAD
)
# F27b: el reporte regulatorio firmado dice "reporte", no "dictamen". La declaración de los
# dictámenes no cambia (los ya firmados guardan la suya y su huella sigue igual).
DECLARACION_REPORTE = (
    "Declaro que revisé este documento, sus datos de entrada, los escenarios y los resultados, y que asumo la "
    "responsabilidad técnica de su contenido. " + texto_responsabilidad("reporte")
)


def declaracion(tipo: str) -> str:
    """Declaración de responsabilidad que acepta quien firma un documento de ese tipo."""
    return DECLARACION_REPORTE if tipo == "reporte_regulatorio" else DECLARACION


MAX_FALLOS_REAUTENTICACION = 5
VENTANA_FALLOS_S = 15 * 60


# F11: los PDF van al almacén de objetos; los firmados con bloqueo de objeto (inmutables
# también en el almacenamiento, no solo en la base).
PREFIJO_FIRMADOS = "auditoria/firmados"


def _sha_archivo(ref: str) -> str | None:
    """SHA-256 de una referencia del almacén o de una ruta anterior a F11 (None si no existe)."""
    return documentos.sha256(ref)


def id_visible(db: Session, tipo: str, referencia_id: int) -> str:
    """Identificador no secuencial del dictamen (``AUD-…``) o del reporte (``REP-…``) (F11)."""
    tabla = "audit_runs" if tipo == "dictamen_auditoria" else "generated_reports"
    v = db.execute(text(f"SELECT public_id FROM {tabla} WHERE id = :i"), {"i": referencia_id}).scalar()  # noqa: S608
    return str(v) if v else str(referencia_id)


def _canon(datos: Any) -> str:
    return json.dumps(datos, sort_keys=True, ensure_ascii=False, separators=(",", ":"), default=str)


def version_reglas(reglas: list[dict[str, Any]]) -> str:
    """Versión del conjunto de reglas: huella corta de cada regla (código, versión, valores y estado).

    Cambiar cualquier regla cambia la versión, y con ella se pierde el aval.
    """
    claves = ("codigo", "version", "valor_min", "valor_max", "estado_confirmacion", "activo", "tipo_fuente")
    filas = sorted(
        ([str(r.get(k)) if r.get(k) is not None else None for k in claves] for r in reglas), key=lambda f: f[0] or ""
    )
    return "R-" + hashlib.sha256(_canon(filas).encode()).hexdigest()[:12]


def huella_firma(doc: dict[str, Any], firmante: dict[str, Any], aval: dict[str, Any], firmado_en: datetime) -> str:
    """SHA-256 de lo firmado: contenido del documento + firmante + declaración + reglas y aval + fecha."""
    return hashlib.sha256(
        _canon(
            {
                "tipo": doc["tipo"],
                "referencia_id": doc["referencia_id"],
                "huella_contenido": doc["huella_contenido"],
                "pdf_base_sha256": doc["pdf_base_sha256"],
                "reglas_version": doc.get("reglas_version"),
                "aval": aval,
                "firmante": firmante,
                "declaracion": declaracion(doc["tipo"]),
                "firmado_en": firmado_en.isoformat(),
            }
        ).encode()
    ).hexdigest()


def url_verificacion(huella: str) -> str:
    base = os.getenv("PUBLIC_API_URL", "http://localhost:8000").rstrip("/")
    return f"{base}/api/v1/auditoria/verificar/{huella}"


# ─────────────────────────────── aval (F27, bloque 4) ──────────────────────


def estado_aval(db: Session, reglas_version: str | None) -> dict[str, Any]:
    """Aval vigente del conjunto de reglas de esa versión (``{"avalado": False}`` si no lo tiene)."""
    if not reglas_version:
        return {"avalado": False}
    from api.services import aval_reglas

    return aval_reglas.aval_de_version(db, reglas_version)


# ─────────────────────────────── registro ─────────────────────────────────


def registrar_pendiente(
    db: Session,
    *,
    tipo: str,
    referencia_id: int,
    titulo: str,
    huella_contenido: str,
    datos_render: dict[str, Any],
    pdf_base_ruta: str,
    reglas_version: str | None = None,
    reemplaza_a: int | None = None,
) -> int:
    """Deja el documento recién generado pendiente de firma (no confirma la transacción)."""
    if tipo not in TIPOS:
        raise ValueError(f"Tipo de documento firmable desconocido: {tipo}")
    return int(
        db.execute(
            text("""
                INSERT INTO signed_documents (type, reference_id, title, content_hash, render_data,
                                                 base_pdf_path, base_pdf_sha256, rules_version, replaces_id)
                VALUES (:t, :r, :ti, :h, CAST(:d AS jsonb), :p, :ps, :v, :ra)
                RETURNING id
            """),
            {
                "t": tipo,
                "r": referencia_id,
                "ti": titulo[:300],
                "h": huella_contenido,
                "d": json.dumps(datos_render, default=str),
                "p": pdf_base_ruta,
                "ps": _sha_archivo(pdf_base_ruta),
                "v": reglas_version,
                "ra": reemplaza_a,
            },
        ).scalar_one()
    )


# ─────────────────────────────── lectura ──────────────────────────────────

_COLUMNAS_PUBLICAS = (
    "id, type AS tipo, reference_id AS referencia_id, title AS titulo, status AS estado, "
    "content_hash AS huella_contenido, rules_version AS reglas_version, signer AS firmante, "
    "rule_endorsement AS aval_reglas, signature_type AS firma_tipo, signature_hash AS huella_firma, "
    "signed_pdf_sha256 AS pdf_firmado_sha256, base_pdf_sha256 AS pdf_base_sha256, signed_at AS firmado_en, "
    "voided_at AS anulado_en, void_reason AS motivo_anulacion, replaces_id AS reemplaza_a, "
    "replaced_by_id AS reemplazado_por, created_at AS creado_en, signer_id AS firmante_id, "
    "statement AS declaracion"
)
# F27b: /firma muestra el identificador visible (AUD-…, REP-…), no el número secuencial
_ID_VISIBLE = (
    "CASE type WHEN 'dictamen_auditoria' "
    "THEN (SELECT ar.public_id FROM audit_runs ar WHERE ar.id = reference_id) "
    "ELSE (SELECT rg.public_id FROM generated_reports rg WHERE rg.id = reference_id) END AS id_visible"
)


def _publico(f: dict[str, Any]) -> dict[str, Any]:
    out: dict[str, Any] = {k: (v.isoformat() if isinstance(v, datetime) else v) for k, v in f.items()}
    firmante: dict[str, Any] | None = f.get("firmante")
    if firmante:
        out["firmante"] = {k: firmante[k] for k in ("nombre", "profesion", "matricula")}
    return out


def listar(db: Session, estado: str | None = None, tipo: str | None = None, limite: int = 100) -> dict[str, Any]:
    """Documentos firmables, los más recientes primero (sin rutas ni datos de dibujo)."""
    filas = (
        db.execute(
            text(f"""
            SELECT {_COLUMNAS_PUBLICAS}, {_ID_VISIBLE} FROM signed_documents
            WHERE (CAST(:e AS text) IS NULL OR status = :e) AND (CAST(:t AS text) IS NULL OR type = :t)
            ORDER BY created_at DESC, id DESC LIMIT :l
        """),
            {"e": estado, "t": tipo, "l": limite},
        )
        .mappings()
        .all()
    )
    return {
        "documentos": [_publico(dict(f)) for f in filas],
        "declaracion": DECLARACION,
        "declaraciones": {t: declaracion(t) for t in TIPOS},
    }


def _fila(db: Session, doc_id: int, bloquear: bool = False) -> dict[str, Any]:
    row = (
        db.execute(
            text(
                f"SELECT {columns('signed_documents')} FROM signed_documents WHERE id = :i{' FOR UPDATE' if bloquear else ''}"
            ),
            {"i": doc_id},
        )
        .mappings()
        .first()
    )
    if not row:
        raise ErrorDeDominio(404, "Documento no encontrado")
    return dict(row)


def detalle(db: Session, doc_id: int) -> dict[str, Any]:
    f = _fila(db, doc_id)
    out = _publico({k: f[k] for k in (c.split(" AS ")[-1] for c in _COLUMNAS_PUBLICAS.split(", "))})
    out["id_visible"] = id_visible(db, f["tipo"], f["referencia_id"])
    return out


def de_referencia(db: Session, tipo: str, referencia_id: int) -> dict[str, Any] | None:
    """El documento vigente (el último, no anulado) de un dictamen o reporte."""
    row = (
        db.execute(
            text(f"""
            SELECT {_COLUMNAS_PUBLICAS}, base_pdf_path AS pdf_base_ruta, signed_pdf_path AS pdf_firmado_ruta FROM signed_documents
            WHERE type = :t AND reference_id = :r AND status <> 'anulado' ORDER BY id DESC LIMIT 1
        """),
            {"t": tipo, "r": referencia_id},
        )
        .mappings()
        .first()
    )
    return dict(row) if row else None


def pdf(db: Session, doc_id: int) -> tuple[bytes, str, str]:
    """Contenido, SHA-256 y nombre del PDF vigente del documento (el firmado si lo hay); 409 si cambió."""
    f = _fila(db, doc_id)
    ref, sha = (
        (f["pdf_firmado_ruta"], f["pdf_firmado_sha256"])
        if f["estado"] in ("firmado", "anulado")
        else (f["pdf_base_ruta"], f["pdf_base_sha256"])
    )
    try:
        contenido = documentos.leer(ref) if ref else None
    except documentos.DocumentoNoEncontrado:
        contenido = None
    if contenido is None:
        raise ErrorDeDominio(404, "El PDF del documento no está disponible")
    if documentos.sha256_bytes(contenido) != sha:
        logger.error("Documento %s: el PDF no coincide con su SHA-256 registrado", doc_id)
        raise ErrorDeDominio(409, "El PDF no coincide con su SHA-256 registrado: el archivo fue alterado")
    sufijo = {"firmado": "firmado", "anulado": "ANULADO"}.get(f["estado"], "pendiente_firma")
    return contenido, sha, f"{f['tipo']}_{id_visible(db, f['tipo'], f['referencia_id'])}_doc{doc_id}_{sufijo}.pdf"


# ─────────────────────────────── firma ────────────────────────────────────


def _clave_fallos(usuario_id: int) -> str:
    return f"aq:firma:fallos:{usuario_id}"


def reautenticar(db: Session, usuario_id: int, password: str) -> None:
    """Vuelve a comprobar la contraseña del firmante; 403 si no coincide y 429 tras 5 fallos en 15 min.

    403 y no 401: la sesión sigue válida; un 401 haría que el cliente la diera por vencida.
    """
    from api.core.sesiones import cliente_redis

    cli = cliente_redis()
    clave = _clave_fallos(usuario_id)
    if int(cli.get(clave) or 0) >= MAX_FALLOS_REAUTENTICACION:
        raise ErrorDeDominio(429, "Demasiados intentos de firma con contraseña incorrecta: espere 15 minutos")
    h = db.execute(text("SELECT hashed_password FROM users WHERE id = :u"), {"u": usuario_id}).scalar()
    if not h or not verify_password(password, h):
        n = cli.incr(clave)
        if n == 1:
            cli.expire(clave, VENTANA_FALLOS_S)
        raise ErrorDeDominio(403, "Contraseña incorrecta: no se registró la firma")
    cli.delete(clave)


def _render(doc: dict[str, Any], ruta: str, firma: dict[str, Any] | None, aval: dict[str, Any]) -> None:
    datos = doc["datos_render"]
    if doc["tipo"] == "dictamen_auditoria":
        from api.services.auditoria import dictamen

        dictamen.generar_pdf(ruta, {**datos, "firma": firma, "aval": aval, "reglas_version": doc["reglas_version"]})
    else:
        from api.tasks.report_tasks import _construir_pdf

        _construir_pdf(
            Path(ruta), datos["red"], datos["ind"], datetime.fromisoformat(datos["generado"]), firma, None, None
        )


def firmar(db: Session, doc_id: int, usuario_id: int, password: str, acepta_declaracion: bool) -> dict[str, Any]:
    """Firma un documento pendiente. 409 si ya está firmado o anulado (es inmutable)."""
    if not acepta_declaracion:
        raise ErrorDeDominio(422, "Debe aceptar la declaración de responsabilidad para firmar")
    doc = _fila(db, doc_id, bloquear=True)
    if doc["estado"] != "pendiente_firma":
        raise ErrorDeDominio(
            409,
            f"El documento está {doc['estado']}: un documento firmado es inmutable; solo se puede anular y reemplazar",
        )
    reautenticar(db, usuario_id, password)
    perfil = perfil_profesional.perfil_firmante(db, usuario_id)
    ok, motivo = perfil_profesional.puede_firmar(perfil)
    if not ok or perfil is None:
        raise ErrorDeDominio(403, motivo or "No puede firmar")
    if not perfil["firma_ruta"] or _sha_archivo(perfil["firma_ruta"]) != perfil["firma_sha256"]:
        raise ErrorDeDominio(409, "La firma escaneada del perfil no está disponible o fue alterada")
    if _sha_archivo(doc["pdf_base_ruta"]) != doc["pdf_base_sha256"]:
        raise ErrorDeDominio(409, "El PDF pendiente de firma fue alterado: no se firma")
    from api.services import firma_digital

    firma_digital.proveedor_configurado()  # 503 antes de dibujar si PAdES está pedida sin proveedor

    firmado_en = datetime.now(UTC)
    firmante = {
        "usuario_id": usuario_id,
        "perfil_id": perfil["id"],
        "nombre": perfil["nombre_completo"],
        "profesion": perfil["profesion"],
        "matricula": perfil["matricula"],
        "certificado_vence": perfil["certificado_vence"].isoformat(),
    }
    aval = estado_aval(db, doc["reglas_version"])
    hu = huella_firma(doc, firmante, aval, firmado_en)
    nombre = f"{doc['tipo']}_{id_visible(db, doc['tipo'], doc['referencia_id'])}_doc{doc_id}_{hu[:12]}.pdf"
    trabajo = tempfile.mkdtemp(prefix="aq_firma_")
    ruta = os.path.join(trabajo, nombre)
    _render(
        doc,
        ruta,
        {
            **firmante,
            "firma_ruta": str(documentos.ruta_local(perfil["firma_ruta"], perfil["firma_sha256"])),
            "firmado_en": firmado_en,
            "huella_firma": hu,
            "url_verificacion": url_verificacion(hu),
            "declaracion": declaracion(doc["tipo"]),
        },
        aval,
    )
    firma_tipo = firma_digital.aplicar(ruta, firmante)
    contenido = Path(ruta).read_bytes()
    sha = documentos.sha256_bytes(contenido)
    # Inmutable en el almacén (bloqueo de objeto) antes de quedar firmado en la base
    ref = documentos.guardar_bytes(
        f"{PREFIJO_FIRMADOS}/{nombre}", contenido, inmutable=True, tipo_contenido="application/pdf"
    )
    Path(ruta).unlink(missing_ok=True)
    os.rmdir(trabajo)
    db.execute(
        text("""
            UPDATE signed_documents SET status = 'firmado', signer_id = :u, profile_id = :p,
                signer = CAST(:f AS jsonb), statement = :d, rule_endorsement = CAST(:a AS jsonb), signature_type = :ft,
                signature_hash = :h, signed_pdf_path = :r, signed_pdf_sha256 = :s, signed_at = :en
            WHERE id = :i
        """),
        {
            "u": usuario_id,
            "p": perfil["id"],
            "f": _canon(firmante),
            "d": declaracion(doc["tipo"]),
            "a": _canon(aval),
            "ft": firma_tipo,
            "h": hu,
            "r": ref,
            "s": sha,
            "en": firmado_en,
            "i": doc_id,
        },
    )
    db.commit()
    logger.info("Documento %s (%s) firmado por el usuario %s", doc_id, doc["tipo"], usuario_id)
    return detalle(db, doc_id)


def modificar_titulo(db: Session, doc_id: int, titulo: str) -> dict[str, Any]:
    """Cambia el título de un documento pendiente. Uno firmado o anulado lo rechaza la base (409)."""
    _fila(db, doc_id)
    try:
        db.execute(text("UPDATE signed_documents SET title = :t WHERE id = :i"), {"t": titulo[:300], "i": doc_id})
        db.commit()
    except DBAPIError as exc:
        db.rollback()
        if "documento_firmado_inmutable" in str(exc.orig):
            raise ErrorDeDominio(
                409, "Un documento firmado es inmutable: no se puede modificar, solo anular y reemplazar"
            ) from exc
        raise
    return detalle(db, doc_id)


def anular_y_reemplazar(db: Session, doc_id: int, usuario_id: int, es_admin: bool, motivo: str) -> dict[str, Any]:
    """Anula un documento firmado con su motivo y emite uno nuevo pendiente de firma que lo reemplaza.

    Lo puede hacer quien lo firmó o un admin. El reemplazo arranca con el mismo
    contenido; el ingeniero lo firma de nuevo (o se vuelve a correr la auditoría
    o el reporte, que dejan su propio documento pendiente).
    """
    motivo = (motivo or "").strip()
    if len(motivo) < 5:
        raise ErrorDeDominio(422, "Escriba el motivo de la anulación (al menos 5 caracteres)")
    doc = _fila(db, doc_id, bloquear=True)
    if doc["estado"] != "firmado":
        raise ErrorDeDominio(409, f"Solo se anula un documento firmado (este está {doc['estado']})")
    if not es_admin and doc["firmante_id"] != usuario_id:
        raise ErrorDeDominio(403, "Solo quien firmó el documento o un administrador pueden anularlo")
    copia = documentos.guardar_bytes(
        f"{PREFIJO_FIRMADOS}/{doc['tipo']}_{id_visible(db, doc['tipo'], doc['referencia_id'])}"
        f"_reemplazo_de_{doc_id}_base.pdf",
        documentos.leer(doc["pdf_base_ruta"]),
        tipo_contenido="application/pdf",
    )
    nuevo = registrar_pendiente(
        db,
        tipo=doc["tipo"],
        referencia_id=doc["referencia_id"],
        titulo=doc["titulo"],
        huella_contenido=doc["huella_contenido"],
        datos_render=doc["datos_render"],
        pdf_base_ruta=copia,
        reglas_version=doc["reglas_version"],
        reemplaza_a=doc_id,
    )
    db.execute(
        text("""
            UPDATE signed_documents SET status = 'anulado', voided_by = :u, voided_at = NOW(),
                void_reason = :m, replaced_by_id = :n
            WHERE id = :i
        """),
        {"u": usuario_id, "m": motivo[:1000], "n": nuevo, "i": doc_id},
    )
    db.commit()
    logger.info("Documento %s anulado por el usuario %s; lo reemplaza el %s", doc_id, usuario_id, nuevo)
    return {"anulado": detalle(db, doc_id), "reemplazo": detalle(db, nuevo)}


def verificar(db: Session, huella: str) -> dict[str, Any] | None:
    """Verificación pública de un documento firmado por su huella de firma (None si no es una)."""
    row = (
        db.execute(
            text(f"SELECT {columns('signed_documents')} FROM signed_documents WHERE signature_hash = :h"), {"h": huella}
        )
        .mappings()
        .first()
    )
    if not row:
        return None
    f = dict(row)
    reemplazo = None
    if f["reemplazado_por"]:
        reemplazo = db.execute(
            text("SELECT status AS estado, signature_hash AS huella_firma FROM signed_documents WHERE id = :i"),
            {"i": f["reemplazado_por"]},
        ).first()
    return {
        "valido": f["estado"] == "firmado",
        "documento": f["tipo"],
        "titulo": f["titulo"],
        "estado": f["estado"],
        "firmado_en": f["firmado_en"].isoformat(),
        "firma_tipo": f["firma_tipo"],
        "firmante": {k: f["firmante"][k] for k in ("nombre", "profesion", "matricula")},
        "reglas_version": f["reglas_version"],
        "reglas_avaladas": bool((f["aval_reglas"] or {}).get("avalado")),
        "pdf_sha256": f["pdf_firmado_sha256"],
        "huella_firma": f["huella_firma"],
        "huella_contenido": f["huella_contenido"],
        "anulado_en": f["anulado_en"].isoformat() if f["anulado_en"] else None,
        "motivo_anulacion": f["motivo_anulacion"],
        "reemplazado_por": ({"estado": reemplazo[0], "huella_firma": reemplazo[1]} if reemplazo else None),
    }
