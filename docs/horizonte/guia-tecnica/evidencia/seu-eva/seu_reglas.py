"""Reconocedores propios (solo expresiones regulares y diccionario), sin modelo NER.

Es el prototipo del filtro SEU de Aquality: código propio, sin dependencias, con pruebas.
Se usan de dos formas en 02_medir.py:
  - directamente (configuración "A_regex_propio"), y
  - envueltos en PatternRecognizer de Presidio (configuraciones B, C y D).
"""

import re
from dataclasses import dataclass

MAY = "A-ZÁÉÍÓÚÑ"
MIN = "a-záéíóúñü"
PAL_MAY = rf"[{MAY}][{MIN}]+"

NOMBRES = ["José", "Luis", "Carlos", "María", "Ana", "Juan", "Andrés", "Diana", "Paola", "Jorge", "Luz",
           "Sandra", "Fernando", "Claudia", "Miguel", "Alejandra", "Camilo", "Natalia"]
APELLIDOS = ["Rodríguez", "Gómez", "Martínez", "López", "González", "Pérez", "Hernández", "Díaz", "Sánchez",
             "Ramírez", "Torres", "Romero", "Vargas", "Castro", "Ortiz", "Moreno"]

# Palabras que anuncian a una persona (contexto). Prefijos de ancho fijo para usar lookbehind.
DISPARADORES_PERSONA = ["usuario ", "usuaria ", "Usuario ", "Usuaria ", "Doña ", "doña ", "Don ", "don ",
                        "señor ", "señora ", "Señor ", "Señora ", "titular ", "a nombre de ", "Llamar a ",
                        "llamar a ", "radicada por ", "radicado por ", "predio de ", "suscriptor ",
                        "suscriptora ", "propietario ", "propietaria "]

PESOS_NIT_9 = [41, 37, 29, 23, 19, 17, 13, 7, 3]  # DIAN, Orden Administrativa 4 de 1989, Anexo 3


def dv_nit_valido(nit_con_dv: str) -> bool:
    digitos = re.sub(r"\D", "", nit_con_dv)
    if len(digitos) != 10:
        return False  # solo se verificó la tabla de pesos de 9 dígitos
    cuerpo, dv = digitos[:9], int(digitos[9])
    r = sum(int(d) * p for d, p in zip(cuerpo, PESOS_NIT_9, strict=True)) % 11
    return dv == (r if r in (0, 1) else 11 - r)


@dataclass(frozen=True)
class Regla:
    tipo: str
    patron: str
    grupo: int = 0          # grupo de captura que se sustituye (0 = todo)
    flags: int = 0
    puntaje: float = 0.85


_alt_nombres = "|".join(NOMBRES + APELLIDOS)
_lookbehinds = "|".join(f"(?<={re.escape(d)})" for d in DISPARADORES_PERSONA)
SEC_MAY = rf"{PAL_MAY}(?:\s+(?:de\s+|del\s+|de\s+la\s+)?{PAL_MAY}){{1,3}}"

REGLAS: list[Regla] = [
    Regla("CORREO", r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+", flags=re.IGNORECASE, puntaje=0.95),
    Regla("TELEFONO", r"(?<![\d.])(?:\+57[\s-]?)?3\d{2}[\s-]?\d{3}[\s-]?\d{4}(?![\d])", puntaje=0.8),
    Regla("TELEFONO", r"(?<![\d.])(?:\+57[\s-]?)?\(?60\d\)?[\s-]?\d{3}[\s-]?\d{4}(?![\d])", puntaje=0.7),
    Regla("NIT", r"(?<![\d.])\d{3}\.?\d{3}\.?\d{3}\s?-\s?\d(?![\d])", puntaje=0.85),
    Regla("DIRECCION",
          rf"\b(?:Calle|Cl\.?|Carrera|Cra\.?|Kr\.?|Transversal|Tv\.?|Diagonal|Dg\.?|Avenida|Av\.?)\s+\d{{1,3}}\s?"
          rf"(?:[A-Z]|Bis)?\s*(?:#|No\.?|N°|Nº|n\.º)\s*\d{{1,3}}\s?[A-Z]?\s*-\s*\d{{1,3}}"
          rf"(?:\s+(?:apto|apartamento|casa|int|interior|bloque|torre)\.?\s*\w+"
          rf"|\s+barrio\s+{PAL_MAY}(?:\s+{PAL_MAY})*)?",
          puntaje=0.9),
    Regla("CUENTA",
          r"(?i:suscriptor|cuenta\s+contrato|contrato(?:\s+de\s+servicio)?|matr[ií]cula|p[oó]liza|cuenta)"
          r"\s*(?:N\.?\s?°|No\.?|n\.º|número|nro\.?)?\s*(\d{5,12})\b",
          grupo=1, puntaje=0.85),
    Regla("MEDIDOR", r"(?i:medidor)\s+(?:N\.?\s?°\s*|No\.?\s*)?([A-Z0-9][A-Z0-9-]{5,19})\b", grupo=1, puntaje=0.85),
    Regla("CEDULA",
          r"(?i:c\.\s?c\.|cc|c[eé]dula(?:\s+de\s+ciudadan[ií]a)?(?:\s+es)?|identificad[oa]\s+con(?:\s+c\.\s?c\.)?|"
          r"documento)\s*(?:N\.?\s?°|No\.?)?\s*(\d{1,3}(?:\.\d{3}){2,3}|\d{6,10})(?![\d-])",
          grupo=1, puntaje=0.9),
    # Número de 8 a 10 dígitos suelto (con o sin puntos de miles): posible identificación
    Regla("NUMERO_ID", r"(?<![\w.-])(?:\d{1,3}(?:\.\d{3}){2,3}|\d{8,10})(?![\d-])", puntaje=0.5),
    Regla("PERSONA", rf"(?:{_lookbehinds}){SEC_MAY}", puntaje=0.7),
    Regla("PERSONA", rf"\b(?:{_alt_nombres})(?:\s+{PAL_MAY}){{1,3}}\b", puntaje=0.6),
    Regla("PERSONA", rf"\b{PAL_MAY}\s+(?:{_alt_nombres})(?:\s+{PAL_MAY})?\b", puntaje=0.6),
]

_COMPILADAS = [(r, re.compile(r.patron, r.flags)) for r in REGLAS]


@dataclass
class Hallazgo:
    inicio: int
    fin: int
    tipo: str
    puntaje: float


def detectar(texto: str) -> list[Hallazgo]:
    """Devuelve hallazgos sin solapes (gana el más largo; a igual largo, el de mayor puntaje)."""
    crudos: list[Hallazgo] = []
    for regla, rx in _COMPILADAS:
        for m in rx.finditer(texto):
            ini, fin = m.span(regla.grupo)
            tipo = regla.tipo
            if tipo == "NIT" and not dv_nit_valido(m.group(0)):
                tipo = "NIT_DV_INVALIDO"  # se sustituye igual: ante la duda, se quita
            crudos.append(Hallazgo(ini, fin, tipo, regla.puntaje))
    crudos.sort(key=lambda h: (-(h.fin - h.inicio), -h.puntaje))
    elegidos: list[Hallazgo] = []
    for h in crudos:
        if all(h.fin <= e.inicio or h.inicio >= e.fin for e in elegidos):
            elegidos.append(h)
    return sorted(elegidos, key=lambda h: h.inicio)


# ---- Guardia de segundo pase: alta sensibilidad, no sustituye, solo decide bloquear ----
_MARCADOR = re.compile(r"<[A-Z_]+_\d+>")
# Texto técnico que la guardia ignora: fechas ISO y códigos de elemento (J-123, P-118, V-07)
_IGNORAR_GUARDIA = re.compile(r"\b\d{4}-\d{2}-\d{2}\b|\b[A-Z]{1,3}-\d{1,6}\b")
_UNIDADES = r"(?:\s?(?:mca|m|mm|km|L/s|l/s|m3|m³|msnm|habitantes|hab|nudos|usuarios|%))"
GUARDIA = [
    ("digitos_largos", re.compile(rf"(?<![\w-])\d(?:[\d.\s-]?\d){{5,}}(?!{_UNIDADES})(?![\w])")),
    ("arroba", re.compile(r"@")),
    ("prefijo_57", re.compile(r"\+\s?57")),
    ("via_con_numero", re.compile(r"\b(?:Calle|Cl|Carrera|Cra|Kr|Transversal|Tv|Diagonal|Dg|Avenida|Av)\.?\s+\d+"
                                  r"[^.;\n]{0,12}(?:#|No\.?|N°|Nº|n\.º)")),
    ("nombre_diccionario", re.compile(rf"\b(?:{_alt_nombres})\b")),
]


def guardia(texto_anonimizado: str) -> list[str]:
    limpio = _IGNORAR_GUARDIA.sub(" ", _MARCADOR.sub(" ", texto_anonimizado))
    motivos = [n for n, rx in GUARDIA if rx.search(limpio)]
    if detectar(limpio):
        motivos.append("detector_primer_pase")
    return motivos


# ---- Guardia ESTRICTA (modo recomendado para NUB): bloquea ante cualquier palabra con
# mayúscula inicial que no abra oración ni esté en la lista de vocabulario técnico permitido.
# Nombres en minúsculas siguen sin detectarse (límite medido, ver 02_medir.out.txt).
PERMITIDAS = {"Res", "Resolución", "CRA", "DANE", "RAS", "EPANET", "WNTR", "SSPD", "Decreto", "Ley", "Norma",
              "Aquality", "El", "La", "Los", "Las", "Según", "En", "Al", "NIT"}
_INICIO_ORACION = re.compile(r"(?:^|[.!?¿¡:;]\s+|\(\s*|—\s*)$")


def guardia_estricta(texto_anonimizado: str) -> list[str]:
    motivos = guardia(texto_anonimizado)
    limpio = _IGNORAR_GUARDIA.sub(" ", _MARCADOR.sub(" ", texto_anonimizado))
    for m in re.finditer(PAL_MAY, limpio):
        if m.group(0) in PERMITIDAS:
            continue
        if _INICIO_ORACION.search(limpio[: m.start()]):
            continue
        motivos.append("mayuscula_no_permitida")
        break
    return motivos
