"""Ayudas de las pruebas de F27 (perfil profesional y firma): usuarios y datos claramente ficticios."""

from __future__ import annotations

import os
import secrets
from datetime import date, timedelta
from io import BytesIO

from sqlalchemy import text

from api.core.database import SessionLocal
from api.core.security import hash_password
from tests.auth_util import token_para

# Ninguna credencial en el repositorio: claves aleatorias por proceso de pruebas (o las de
# F27_CLAVE_ING / F27_CLAVE_ADMIN si se definen) para usuarios locales efímeros de prueba.
CLAVE_ING = os.environ.get("F27_CLAVE_ING") or f"Ing-{secrets.token_urlsafe(18)}"
CLAVE_ADMIN = os.environ.get("F27_CLAVE_ADMIN") or f"Adm-{secrets.token_urlsafe(18)}"


def crear_usuario(username: str, rol: str, clave: str) -> int:
    with SessionLocal() as db:
        rol_id = db.execute(text("SELECT id FROM roles WHERE nombre = :r"), {"r": rol}).scalar()
        uid = db.execute(
            text("""
            INSERT INTO usuarios (rol_id, username, email, nombre_completo, hashed_password, activo)
            VALUES (:r, :u, :e, :n, :h, TRUE)
            ON CONFLICT (username) DO UPDATE SET hashed_password = EXCLUDED.hashed_password, activo = TRUE,
                rol_id = EXCLUDED.rol_id
            RETURNING id
        """),
            {"r": rol_id, "u": username, "e": f"{username}@prueba.invalid", "n": username, "h": hash_password(clave)},
        ).scalar_one()
        db.commit()
    return int(uid)


def borrar_perfil(usuario_id: int) -> None:
    with SessionLocal() as db:
        db.execute(text("DELETE FROM perfiles_profesionales WHERE usuario_id = :u"), {"u": usuario_id})
        db.commit()


def png_firma() -> bytes:
    from PIL import Image, ImageDraw

    im = Image.new("RGB", (240, 80), "white")
    ImageDraw.Draw(im).line([(10, 60), (80, 20), (150, 60), (230, 15)], fill="black", width=3)
    buf = BytesIO()
    im.save(buf, format="PNG")
    return buf.getvalue()


PDF_CERTIFICADO = b"%PDF-1.4\n% certificado de vigencia FICTICIO para pruebas\n%%EOF\n"


def datos_perfil(matricula: str = "PRUEBA-00001-FICT", vence_en_dias: int = 180) -> dict[str, str]:
    hoy = date.today()
    return {
        "nombre_completo": "Ingeniera Ficticia de Pruebas",
        "profesion": "Ingeniera civil (dato de prueba)",
        "matricula": matricula,
        "matricula_expedida": (hoy - timedelta(days=3650)).isoformat(),
        "certificado_expedido": (hoy - timedelta(days=10)).isoformat(),
        "certificado_vence": (hoy + timedelta(days=vence_en_dias)).isoformat(),
        "acepto_tratamiento": "true",
    }


def archivos_perfil() -> dict:
    return {
        "certificado": ("certificado.pdf", PDF_CERTIFICADO, "application/pdf"),
        "firma": ("firma.png", png_firma(), "image/png"),
    }


def auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def token(username: str) -> str:
    return token_para(username)


def texto_pdf(contenido: bytes) -> str:
    """Texto de un PDF de ReportLab (flujos Flate y operadores Tj), sin dependencias nuevas."""
    import base64
    import re
    import zlib

    partes: list[str] = []
    for m in re.finditer(rb"stream\r?\n(.*?)\s*endstream", contenido, re.S):
        datos = m.group(1).strip()
        if datos.endswith(b"~>"):  # ReportLab: /ASCII85Decode + /FlateDecode
            try:
                datos = base64.a85decode(datos[:-2], adobe=False)
            except ValueError:
                continue
        try:
            datos = zlib.decompress(datos)
        except zlib.error:
            pass
        for t in re.finditer(rb"\(((?:\\.|[^\\)])*)\)\s*Tj", datos, re.S):
            crudo = t.group(1)
            crudo = re.sub(rb"\\([0-7]{1,3})", lambda x: bytes([int(x.group(1), 8)]), crudo)
            crudo = re.sub(rb"\\(.)", rb"\1", crudo)
            partes.append(crudo.decode("cp1252", errors="replace"))
    return " ".join(" ".join(partes).split())
