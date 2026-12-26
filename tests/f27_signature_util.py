"""Helpers of the F27 tests (professional profile and signature): clearly fictitious users and data."""

from __future__ import annotations

import os
import secrets
from datetime import date, timedelta
from io import BytesIO

from sqlalchemy import text

from api.core.database import SessionLocal
from api.core.security import hash_password
from tests.auth_util import token_for

# No credential in the repository: random keys per test process (or those of F27_CLAVE_ING / F27_CLAVE_ADMIN if set)
# for short-lived local test users.
ENG_PASSWORD = os.environ.get("F27_CLAVE_ING") or f"Ing-{secrets.token_urlsafe(18)}"
ADMIN_PASSWORD = os.environ.get("F27_CLAVE_ADMIN") or f"Adm-{secrets.token_urlsafe(18)}"


def create_user(username: str, role: str, key: str) -> int:
    with SessionLocal() as db:
        role_id = db.execute(text("SELECT id FROM roles WHERE name = :r"), {"r": role}).scalar()
        uid = db.execute(
            text("""
            INSERT INTO users (role_id, username, email, full_name, hashed_password, is_active)
            VALUES (:r, :u, :e, :n, :h, TRUE)
            ON CONFLICT (username) DO UPDATE SET hashed_password = EXCLUDED.hashed_password, is_active = TRUE,
                role_id = EXCLUDED.role_id
            RETURNING id
        """),
            {"r": role_id, "u": username, "e": f"{username}@prueba.invalid", "n": username, "h": hash_password(key)},
        ).scalar_one()
        db.commit()
    return int(uid)


def delete_profile(user_id: int) -> None:
    with SessionLocal() as db:
        db.execute(text("DELETE FROM professional_profiles WHERE user_id = :u"), {"u": user_id})
        db.commit()


def signature_png() -> bytes:
    from PIL import Image, ImageDraw

    im = Image.new("RGB", (240, 80), "white")
    ImageDraw.Draw(im).line([(10, 60), (80, 20), (150, 60), (230, 15)], fill="black", width=3)
    buf = BytesIO()
    im.save(buf, format="PNG")
    return buf.getvalue()


CERTIFICATE_PDF = b"%PDF-1.4\n% certificado de vigencia FICTICIO para pruebas\n%%EOF\n"


def profile_data(license_number: str = "PRUEBA-00001-FICT", expires_in_days: int = 180) -> dict[str, str]:
    today = date.today()
    return {
        "full_name": "Ingeniera Ficticia de Pruebas",
        "profession": "Ingeniera civil (dato de prueba)",
        "license_number": license_number,
        "license_issued_on": (today - timedelta(days=3650)).isoformat(),
        "certificate_issued_on": (today - timedelta(days=10)).isoformat(),
        "certificate_expires_on": (today + timedelta(days=expires_in_days)).isoformat(),
        "accepts_data_processing": "true",
    }


def profile_files() -> dict:
    return {
        "certificate": ("certificado.pdf", CERTIFICATE_PDF, "application/pdf"),
        "signature": ("firma.png", signature_png(), "image/png"),
    }


def auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def token(username: str) -> str:
    return token_for(username)


def pdf_text(content: bytes) -> str:
    """Text of a ReportLab PDF (Flate streams and Tj operators), with no new dependencies."""
    import base64
    import re
    import zlib

    parts: list[str] = []
    for m in re.finditer(rb"stream\r?\n(.*?)\s*endstream", content, re.S):
        data = m.group(1).strip()
        if data.endswith(b"~>"):  # ReportLab: /ASCII85Decode + /FlateDecode
            try:
                data = base64.a85decode(data[:-2], adobe=False)
            except ValueError:
                continue
        try:
            data = zlib.decompress(data)
        except zlib.error:
            pass
        for t in re.finditer(rb"\(((?:\\.|[^\\)])*)\)\s*Tj", data, re.S):
            raw = t.group(1)
            raw = re.sub(rb"\\([0-7]{1,3})", lambda x: bytes([int(x.group(1), 8)]), raw)
            raw = re.sub(rb"\\(.)", rb"\1", raw)
            parts.append(raw.decode("cp1252", errors="replace"))
    return " ".join(" ".join(parts).split())
