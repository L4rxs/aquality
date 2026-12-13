# Evidencia ING/SER (guía Aquality, spike aislado; no es código del repo)
# Fecha: 2026-12-12
# Comando: uvicorn endpoint_prueba:app --port 55465 (SUSTITUTO del spike; NO es el endpoint del repo)
# Versiones: Python 3.14.6; asyncua 2.2.0, fastapi 0.165.1, httpx 0.29.0, cryptography 51.0.1
# Origen en el spike: opcua/endpoint_prueba.py
"""Endpoint FastAPI de PRUEBA para lotes de telemetría (spike ING-a, 2026-12-12).
No es el código de Aquality. Valida Bearer contra un hash SHA-256 (como cuentas_servicio),
alcance telemetria:escribir, idempotencia por (punto, ts), límites de lote y una 429 inicial
para probar la contrapresión del lector."""
import hashlib, hmac, os, uuid
from datetime import datetime
from typing import Literal
from fastapi import FastAPI, Header, HTTPException, Response
from pydantic import BaseModel, Field, AwareDatetime

TOKEN_SHA256 = os.environ["SPK_TOKEN_SHA256"]       # solo el hash; el token no se guarda
ALCANCES = {"telemetria:escribir"}
MAX_LECTURAS = 5000
app = FastAPI()
vistos: set[tuple[str, datetime]] = set()
lotes: set[uuid.UUID] = set()
estado = {"forzar_429": int(os.environ.get("SPK_FORZAR_429", "1"))}

class Lectura(BaseModel):
    punto: str = Field(min_length=1, max_length=64)
    ts: AwareDatetime                      # exige zona horaria explícita
    valor: float
    unidad: Literal["mca", "kPa", "bar", "psi", "L/s", "m3/h", "mg/L"]
    calidad_origen: int = Field(ge=0, le=0xFFFFFFFF)

class Lote(BaseModel):
    id_lote: uuid.UUID
    conector: str
    enviado_en: AwareDatetime
    lecturas: list[Lectura] = Field(min_length=1, max_length=MAX_LECTURAS)

def _cuenta(authorization: str | None):
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(401, "falta Bearer")
    h = hashlib.sha256(authorization[7:].encode()).hexdigest()
    if not hmac.compare_digest(h, TOKEN_SHA256):
        raise HTTPException(401, "token no válido")
    if "telemetria:escribir" not in ALCANCES:
        raise HTTPException(403, "alcance")

@app.post("/api/v1/telemetria/lotes")
def recibir(lote: Lote, response: Response, authorization: str | None = Header(default=None)):
    _cuenta(authorization)
    if estado["forzar_429"] > 0:
        estado["forzar_429"] -= 1
        raise HTTPException(429, "ocupado", headers={"Retry-After": "1"})
    rep_lote = lote.id_lote in lotes
    lotes.add(lote.id_lote)
    acept = dup = 0
    for l in lote.lecturas:
        k = (l.punto, l.ts)
        if k in vistos:
            dup += 1
        else:
            vistos.add(k); acept += 1
    response.status_code = 200 if rep_lote else 202
    return {"id_lote": str(lote.id_lote), "aceptadas": acept, "duplicadas": dup,
            "lote_repetido": rep_lote, "total_guardadas": len(vistos)}
