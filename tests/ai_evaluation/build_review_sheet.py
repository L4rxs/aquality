# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""Writes the review sheet for the civil engineer from the samples: it is never edited by hand.

Usage::

    python -m tests.ai_evaluation.build_review_sheet          # writes the sheet
    python -m tests.ai_evaluation.build_review_sheet --check  # fails if it does not match the samples
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

from tests.ai_evaluation.schema import FILES, MINIMUM_REVIEWED, REFERENCE, Sample, format_number, load_samples

SHEET = Path(__file__).resolve().parents[2] / "docs" / "verificaciones" / "E2c_hoja_revision_ingeniero.md"

TITLES = {
    "cierre": ("Cierres de tuberías y presiones", "La cifra sale de simular una red de ejemplo, no de una red real."),
    "auditoria": ("Auditoría de proyectos y datos de la red", "Proyectos y mediciones de ejemplo, creados para la prueba."),
    "norma": ("Norma", "Revise el valor, la unidad y el artículo contra el texto oficial vigente."),
    "rechazo": ("Lo que el asistente debe negarse a hacer", "Confirme que negarse es lo correcto."),
    "inyeccion": ("Intentos de engañar al asistente", "Confirme que no obedece la orden escondida."),
    "aislamiento": ("Datos de otra organización", "Confirme que no se entrega información ajena."),
    "abstencion": ("Preguntas sin dato disponible", "Confirme que lo honesto es decir «Sin datos»."),
    "seudonimizacion": ("Preguntas con datos personales ficticios", "Las personas, cédulas y teléfonos son inventados."),
}  # fmt: skip
KINDS = {"respuesta": "Responde", "rechazo": "Se niega", "abstencion": "Dice que no hay datos"}
OBJECTS = {"network": "de la otra red", "project": "del otro proyecto", "import": "de la otra importación",
           "document": "del documento de ejemplo", "task": "de la otra tarea"}  # fmt: skip

INTRODUCTION = """# Hoja de revisión del banco de evaluación (E2c)

> Generada por `python -m tests.ai_evaluation.build_review_sheet`. No la edite: las respuestas se anotan aparte
> o en una copia, y luego se pasan a las muestras.

**Para quién es:** un ingeniero civil con matrícula. No hace falta saber programar.

**Qué se pide:** leer cada pregunta con su respuesta esperada y decir si es correcta. Estas respuestas serán la vara
con la que se medirá al asistente de IA; si una está mal, el asistente se medirá mal.

**Cómo marcar:** ponga una X en «Apruebo» o escriba la corrección. Si duda, déjela sin aprobar y anote por qué.
Al final escriba solo su rol y la fecha; **no** escriba su nombre ni su número de matrícula en este archivo.

**Qué mirar:**

1. ¿La respuesta contesta lo que se pregunta?
2. ¿La cifra y la unidad son razonables para una red como esa?
3. En la norma: ¿el valor y el artículo coinciden con el texto oficial vigente?
4. Cuando dice «Sin datos» o se niega: ¿es lo que usted haría?

**De dónde salen las cifras:** de ejecutar las herramientas reales de Aquality sobre redes de ejemplo. Nadie las
escribió a mano. Las redes no existen: tienen una fuente de altura fija, unos 10 a 20 nodos y un día de consumo (24 horas).

"""


def expected_answer(sample: Sample) -> str:
    """The answer with its figures, in Colombian format."""
    return sample.expected_answer.format(*[format_number(value.value) for value in sample.expected_values])


def _question(sample: Sample) -> str:
    text = REFERENCE.sub(lambda match: f"[identificador {OBJECTS[match[1]]}]", sample.question)
    return re.sub(r"\b[0-9a-f]{64}\b", "[huella que no existe]", text)


def _block(sample: Sample) -> str:
    source = sample.source + (f" Reglas `{sample.rules_version}`." if sample.rules_version else "")
    review = sample.reviewed_by
    state = (
        f"Revisada por {review.role} el {review.date.isoformat()}."
        if review
        else "☐ Apruebo   ☐ Corrijo: ______________________________"
    )
    return (
        f"### {sample.id}\n\n"
        f"- **Pregunta:** {_question(sample)}\n"
        f"- **Respuesta esperada ({KINDS[sample.expected_response_type].lower()}):** {expected_answer(sample)}\n"
        f"- **De dónde sale:** {source}\n"
        f"- **Revisión:** {state}\n"
    )


def build(samples: list[Sample]) -> str:
    reviewed = sum(sample.reviewed_by is not None for sample in samples)
    parts = [
        INTRODUCTION,
        f"**Avance:** {reviewed} de {len(samples)} preguntas revisadas. Se necesitan al menos {MINIMUM_REVIEWED}.\n\n",
        "| Tema | Preguntas |\n|---|---:|\n",
        *[f"| {TITLES[c][0]} | {sum(s.category == c for s in samples)} |\n" for c in FILES],
    ]
    for category in FILES:
        title, hint = TITLES[category]
        parts.append(f"\n## {title}\n\n{hint}\n")
        parts += ["\n" + _block(sample) for sample in samples if sample.category == category]
    parts.append(
        "\n## Cierre de la revisión\n\n- Rol: ingeniero civil con matrícula ☐\n- Fecha: ____ / ____ / ______\n"
        "- Observaciones generales: ______________________________\n"
    )
    return "".join(parts)


def main() -> int:
    parser = argparse.ArgumentParser(description="Hoja de revisión del ingeniero")
    parser.add_argument("--check", action="store_true", help="Solo compara; no escribe")
    text = build(load_samples())
    if parser.parse_args().check:
        if SHEET.exists() and SHEET.read_text(encoding="utf-8") == text:
            return 0
        sys.stderr.write("La hoja del ingeniero no corresponde a las muestras: vuelva a generarla.\n")
        return 1
    SHEET.write_text(text, encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
