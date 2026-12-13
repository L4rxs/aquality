"""Spike (b): servidor MCP montado dentro de FastAPI 0.165.1 (versión fijada en requirements-api.lock),
con verificación Bearer de cuentas de servicio, límite de tasa por token, límite de cuerpo, protección
de cabecera Host y escritura en registro_agente (spike REG, PostgreSQL en el puerto 55400).

Uso: python 08_fastapi_mcp.py <puerto> <archivo_tokens> <dsn>
"""
import hashlib
import json
import sys
import time
import uuid
from collections import defaultdict
from contextlib import asynccontextmanager
from datetime import UTC, datetime

sys.path.insert(0, "/home/claude/spikes/her-mcp-reg")

import psycopg
import uvicorn
from fastapi import FastAPI
from mcp.server.auth.settings import AuthSettings
from mcp.server.transport_security import TransportSecuritySettings
from pydantic import BaseModel, ConfigDict, Field
from starlette.responses import JSONResponse

from herramientas.base import (Alcance, Clasificacion, DefinicionHerramienta, NivelAutonomia, Procedencia,
                               SalidaHerramienta)
from herramientas.catalogo import registro
from herramientas.cuentas import AlmacenCuentas, VerificadorCuentaServicio
from herramientas.mcp_servidor import ORG_ACTUAL, construir_servidor

puerto, archivo_tokens, DSN = int(sys.argv[1]), sys.argv[2], sys.argv[3]


# Herramienta solo del spike: devuelve la organización que ve el hilo que ejecuta la herramienta.
class EntradaEco(BaseModel):
    model_config = ConfigDict(extra="forbid")
    repetir: int = Field(1, ge=1, le=10_000)


class SalidaEco(SalidaHerramienta):
    organizacion_contexto: int
    relleno: list[int]


def _eco(entrada: EntradaEco, organizacion_id: int) -> SalidaEco:
    time.sleep(0.05)  # deja que se crucen llamadas concurrentes
    return SalidaEco(organizacion_contexto=ORG_ACTUAL.get(), relleno=list(range(entrada.repetir)),
                     procedencia=Procedencia(herramienta="eco_contexto", version_herramienta="0.1.0",
                                             calculado_en=datetime.now(UTC), clasificacion=Clasificacion.ESTIMADO))


registro.registrar(DefinicionHerramienta(
    nombre="eco_contexto", titulo="Eco del contexto (spike)", descripcion="Devuelve la organización del contexto RLS.",
    version="0.1.0", entrada=EntradaEco, salida=SalidaEco, alcance=Alcance.LEER, nivel=NivelAutonomia.A0,
    modo="sincrona", ejecutar=_eco, max_bytes_salida=2_000))

# Cuentas sintéticas (los ids coinciden con cuentas_servicio del spike REG)
almacen = AlmacenCuentas()
toks = {}
for org, nombre, alc in [(1, "orq-a", ["herramientas:leer", "herramientas:calcular"]),
                         (2, "orq-b", ["herramientas:leer", "herramientas:calcular"]),
                         (1, "lector-a", ["herramientas:leer"]),
                         (1, "a-revocar", ["herramientas:leer"]),
                         (1, "solo-telemetria", ["telemetria:escribir"])]:
    _, toks[nombre] = almacen.crear(org, nombre, alc)
json.dump(toks, open(archivo_tokens, "w"))

SQL_CONTEXTO = ("SELECT set_config('role', 'aquality_rls', true), set_config('app.organizacion_id', %s, true), "
                "set_config('app.usuario_id', '', true)")
EJECUCION = uuid.uuid4()


def registrar_en_reg(ev: dict) -> None:
    """Escribe el evento en registro_agente con el contexto de la organización (RLS + disparador encadenado)."""
    with psycopg.connect(DSN) as c, c.transaction(), c.cursor() as cur:
        cur.execute(SQL_CONTEXTO, (str(ev["organizacion_id"]),))
        cur.execute(
            "INSERT INTO registro_agente (ejecucion_id, tipo_evento, cuenta_servicio_id, herramienta, "
            "version_herramienta, clave_idempotencia, entrada_sha256, salida_sha256, es_error, detalle) "
            "VALUES (%s, 'llamada_herramienta', %s, %s, %s, %s, %s, %s, %s, %s)",
            (EJECUCION, int(ev["cuenta"].split(":")[1]), ev["herramienta"], ev["version_herramienta"],
             ev["clave_idempotencia"], ev["hash_entrada"], ev["hash_salida"], ev["es_error"],
             json.dumps({"duracion_ms": ev["duracion_ms"]})))


mcp = construir_servidor(
    registro,
    token_verifier=VerificadorCuentaServicio(almacen),
    auth=AuthSettings(issuer_url="http://api.interno", resource_server_url=None,
                      required_scopes=["herramientas:leer"]),
    al_registrar=registrar_en_reg,
)
app_mcp = mcp.streamable_http_app(
    streamable_http_path="/",
    stateless_http=True,
    json_response=True,
    max_request_body_size=256 * 1024,
    transport_security=TransportSecuritySettings(
        enable_dns_rebinding_protection=True, allowed_hosts=["api:8000", "127.0.0.1:*"], allowed_origins=[]),
)


class LimiteTasaPorToken:
    """ASGI: N peticiones por minuto por token (clave = SHA-256 del Bearer). En el producto: contador en Valkey."""

    def __init__(self, app, maximo: int, ventana_s: int = 60):
        self.app, self.maximo, self.ventana = app, maximo, ventana_s
        self.marcas: dict[str, list[float]] = defaultdict(list)

    async def __call__(self, scope, receive, send):
        if scope["type"] == "http":
            auth = dict(scope["headers"]).get(b"authorization", b"")
            clave = hashlib.sha256(auth).hexdigest()[:16]
            ahora = time.monotonic()
            self.marcas[clave] = [t for t in self.marcas[clave] if ahora - t < self.ventana]
            if len(self.marcas[clave]) >= self.maximo:
                r = JSONResponse({"type": "about:blank", "title": "Demasiadas peticiones", "status": 429},
                                 status_code=429, headers={"Retry-After": str(self.ventana)},
                                 media_type="application/problem+json")
                return await r(scope, receive, send)
            self.marcas[clave].append(ahora)
        await self.app(scope, receive, send)


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Starlette no corre el lifespan de una sub-aplicación montada: el gestor de sesiones del SDK
    # se arranca aquí, dentro del lifespan de la app principal.
    async with mcp.session_manager.run():
        yield


app = FastAPI(title="Aquality API (spike)", version="0.0.0-spike", lifespan=lifespan, docs_url=None, redoc_url=None)


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/spike/revocar/{nombre}")
def revocar(nombre: str):
    for c in almacen.cuentas:
        if c.nombre == nombre:
            c.revocada = True
    return {"revocada": nombre}


app.mount("/mcp", LimiteTasaPorToken(app_mcp, maximo=40))

if __name__ == "__main__":
    uvicorn.run(app, host="127.0.0.1", port=puerto, log_level="warning")
