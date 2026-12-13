"""Spike E5: esquemas Pydantic de los flujos de aprobación y la herramienta A0 `consultar_norma`.

Se importa, se instancian los esquemas (válidos e inválidos) y se ejecuta `consultar_norma` contra una
base recién migrada (cadena del repo + 9001..9003). Sin red: los datos normativos son los que carga la
migración (Res. 0330/2017 desde docs/normativa; el resto solo metadatos, con su estado de verificación).

Uso: DATABASE_URL=... python esquemas_e5.py
"""

from __future__ import annotations

import datetime as dt
import json
import os
from typing import Annotated, Any, Literal

import psycopg
from psycopg.rows import dict_row
from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

Sha256 = Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]
CodigoNorma = Annotated[str, Field(pattern=r"^[A-Z]{2,6}(-[A-Z]{2,6})?-[0-9]{3,5}-[0-9]{4}$", max_length=40)]
# Nombres de herramientas del contrato común (R-ETA-02)
Herramienta = Literal[
    "simular_red", "analizar_cierre", "calcular_banda_confianza", "auditar_proyecto", "consultar_norma",
    "informe_importacion", "comparar_campo", "series_telemetria", "sugerir_visitas", "verificar_firma",
    "calcular_balance_ipuf",
]


# ───────────────────────────── borradores (A2) ─────────────────────────────
class CitaSalida(BaseModel):
    """Una salida de herramienta que el borrador usa; apunta a su fila de registro_agente (G-REG)."""

    model_config = ConfigDict(extra="forbid")
    registro_agente_id: int = Field(..., ge=1)
    herramienta: Herramienta
    version: str = Field(..., min_length=1, max_length=40)
    hash_salida: Sha256


class Citas(BaseModel):
    model_config = ConfigDict(extra="forbid")
    salidas: list[CitaSalida] = Field(..., min_length=1)
    reglas_version: str | None = Field(None, pattern=r"^R-[0-9a-f]{12}$")
    huella_corrida: Sha256 | None = None


class Verificacion(BaseModel):
    """Resultado del verificador de fidelidad (G-ORQ/G-EVA): cada cifra del texto trazada a una salida."""

    ok: bool
    cifras: int = Field(..., ge=0)
    cifras_trazadas: int = Field(..., ge=0)
    articulos_no_vigentes: list[str] = []

    @model_validator(mode="after")
    def _coherente(self) -> Verificacion:
        if self.ok and (self.cifras_trazadas != self.cifras or self.articulos_no_vigentes):
            raise ValueError("ok=True exige todas las cifras trazadas y ningún artículo fuera de vigencia")
        return self


class SolicitarBorradorDictamenIn(BaseModel):
    """POST /borradores/dictamen: pide al asistente la memoria de una corrida ya auditada."""

    corrida_id: int = Field(..., ge=1)
    instrucciones: str | None = Field(None, max_length=2000)


class EditarBorradorIn(BaseModel):
    """PATCH /borradores/{id}: la persona edita; version_esperada evita pisar otra edición (409)."""

    contenido: dict[str, Any]
    version_esperada: int = Field(..., ge=1)


class DecisionConReautenticacionIn(BaseModel):
    """Mismo cuerpo que FirmarIn/AvalarIn de routers/firmas.py: contraseña + declaración."""

    password: str = Field(..., min_length=1, max_length=200)
    acepta_declaracion: bool
    version_revisada: int = Field(..., ge=1)


class DescartarIn(BaseModel):
    motivo: str = Field(..., min_length=5, max_length=1000)


class BorradorOut(BaseModel):
    id: int
    id_visible: str
    tipo: Literal["dictamen_auditoria", "orden_trabajo", "actualizacion_normativa"]
    estado: Literal["borrador", "rechazado_verificacion", "incorporado", "aprobado", "oficial", "descartado"]
    version: int
    contenido: dict[str, Any]
    contenido_sha256: Sha256
    citas: Citas
    verificacion: Verificacion
    reglas_version: str | None = None
    documento_firmado_id: int | None = None
    orden_id: int | None = None
    creado_en: dt.datetime


# ───────────────────────────── órdenes y alertas ─────────────────────────────
class AprobarOrdenIn(DecisionConReautenticacionIn):
    """POST /borradores/{id}/aprobar para un borrador de orden: la persona puede ajustar antes de registrar."""

    titulo: str = Field(..., min_length=3, max_length=200)
    descripcion: str | None = Field(None, max_length=4000)
    prioridad: Literal["baja", "normal", "alta", "critica"]


class CerrarAlertaIn(BaseModel):
    """POST /alertas/{id}/cerrar (R-AUT-02.07)."""

    cierre: Literal["atendida", "descartada"]
    motivo: str = Field(..., min_length=5, max_length=1000)


# ───────────────────────────── consultar_norma (A0) ─────────────────────────────
class ConsultarNormaIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    codigo: CodigoNorma
    articulo: str | None = Field(None, pattern=r"^Art\. [0-9]+[A-Z]?$")
    fecha: dt.date | None = None  # ¿estaba en vigor en esta fecha?


class ArticuloOut(BaseModel):
    articulo: str
    version: int
    titulo: str | None
    estado: str
    modificado_por: str | None
    texto_ref: str | None
    texto_ref_sha256: Sha256 | None
    pagina_fuente: str | None
    extracto: str | None = Field(None, description="Primeros 600 caracteres del texto citado; el literal está en texto_ref")


class ConsultarNormaOut(BaseModel):
    codigo: str
    titulo: str | None
    version_registro: int
    estado_vigencia: str
    vigente_desde: dt.date | None
    vigente_hasta: dt.date | None
    en_vigor_en_fecha: bool | None
    estado_verificacion: Literal["verificado", "pendiente_cotejo", "no_verificado"]
    fuente_url: str | None
    fuente_consultada_en: dt.date | None
    articulo: ArticuloOut | None = None
    advertencias: list[str] = []


def consultar_norma(conn: psycopg.Connection, entrada: ConsultarNormaIn) -> ConsultarNormaOut:
    """Solo lectura sobre las vistas normas_vigentes / normas_articulos_vigentes (security_invoker)."""
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute("SELECT * FROM normas_vigentes WHERE codigo = %s", (entrada.codigo,))
        n = cur.fetchone()
        if n is None:
            raise LookupError(f"norma {entrada.codigo} no está en el registro normativo")
        adv: list[str] = []
        if n["estado_verificacion"] != "verificado":
            adv.append(f"Metadatos {n['estado_verificacion']}: no citar como verificados ante terceros")
        if n["estado_vigencia"] == "por_verificar":
            adv.append("Vigencia por verificar en la fuente oficial")
        en_vigor = None
        if entrada.fecha is not None and n["estado_vigencia"] != "por_verificar":
            en_vigor = (n["vigente_desde"] is None or n["vigente_desde"] <= entrada.fecha) and (
                n["vigente_hasta"] is None or entrada.fecha <= n["vigente_hasta"]
            )
        art = None
        if entrada.articulo:
            cur.execute(
                "SELECT a.*, m.codigo AS mod_codigo FROM normas_articulos_vigentes a "
                "LEFT JOIN normas m ON m.id = a.modificado_por_norma WHERE a.norma_id = %s AND a.articulo = %s",
                (n["norma_id"], entrada.articulo),
            )
            a = cur.fetchone()
            if a is None:
                adv.append(f"{entrada.articulo} no está cargado: no se cita")
            else:
                mod = f"{a['mod_codigo']} {a['modificado_por_articulo'] or ''}".strip() if a["mod_codigo"] else None
                art = ArticuloOut(
                    articulo=a["articulo"], version=a["version"], titulo=a["titulo"], estado=a["estado"],
                    modificado_por=mod, texto_ref=a["texto_ref"], texto_ref_sha256=a["texto_ref_sha256"],
                    pagina_fuente=a["pagina_fuente"],
                    extracto=(a["texto_extracto"] or "")[:600] or None,
                )
                if a["estado"] == "por_verificar":
                    adv.append(f"{a['articulo']} sin texto verificado")
        return ConsultarNormaOut(
            codigo=n["codigo"], titulo=n["titulo"], version_registro=n["version"], estado_vigencia=n["estado_vigencia"],
            vigente_desde=n["vigente_desde"], vigente_hasta=n["vigente_hasta"], en_vigor_en_fecha=en_vigor,
            estado_verificacion=n["estado_verificacion"], fuente_url=n["fuente_url"],
            fuente_consultada_en=n["fuente_consultada_en"], articulo=art, advertencias=adv,
        )


def probar(nombre: str, fn) -> None:
    try:
        r = fn()
        print(f"OK     | {nombre} | {r}")
    except ValidationError as e:
        print(f"RECHAZO| {nombre} | {e.error_count()} error(es): {e.errors()[0]['loc']} {e.errors()[0]['msg']}")
    except Exception as e:  # noqa: BLE001 (spike)
        print(f"ERROR  | {nombre} | {type(e).__name__}: {e}")


def main() -> None:
    print("# Esquemas")
    cita = {"registro_agente_id": 1, "herramienta": "auditar_proyecto", "version": "1.0.0", "hash_salida": "d" * 64}
    probar("Citas válidas", lambda: Citas(salidas=[cita], reglas_version="R-0123456789ab").salidas[0].herramienta)
    probar("Citas sin salidas", lambda: Citas(salidas=[]))
    probar("Cita con herramienta fuera del catálogo", lambda: Citas(salidas=[{**cita, "herramienta": "escribir_consigna"}]))
    probar("Verificación ok con cifra sin trazar", lambda: Verificacion(ok=True, cifras=3, cifras_trazadas=2))
    probar("Verificación ok coherente", lambda: Verificacion(ok=True, cifras=3, cifras_trazadas=3).ok)
    probar("Decisión sin contraseña", lambda: DecisionConReautenticacionIn(password="", acepta_declaracion=True, version_revisada=2))
    probar("Decisión válida", lambda: DecisionConReautenticacionIn(password="cambiar-en-instalacion", acepta_declaracion=True, version_revisada=2).version_revisada)
    probar("Descartar con motivo corto", lambda: DescartarIn(motivo="no"))
    probar("Aprobar orden con prioridad inválida", lambda: AprobarOrdenIn(password="x", acepta_declaracion=True, version_revisada=1, titulo="Revisar", prioridad="urgente"))
    probar("Cerrar alerta válida", lambda: CerrarAlertaIn(cierre="descartada", motivo="Falsa alarma: sensor en mantenimiento").cierre)
    probar("Cerrar alerta sin motivo", lambda: CerrarAlertaIn(cierre="atendida", motivo=""))
    probar("ConsultarNormaIn con código mal formado", lambda: ConsultarNormaIn(codigo="0330"))
    probar("JSON Schema de ConsultarNormaIn (propiedades)", lambda: sorted(ConsultarNormaIn.model_json_schema()["properties"]))

    print("\n# consultar_norma contra la base del spike")
    with psycopg.connect(os.environ["DATABASE_URL"]) as conn:
        for e in (
            {"codigo": "MVCT-RES-0330-2017", "articulo": "Art. 62"},
            {"codigo": "MVCT-RES-0330-2017", "articulo": "Art. 92A"},
            {"codigo": "MVCT-RES-0330-2017", "articulo": "Art. 999"},
            {"codigo": "CRA-RES-1032-2026", "fecha": "2026-12-12"},
            {"codigo": "LEY-1581-2012"},
            {"codigo": "MVCT-RES-9999-2030"},
        ):
            def run(e=e):
                out = consultar_norma(conn, ConsultarNormaIn(**e))
                d = out.model_dump(mode="json")
                if d["articulo"] and d["articulo"]["extracto"]:
                    d["articulo"]["extracto"] = d["articulo"]["extracto"][:90] + "…"
                return json.dumps(d, ensure_ascii=False)
            probar(f"consultar_norma {e}", run)


if __name__ == "__main__":
    main()
