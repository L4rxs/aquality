"""Spike HER: pruebas de contrato del registro (sin red ni base de datos)."""
import sys
sys.path.insert(0, "/home/claude/spikes/her-mcp-reg")

from pydantic import BaseModel, ValidationError

from herramientas.base import (Alcance, DefinicionHerramienta, NivelAutonomia, SalidaHerramienta, TareaLanzada,
                               campos_prohibidos_en_esquema, valores_sospechosos)
from herramientas.catalogo import EntradaAnalizarCierre, ejecutar_consultar_norma, registro, EntradaConsultarNorma

print("1) Toda herramienta tiene esquema de entrada y salida, alcance, nivel y versión:")
for d in registro.todas():
    ok = bool(d.entrada.model_json_schema()) and bool(d.salida.model_json_schema()) and d.alcance and d.nivel and d.version
    print(f"   {d.nombre:16s} v{d.version} {d.alcance.value:22s} {d.nivel.value} {d.modo:9s} -> {'OK' if ok else 'FALLA'}")

print("2) Ningún esquema de salida publica campos personales:")
for d in registro.todas():
    print(f"   {d.nombre:16s} prohibidos={campos_prohibidos_en_esquema(d.salida.model_json_schema())}")


class SalidaMala(SalidaHerramienta):
    conexion_id: str
    consumo_m3: float


print("   esquema sintético malo ->", campos_prohibidos_en_esquema(SalidaMala.model_json_schema()))
print("   valores sintéticos malos ->", valores_sospechosos({"nota": "llamar a 3001234567 o a x@y.co", "resumen": {"suscriptor": 1}}))

print("3) Invariantes del contrato rechazan definiciones incoherentes:")
base = dict(titulo="t", descripcion="descripción suficientemente larga", version="1.0.0",
            entrada=EntradaAnalizarCierre, ejecutar=lambda e, o: None)
casos = {
    "tarea sin tarea_celery": dict(nombre="x_tarea", salida=TareaLanzada, alcance=Alcance.CALCULAR, nivel=NivelAutonomia.A1, modo="tarea"),
    "A2 sin requiere_aprobacion": dict(nombre="x_a2", salida=TareaLanzada, alcance=Alcance.CALCULAR, nivel=NivelAutonomia.A2, modo="sincrona"),
    "escritura sin aprobación": dict(nombre="x_escr", salida=TareaLanzada, alcance=Alcance.CALCULAR, nivel=NivelAutonomia.A1, modo="sincrona", solo_lectura=False),
    "versión no semántica": dict(nombre="x_ver", salida=TareaLanzada, alcance=Alcance.CALCULAR, nivel=NivelAutonomia.A1, modo="sincrona", version="v1"),
    "nombre con mayúsculas": dict(nombre="SimularRed", salida=TareaLanzada, alcance=Alcance.CALCULAR, nivel=NivelAutonomia.A1, modo="sincrona"),
}
for nombre, kw in casos.items():
    try:
        DefinicionHerramienta(**{**base, **kw})
        print(f"   {nombre}: ACEPTADA (mal)")
    except ValidationError as e:
        print(f"   {nombre}: rechazada -> {e.errors()[0]['msg'][:90]}")

print("4) Clave de idempotencia determinista y distinta por organización:")
d = registro.obtener("analizar_cierre")
e = EntradaAnalizarCierre(red_id=1, tuberia_id="P-118")
k1, k2, k3 = d.clave_idempotencia(1, e), d.clave_idempotencia(1, EntradaAnalizarCierre(tuberia_id="P-118", red_id=1)), d.clave_idempotencia(2, e)
print("   misma entrada, mismo orden distinto:", k1 == k2, "| otra organización distinta:", k1 != k3)
print("   task_id(k1):", d.task_id_para(k1), "| reintento tras FAILED:", d.task_id_para(k1, 1))

print("5) Catálogo para el endpoint de administración (resumen):")
for c in registro.catalogo():
    print("  ", {k: c[k] for k in ("nombre", "version", "alcance", "nivel", "modo", "solo_lectura", "requiere_aprobacion")})
