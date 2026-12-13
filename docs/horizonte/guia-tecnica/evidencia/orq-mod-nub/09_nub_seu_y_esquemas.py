"""Spike 09: (a) envoltorio NUB que exige pasar por SEU antes de CUALQUIER petición al proveedor
(WrapperModel de PydanticAI 2.81.0) y (b) esquemas Pydantic de la API del asistente (E3)."""
import os
os.environ.setdefault("PYDANTIC_AI_NO_VERSION_CHECK", "1"); os.environ.setdefault("PYDANTIC_AI_NO_BANNER", "1")
import json, re, sys
from datetime import datetime, timezone
from typing import Literal

from pydantic import BaseModel, Field
from pydantic_ai import Agent
from pydantic_ai.models.openai import OpenAIChatModel
from pydantic_ai.models.wrapper import WrapperModel
from pydantic_ai.providers.openai import OpenAIProvider


# ── (a) NUB detrás de SEU ─────────────────────────────────────────────────────
class BloqueoSEU(RuntimeError):
    """SEU no pudo garantizar que el contenido va sin datos personales: no se llama al proveedor."""


def seu_de_juguete(texto: str) -> list[str]:
    """Stand-in de G-SEU (NO es el filtro real): detecta un patrón de cédula colombiana."""
    return re.findall(r"\b\d{1,3}(?:\.\d{3}){2,3}\b", texto)


class ModeloNubConSEU(WrapperModel):
    """Toda petición al modelo en la nube pasa por SEU; si SEU falla o encuentra algo, se bloquea."""

    def _revisar(self, messages) -> None:
        for m in messages:
            for p in m.parts:
                contenido = getattr(p, "content", None)
                texto = contenido if isinstance(contenido, str) else json.dumps(contenido, default=str, ensure_ascii=False)
                try:
                    hallazgos = seu_de_juguete(texto or "")
                except Exception as exc:  # SEU caído = bloqueo (falla cerrado)
                    raise BloqueoSEU(f"SEU no respondió: {exc}") from exc
                if hallazgos:
                    raise BloqueoSEU(f"SEU encontró {len(hallazgos)} posible(s) dato(s) personal(es); llamada bloqueada")

    async def request(self, messages, model_settings, model_request_parameters):
        self._revisar(messages)
        return await super().request(messages, model_settings, model_request_parameters)

    def request_stream(self, messages, model_settings, model_request_parameters, run_context=None):
        self._revisar(messages)
        return super().request_stream(messages, model_settings, model_request_parameters, run_context)


url_stub, reg = sys.argv[1], sys.argv[2]
nube = ModeloNubConSEU(OpenAIChatModel("perfil-nube-de-prueba", provider=OpenAIProvider(base_url=url_stub, api_key="cambiar-en-instalacion")))
agente = Agent(nube)
open(reg, "w").close()
try:
    agente.run_sync("El suscriptor con cédula 1.234.567.890 reporta baja presión")
except BloqueoSEU as e:
    print("BLOQUEADO:", e, "| peticiones que llegaron al proveedor:", sum(1 for _ in open(reg)))
try:
    agente.run_sync("Resumen agregado: 17 nudos afectados en el sector 4")
except Exception as e:  # el stub responde con una tool call que este agente sin herramientas no tiene
    print("mensaje limpio -> llegó al proveedor:", sum(1 for _ in open(reg)), "petición(es);", type(e).__name__)

# ── (b) Esquemas de la API del asistente (diseño E3, instanciados) ─────────────
class CrearEjecucionIn(BaseModel):
    pregunta: str = Field(..., min_length=1, max_length=4000)
    conversacion_id: int | None = None
    red_id: int | None = None


class EjecucionCreada(BaseModel):
    ejecucion_id: int
    conversacion_id: int
    task_id: str
    estado: Literal["pendiente"]


class Procedencia(BaseModel):
    herramienta: str
    version_herramienta: str
    version_motor: str | None = None
    version_reglas: str | None = None
    fecha_datos: datetime | None = None
    tool_call_id: str


class AprobacionPendiente(BaseModel):
    aprobacion_id: int
    herramienta: str
    argumentos: dict
    creada_en: datetime


class EjecucionOut(BaseModel):
    ejecucion_id: int
    estado: Literal["pendiente", "ejecutando", "esperando_aprobacion", "completada", "bloqueada_fidelidad", "rechazada_limite", "error"]
    respuesta: str | None = None
    procedencia: list[Procedencia] = []
    aprobaciones: list[AprobacionPendiente] = []
    fidelidad_ok: bool | None = None
    proveedor: Literal["local", "nube"] = "local"
    error: str | None = None


class DecisionAprobacionIn(BaseModel):
    decision: Literal["aprobar", "rechazar"]
    password: str = Field(..., min_length=1, max_length=200)  # mismo límite que FirmarIn/AvalarIn
    motivo: str | None = Field(None, max_length=500)


class ActivarNubeIn(BaseModel):
    accion: Literal["activar", "desactivar"]
    perfil: str | None = Field(None, max_length=100)
    password: str = Field(..., min_length=1, max_length=200)
    motivo: str = Field(..., min_length=10, max_length=500)


ahora = datetime.now(timezone.utc)
e = EjecucionOut(ejecucion_id=1, estado="esperando_aprobacion",
                 aprobaciones=[AprobacionPendiente(aprobacion_id=1, herramienta="preparar_orden_trabajo", argumentos={"red_id": 9}, creada_en=ahora)])
print("EjecucionOut:", e.model_dump_json()[:160])
print("DecisionAprobacionIn inválida (sin password):", DecisionAprobacionIn.model_json_schema()["required"])
try:
    ActivarNubeIn(accion="activar", password="x", motivo="corto")
except Exception as ex:
    print("ActivarNubeIn con motivo corto ->", type(ex).__name__)
print("esquemas OK:", [m.__name__ for m in (CrearEjecucionIn, EjecucionCreada, Procedencia, AprobacionPendiente, EjecucionOut, DecisionAprobacionIn, ActivarNubeIn)])
