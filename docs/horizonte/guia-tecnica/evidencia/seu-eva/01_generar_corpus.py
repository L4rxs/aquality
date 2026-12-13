"""Genera un corpus SINTÉTICO en español colombiano para medir la seudonimización (SEU).

Todo es inventado: nombres armados con listas de nombres y apellidos comunes, números
aleatorios con semilla fija. No hay personas reales. Cada documento lleva sus spans
anotados (inicio, fin, tipo). Los tipos TECNICO marcan texto de acueducto que NO debe tocarse.

Uso: python 01_generar_corpus.py corpus_seu.jsonl
"""

import json
import random
import sys

SEMILLA = 20261212
rnd = random.Random(SEMILLA)

# Nombres y apellidos comunes (listas genéricas). Los marcados "FUERA" no están en el
# diccionario del reconocedor propio (02_medir.py), para medir generalización.
NOMBRES_DICC = ["José", "Luis", "Carlos", "María", "Ana", "Juan", "Andrés", "Diana", "Paola", "Jorge",
                "Luz", "Sandra", "Fernando", "Claudia", "Miguel", "Alejandra", "Camilo", "Natalia"]
APELLIDOS_DICC = ["Rodríguez", "Gómez", "Martínez", "López", "González", "Pérez", "Hernández", "Díaz",
                  "Sánchez", "Ramírez", "Torres", "Romero", "Vargas", "Castro", "Ortiz", "Moreno"]
NOMBRES_FUERA = ["Yeison", "Leidy", "Wilmer", "Dayana", "Edilberto", "Yuranis", "Nayibe", "Ovidio"]
APELLIDOS_FUERA = ["Petro", "Arrieta", "Banquett", "Doria", "Montes", "Causil", "Pacheco", "Galeano"]

PESOS_NIT_9 = [41, 37, 29, 23, 19, 17, 13, 7, 3]  # DIAN, Orden Administrativa 4 de 1989, Anexo 3


def dv_nit(nueve: str) -> int:
    s = sum(int(d) * p for d, p in zip(nueve, PESOS_NIT_9, strict=True))
    r = s % 11
    return r if r in (0, 1) else 11 - r


assert dv_nit("860324218") == 1  # ejemplo resuelto del Anexo 3 de la DIAN


def persona(fuera: bool) -> str:
    if fuera:
        return f"{rnd.choice(NOMBRES_FUERA)} {rnd.choice(APELLIDOS_FUERA)} {rnd.choice(APELLIDOS_FUERA)}"
    return f"{rnd.choice(NOMBRES_DICC)} {rnd.choice(APELLIDOS_DICC)} {rnd.choice(APELLIDOS_DICC)}"


def cedula() -> str:
    n = str(rnd.randint(10_000_000, 1_199_999_999))
    estilo = rnd.choice(["plano", "puntos"])
    if estilo == "puntos":
        return f"{int(n):,}".replace(",", ".")
    return n


def nit() -> str:
    nueve = str(rnd.randint(800_000_000, 901_999_999))
    dv = dv_nit(nueve)
    return f"{nueve[:3]}.{nueve[3:6]}.{nueve[6:]}-{dv}" if rnd.random() < 0.6 else f"{nueve}-{dv}"


def direccion() -> str:
    via = rnd.choice(["Calle", "Cl.", "Carrera", "Cra.", "Kr", "Transversal", "Diagonal", "Avenida"])
    n1 = f"{rnd.randint(1, 120)}{rnd.choice(['', '', 'A', 'B', 'Bis'])}"
    sep = rnd.choice(["#", "No.", "N°", "n.º"])
    n2 = f"{rnd.randint(1, 99)}{rnd.choice(['', 'A', 'B'])}-{rnd.randint(1, 99)}"
    extra = rnd.choice(["", "", " apto 301", " barrio La Granja", " casa 4"])
    return f"{via} {n1} {sep} {n2}{extra}"


def telefono() -> str:
    num = f"3{rnd.choice(['00', '01', '04', '10', '12', '15', '17', '20', '50'])}{rnd.randint(1000000, 9999999)}"
    estilo = rnd.choice(["+57 esp", "plano", "esp", "guion"])
    if estilo == "+57 esp":
        return f"+57 {num[:3]} {num[3:6]} {num[6:]}"
    if estilo == "esp":
        return f"{num[:3]} {num[3:6]} {num[6:]}"
    if estilo == "guion":
        return f"{num[:3]}-{num[3:6]}-{num[6:]}"
    return num


def correo(nombre: str) -> str:
    base = nombre.split()[0].lower().translate(str.maketrans("áéíóúñ", "aeioun"))
    return f"{base}.{rnd.randint(10, 99)}@{rnd.choice(['correo.example', 'mail.example.co', 'ejemplo.com.co'])}"


def cuenta() -> tuple[str, str]:
    """(prefijo de contexto, número). El número es lo que se anota."""
    pref = rnd.choice(["suscriptor N.° ", "cuenta contrato ", "código de suscriptor ", "contrato de servicio No. ",
                       "matrícula ", "póliza "])
    return pref, str(rnd.randint(100000, 99999999))


def medidor() -> tuple[str, str]:
    pref = rnd.choice(["medidor ", "placa del medidor ", "serial del medidor "])
    num = f"{rnd.choice(['A', 'K', 'M'])}{rnd.randint(10, 26)}{rnd.choice(['MX', 'BC', 'LA'])}{rnd.randint(100000, 999999)}"
    return pref, num


TECNICOS = [
    "J-{n}", "P-{n}", "V-{n2}", "T-{d}", "{p} mca", "art. {a} de la Res. 0330 de 2017", "{q} L/s",
    "diámetro de {dm} mm", "sector {d}", "{f}", "Res. CRA 1032 de 2025", "{l} m de tubería", "cota {c} msnm",
    "código DANE 23001", "{h} habitantes", "nudo {n}",
]


def tecnico() -> str:
    t = rnd.choice(TECNICOS)
    return t.format(
        n=rnd.randint(1, 4500), n2=f"{rnd.randint(1, 99):02d}", d=rnd.randint(1, 9),
        p=f"{rnd.randint(5, 60)},{rnd.randint(0, 9)}", a=rnd.choice([56, 61, 62, 63, 70, 71, 72]),
        q=f"{rnd.randint(1, 90)},{rnd.randint(0, 9)}", dm=rnd.choice([75, 100, 150, 200, 250, 300]),
        f=f"2026-{rnd.randint(1, 12):02d}-{rnd.randint(1, 28):02d}", l=rnd.randint(50, 3500),
        c=f"{rnd.randint(10, 90)},{rnd.randint(0, 9)}", h=rnd.randint(1200, 95000),
    )


# Plantillas: listas de piezas; una pieza es texto literal o (tipo, generador).
PLANTILLAS = [
    ["El usuario ", "PERSONA", ", identificado con C.C. ", "CEDULA", ", reporta baja presión en ", "TECNICO",
     " cerca de la ", "TECNICO", "."],
    ["Se programó visita al predio de ", "PERSONA", " en la ", "DIRECCION", "; teléfono ", "TELEFONO",
     ". El modelo indica ", "TECNICO", " en el ", "TECNICO", "."],
    ["Queja radicada por ", "PERSONA", " (", "CORREO", ") del ", "CUENTA", ": sin agua desde el ", "TECNICO", "."],
    ["La empresa contratista NIT ", "NIT", " cambió el ", "MEDIDOR", " en la ", "DIRECCION", "."],
    ["Según el ", "TECNICO", ", la presión mínima exigida es ", "TECNICO", "; el ", "TECNICO", " presenta ",
     "TECNICO", " con ", "TECNICO", "."],
    ["Al cerrar la ", "TECNICO", " quedan sin servicio el ", "TECNICO", " y el ", "TECNICO", " del ", "TECNICO",
     "."],
    ["Llamar a ", "PERSONA", " al ", "TELEFONO", " o escribir a ", "CORREO", " antes del ", "TECNICO", "."],
    ["El ", "CUENTA", " a nombre de ", "PERSONA", " registra consumo atípico; ", "MEDIDOR", "."],
    ["Revisar ", "TECNICO", " y ", "TECNICO", ": la simulación da ", "TECNICO", " con ", "TECNICO", "."],
    ["Doña ", "PERSONA", " vive en la ", "DIRECCION", " y su cédula es ", "CEDULA", "."],
    ["Factura del ", "CUENTA", ", titular ", "PERSONA", ", NIT del prestador ", "NIT", "."],
    ["La red de ", "TECNICO", " tiene ", "TECNICO", " y abastece a ", "TECNICO", "."],
]


def generar_doc(plantilla: list[str]) -> dict:
    texto, spans = "", []
    ultima_persona = persona(rnd.random() < 0.35)
    for pieza in plantilla:
        if pieza in ("PERSONA", "CEDULA", "NIT", "DIRECCION", "TELEFONO", "CORREO", "TECNICO"):
            valor = {
                "PERSONA": lambda: ultima_persona,
                "CEDULA": cedula, "NIT": nit, "DIRECCION": direccion, "TELEFONO": telefono,
                "CORREO": lambda: correo(ultima_persona), "TECNICO": tecnico,
            }[pieza]()
            spans.append([len(texto), len(texto) + len(valor), pieza])
            texto += valor
        elif pieza in ("CUENTA", "MEDIDOR"):
            pref, num = cuenta() if pieza == "CUENTA" else medidor()
            texto += pref
            spans.append([len(texto), len(texto) + len(num), pieza])
            texto += num
        else:
            texto += pieza
    return {"texto": texto, "spans": spans}


def main() -> None:
    salida = sys.argv[1]
    docs = []
    for i in range(72):
        d = generar_doc(PLANTILLAS[i % len(PLANTILLAS)])
        d["id"] = f"doc{i:03d}"
        docs.append(d)
    with open(salida, "w", encoding="utf-8") as f:
        for d in docs:
            f.write(json.dumps(d, ensure_ascii=False) + "\n")
    conteo: dict[str, int] = {}
    for d in docs:
        for _, _, t in d["spans"]:
            conteo[t] = conteo.get(t, 0) + 1
    print("documentos:", len(docs), "spans por tipo:", dict(sorted(conteo.items())))


if __name__ == "__main__":
    main()
