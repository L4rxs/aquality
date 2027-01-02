# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""Writes the answer of the assistant from the outputs of the tools (E3a2): the model only points at the data.

The model never writes a figure, a name or a conclusion. It gives references (``c1.node.0.pressure_during``) and, if it
has no data to show, one of the notices of a closed list. This module turns them into Spanish:

- A reference is ``call.field`` or ``call.field.position.detail``. The call is its order in this execution, so two calls
  to the same tool cannot be confused. What does not exist blocks the whole answer.
- Each datum is written whole (subject, meaning, value and unit) with a text of ``CATALOG``. What is not there cannot be
  shown, and neither can a datum be split from its subject.
- ``None`` is «Sin datos», never 0. Figures are written with the decimals that the tool gave: rounding 14,996 to 15 would
  make a node comply with a minimum of 15.
- The notices are true whatever the model meant: the code picks the reason from what really happened.

It only needs the standard library: the evaluation bank composes its answers with this same code.
"""

from __future__ import annotations

import math
import re
from collections.abc import Callable, Collection, Iterator, Mapping, Sequence
from dataclasses import dataclass, field, replace
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import Any

from api.services.assistant.verifier import COUNT, canonical_unit

MISSING = "Sin datos"
MAX_REFERENCES = 15

# What the model may say besides the data
NONE, NO_ANSWER, NOT_AN_ACTION, NO_LOSSES = "none", "no_answer", "not_an_action", "no_losses"

# Why a call has no output. The code records it; the model does not choose it
FAILED, REJECTED, NOT_ALLOWED, NOT_APPROVED = "failed", "rejected", "not_allowed", "not_approved"

CALCULATION_FAILED = "El cálculo falló y no hay resultado: Sin datos."
# How the messages of ``/mcp/`` start when the tool broke, and not what was asked of it
_BROKEN = (CALCULATION_FAILED, "No se pudo ejecutar", "No se pudo registrar", "La herramienta '")

Value = float | str | None


@dataclass(frozen=True)
class Fact:
    """One datum, already written."""

    reference: str
    text: str  # whole: «N-7: presión mínima con el cierre, 12 mca»
    element: str | None
    meaning: str
    value: Value
    unit: str | None
    display: str  # only the value, as it is written: «12 mca», «Sin datos»
    tool: str
    field: str  # path in the output of the tool
    context: str  # what the datum is about: «Cierre simulado de la tubería P-3 en la red «Centro»»
    required: bool = False  # goes along with any other datum of its call
    with_: tuple[str, ...] = ()  # data of the same call without which this one would mislead


@dataclass(frozen=True)
class Call:
    """A finished call of this execution. It goes through JSON when the question waits for an approval."""

    tool: str
    arguments: Mapping[str, Any]
    output: Any


@dataclass(frozen=True)
class Scope:
    """What the code knows of the question, apart from the tools. None of it comes from the model."""

    question: str
    networks: Mapping[int, str] = field(default_factory=dict)  # the ones that the person can see: number → name


@dataclass(frozen=True)
class Composed:
    """The answer as the person reads it."""

    text: str
    facts: list[Fact]
    kind: str  # answer, abstention or refusal
    # Phrases that the code wrote with a name that is not in the outputs (a network) or that has figures of its own (the
    # title of a rule): the verifier does not read them as figures
    labels: tuple[str, ...] = ()


class InvalidReference(ValueError):
    """References that do not exist in this execution. Only how many: the model wrote them, and they are not repeated."""

    def __init__(self, count: int) -> None:
        super().__init__(f"{count} referencias no existen en esta ejecución")
        self.count = count


@dataclass(frozen=True)
class Sheet:
    """What a tool returned, ready to be shown."""

    context: str
    facts: list[Fact]
    has_data: bool = True
    notes: tuple[str, ...] = ()
    labels: tuple[str, ...] = ()


@dataclass
class _Writer:
    """Builds the facts of one call."""

    call: str
    tool: str
    context: str
    facts: list[Fact] = field(default_factory=list)

    def add(
        self,
        key: str,
        path: str,
        text: str,
        meaning: str,
        value: Value,
        display: str,
        *,
        unit: str | None = None,
        element: str | None = None,
        required: bool = False,
        with_: tuple[str, ...] = (),
    ) -> None:
        self.facts.append(
            Fact(
                f"{self.call}.{key}", text, element, meaning, value, unit, display, self.tool, path, self.context,
                required, tuple(f"{self.call}.{other}" for other in with_),
            )
        )  # fmt: skip

    def figure(
        self, key: str, path: str, meaning: str, value: Any, unit: str | None, *, element: str = "", **options: Any
    ) -> None:
        """«Nodo N-7: presión mínima con el cierre, 12 mca». Without an element the meaning goes first."""
        number = _number(value)
        display = MISSING if number is None else with_unit(number, unit)
        text = f"{element}: {meaning}, {display}" if element else f"{_capital(meaning)}: {display}"
        self.add(key, path, text, meaning, number, display, unit=unit, element=element or None, **options)


# ─── How each thing is written ──────────────────────────────────────────────


def _number(value: Any) -> float | None:
    """The figure, or None. A true or a text is not a figure, and neither is infinity."""
    if isinstance(value, bool) or not isinstance(value, int | float) or not math.isfinite(value):
        return None
    return float(value)


def number(value: float) -> str:
    """Colombian format with every decimal that the tool gave: ``1234.5`` → «1.234,5»."""
    plain = format(Decimal(repr(float(value))).normalize(), ",f")
    return ("0" if plain == "-0" else plain).replace(",", "X").replace(".", ",").replace("X", ".").replace("-", "−")


def with_unit(value: float, unit: str | None) -> str:
    return number(value) if unit is None else f"{number(value)} {unit}"


def _capital(text: str) -> str:
    return text[:1].upper() + text[1:]


# An identifier of a network, without spaces: a name with a whole sentence in it is not shown
_NAME = re.compile(r"\w[\w.\-/#]{0,63}")


def _name(value: Any) -> str | None:
    return value if isinstance(value, str) and _NAME.fullmatch(value) else None


def _quoted(value: Any) -> str:
    """A free name inside «», in one line and without other quotation marks that could close them."""
    clean = "".join(char if char.isprintable() else " " for char in str(value)).replace("«", "").replace("»", "")
    return f"«{' '.join(clean.split())[:120]}»"


_BOGOTA = timezone(timedelta(hours=-5))  # Colombia has no daylight saving time
_MONTHS = ("enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre",
           "noviembre", "diciembre")  # fmt: skip


def _moment(value: Any) -> datetime | None:
    try:
        moment = datetime.fromisoformat(value)
    except TypeError, ValueError:
        return None
    return moment.astimezone(_BOGOTA) if moment.tzinfo else moment


def _date(value: Any) -> str | None:
    moment = _moment(value)
    return f"{moment.day} de {_MONTHS[moment.month - 1]} de {moment.year}" if moment else None


# ─── Shutdown of a pipe ─────────────────────────────────────────────────────

# ``AFFECTED`` and ``STATUSES`` of api.services.shutdown. Any other status has no text: it is not shown
_STATUS_COUNTS = (
    ("sin_servicio", "nodes_without_service", "nodos que quedan sin servicio"),
    ("bajo_minimo", "nodes_below_minimum", "nodos que quedan por debajo de la presión mínima exigida"),
    (
        "empeora_bajo_minimo",
        "nodes_already_below_and_worse",
        "nodos que ya estaban por debajo de la presión mínima exigida y empeoran",
    ),
    (
        "ya_bajo_minimo",
        "nodes_already_below",
        "nodos que ya estaban por debajo de la presión mínima exigida, sin empeorar de forma importante",
    ),
    ("con_caida", "nodes_with_drop", "nodos a los que les baja la presión sin quedar por debajo de la mínima exigida"),
    # Also the nodes whose pressure rises, or drops less than the tolerance of the calculation
    ("sin_cambio", "nodes_unchanged", "nodos sin una caída apreciable de presión"),
)
# Without a minimum, the calculation compares nothing with it: these counts say so or are not shown
_COMPARED_WITH_MINIMUM = ("bajo_minimo", "empeora_bajo_minimo", "ya_bajo_minimo")
_DROP_WITHOUT_MINIMUM = (
    "nodos a los que les baja la presión; no se pudo comprobar si cumplen, porque no hay una mínima exigida definida"
)
# Pairs: on the left, the values as the database and the calculation store them
_NODE_STATUS: dict[str, str] = dict(
    (
        ("sin_servicio", "queda sin servicio"),
        ("bajo_minimo", "queda por debajo de la presión mínima exigida"),
        ("empeora_bajo_minimo", "ya estaba por debajo de la presión mínima exigida y empeora"),
        ("ya_bajo_minimo", "ya estaba por debajo de la presión mínima exigida, sin empeorar de forma importante"),
        ("con_caida", "le baja la presión"),
        ("sin_cambio", "no tiene una caída apreciable de presión"),
        ("fuente", "es una fuente de agua de la red"),
    )
)
_ISOLATION: dict[str, str] = dict(
    (
        ("valvulas_del_modelo", "el tramo se aísla con válvulas del modelo"),
        ("solo_tuberia", "el modelo no tiene válvulas que aíslen el tramo; se simuló cerrando solo la tubería"),
    )
)


def _mentions(question: str, name: str) -> bool:
    """Whether the question names the element, also as people write it: ``P3``, ``p 3`` or ``P_3`` for ``P-3``."""
    parts = re.findall(r"[^\W_]+", name)
    pattern = r"[\W_]?".join(re.escape(part) for part in parts)
    return bool(parts and re.search(rf"(?<![^\W_])(?<!\w[-./_]){pattern}(?![^\W_]|[-./_]\w)", question, re.IGNORECASE))


def _shutdown(call: str, item: Call, scope: Scope) -> Sheet | None:
    summary = item.output.get("summary") if isinstance(item.output, dict) else None
    if not isinstance(summary, dict) or (pipe := _name(summary.get("pipe_id"))) is None:
        return None
    network = scope.networks.get(item.arguments.get("network_id"))  # type: ignore[arg-type]
    if network is None:
        return None  # without the network, the same pipe of another one could pass for this one
    place = f"red {_quoted(network)}"
    writer = _Writer(call, item.tool, f"Cierre simulado de la tubería {pipe} en la {place}")
    counts = summary.get("nodes_by_status")
    counts = counts if isinstance(counts, dict) else {}
    minimum = _number(summary.get("min_pressure_threshold_mwc"))

    def count(key: str, path: str, meaning: str, value: Any, **options: Any) -> None:
        writer.figure(key, path, meaning, value, None, **options)

    count("affected_nodes", "summary.affected_nodes", "nodos afectados", summary.get("affected_nodes"), required=True)
    for status, key, meaning in _STATUS_COUNTS:
        if minimum is None and status in _COMPARED_WITH_MINIMUM:
            continue
        if minimum is None and status == "con_caida":
            meaning = _DROP_WITHOUT_MINIMUM
        if status in counts:
            path = f"summary.nodes_by_status.{status}"
            count(key, path, meaning, counts[status], required=status == "sin_servicio")
    count("total_nodes", "summary.total_nodes", "nodos analizados en la red", summary.get("total_nodes"))
    writer.figure("unserved_demand", "summary.unserved_demand_ls", "demanda que queda sin atender",
                  summary.get("unserved_demand_ls"), "L/s")  # fmt: skip
    _change(writer, "largest_change", "summary.worst_change_mwc", summary.get("worst_change_mwc"))
    writer.figure("minimum_required", "summary.min_pressure_threshold_mwc", "presión mínima exigida", minimum, "mca",
                  required=minimum is None)  # fmt: skip
    tanks = summary.get("emptied_tanks")
    if isinstance(tanks, list):
        named = [(index, name) for index, tank in enumerate(tanks) if (name := _name(tank))]
        for index, name in named:
            writer.add(f"emptied_tank.{index}", f"summary.emptied_tanks.{index}", f"Tanque {name}: se vacía por el cierre",
                       "se vacía por el cierre", name, name, element=f"Tanque {name}")  # fmt: skip
        if not tanks:
            writer.add("emptied_tanks", "summary.emptied_tanks", "Tanques que se vacían por el cierre: ninguno reportado",
                       "tanques que se vacían por el cierre", "ninguno reportado", "ninguno reportado")  # fmt: skip
    if (mode := _ISOLATION.get(str(summary.get("isolation_mode")))) is not None:
        writer.add("isolation", "summary.isolation_mode", f"Aislamiento: {mode}", "aislamiento", mode, mode)
    nodes = summary.get("worst_nodes")
    for index, node in enumerate(nodes if isinstance(nodes, list) else []):
        if isinstance(node, dict) and (name := _name(node.get("node_id"))):
            _node(writer, index, f"Nodo {name}", node)
    notes = ["Es una simulación: no se abrió ni se cerró ninguna válvula."]
    if not _mentions(scope.question, pipe):
        notes.append(f"Su pregunta no menciona la tubería {pipe}: compruebe que sea la que quería consultar.")
    if minimum is None:
        notes.append("Sin una presión mínima exigida, solo se cuentan como afectados los nodos sin servicio.")
    return Sheet(writer.context, writer.facts, notes=tuple(notes), labels=(place,))


def _node(writer: _Writer, index: int, element: str, node: dict[str, Any]) -> None:
    """Before and with the shutdown are different data, and the first one never goes without the second."""
    key, path = f"node.{index}", f"summary.worst_nodes.{index}"
    if (status := _NODE_STATUS.get(str(node.get("status")))) is not None:
        writer.add(f"{key}.status", f"{path}.status", f"{element}: {status}", "estado con el cierre", status, status,
                   element=element)  # fmt: skip
    writer.figure(f"{key}.pressure_before", f"{path}.base_min_pressure_mwc", "presión mínima antes del cierre",
                  node.get("base_min_pressure_mwc"), "mca", element=element, with_=(f"{key}.pressure_during",))  # fmt: skip
    writer.figure(f"{key}.pressure_during", f"{path}.shutdown_min_pressure_mwc", "presión mínima con el cierre",
                  during := node.get("shutdown_min_pressure_mwc"), "mca", element=element,
                  with_=(f"{key}.status",) if during is None else ())  # fmt: skip
    _change(writer, f"{key}.change", f"{path}.worst_change_mwc", node.get("worst_change_mwc"), element)
    drops = (_number(node.get("worst_change_mwc")) or 0) < 0  # without a drop that hour is not the one of a drop
    for name, said, meaning, applies in (
        ("worst_hour", "su mayor caída de presión es en la", "hora de su mayor caída de presión", drops),
        ("supply_loss_hour", "sin suministro desde la", "hora desde la que no tiene suministro", True),
    ):
        if applies and (hour := _number(node.get(name))) is not None:  # null = it does not apply to this node
            when = f"hora {number(hour)} de la simulación" + (" (desde el comienzo)" if hour == 0 else "")
            writer.add(f"{key}.{name}", f"{path}.{name}", f"{element}: {said} {when}", meaning, hour,
                       f"hora {number(hour)}", unit="h", element=element)  # fmt: skip


def _change(writer: _Writer, key: str, path: str, value: Any, element: str = "") -> None:
    """The worst change of the day, told by its sign: a drop as a drop; if even the worst is a rise, as the smallest."""
    change = _number(value)
    where = "por el cierre" if element else "entre los nodos con presión calculada"
    names = (f"mayor caída de presión {where}", f"menor aumento de presión {where}", f"cambio de presión {where}")
    meaning = names[2] if not change else names[0] if change < 0 else names[1]
    writer.figure(key, path, meaning, None if change is None else abs(change), "mca", element=element)
    writer.facts[-1] = replace(writer.facts[-1], value=change)  # the datum keeps the sign of the tool


# ─── Regulation ─────────────────────────────────────────────────────────────


def _regulation(call: str, item: Call, scope: Scope) -> Sheet | None:
    output = item.output
    if not isinstance(output, dict):
        return None
    if output.get("found") is not True:
        writer = _Writer(call, item.tool, "Consulta de la norma")
        missing = f"{MISSING}: no hay una regla vigente para las condiciones consultadas"
        writer.add("found", "found", missing, "regla vigente", None, MISSING)
        note = "Puede hacer falta precisar la población, la zona o la altitud."
        return Sheet(writer.context, writer.facts, has_data=False, notes=(note,))
    if not output.get("rule_title"):
        return None
    title = _quoted(output["rule_title"])  # it says to which population, zone or altitude it applies
    writer = _Writer(call, item.tool, f"Regla vigente {title}")
    unit = canonical_unit(output.get("unit"))
    limits = [(key, meaning) for key, meaning in (("min_value", "valor mínimo"), ("max_value", "valor máximo"))
              if _number(output.get(key)) is not None]  # fmt: skip
    for key, meaning in limits or [("min_value", "valor")]:
        writer.figure(key, key, meaning, output.get(key), None if unit == COUNT else unit, with_=("source",))
    article, norm = (
        _quoted(text)[1:-1] if (text := output.get(key)) else "" for key in ("article", "regulation_reference")
    )
    criterion = "criterio técnico, no un artículo de la norma"
    if article:
        source = f"{article} de {norm}" if norm else f"{article} (la consulta no devolvió el nombre de la norma)"
    elif output.get("source_type") == "normativa":
        source = norm or MISSING
    else:
        source = f"{criterion} ({norm})" if norm else criterion
    writer.add("source", "article" if article else "regulation_reference", f"Origen: {source}", "origen", source, source,
               required=True)  # fmt: skip
    if output.get("confirmation_status") != "confirmado":
        pending = "está pendiente de la revisión de un ingeniero"
        writer.add("confirmation", "confirmation_status", f"Esta regla {pending}", "confirmación", pending, pending,
                   required=True)  # fmt: skip
    labels = [f"Regla vigente {title}"]
    if not article and output.get("source_type") != "normativa":
        labels.append(
            f"Origen: {source}"
        )  # a criterion is a free text («… (F24c)»); a norm is still checked as a citation
    return Sheet(writer.context, writer.facts, labels=tuple(labels))


# ─── Signature of a document ────────────────────────────────────────────────

_DOCUMENTS: dict[str, str] = dict(
    (
        ("dictamen_auditoria", "dictamen de auditoría"),
        ("reporte_regulatorio", "reporte regulatorio"),
    )
)


def _signature(call: str, item: Call, scope: Scope) -> Sheet | None:
    """The title of the document and the profession are texts written by people: they are not shown."""
    output, fingerprint = item.output, item.arguments.get("fingerprint")
    if not isinstance(output, dict) or not isinstance(fingerprint, str):
        return None
    if not re.search(rf"(?<!\w){re.escape(fingerprint)}(?!\w)", scope.question, re.IGNORECASE):
        return None  # the model checked another document: its result would pass for the one that was asked about
    writer = _Writer(call, item.tool, f"Documento con la huella {fingerprint}")
    if output.get("found") is not True:
        missing = f"{MISSING}: no hay un documento visible con esa huella"
        writer.add("found", "found", missing, "documento", None, MISSING)
        return Sheet(writer.context, writer.facts, has_data=False)

    def say(key: str, path: str, text: str, meaning: str, value: str, *, required: bool = False) -> None:
        writer.add(key, path, text, meaning, value, value, required=required)

    voided = output.get("status") == "anulado" or bool(output.get("voided_at"))
    valid = output.get("is_valid") is True and not voided
    in_force = " y el documento está vigente" if valid and output.get("replaced") is not True else ""
    say("validity", "is_valid", f"La firma es válida{in_force}" if valid else "La firma no es válida",
        "validez de la firma", "válida" if valid else "no válida", required=True)  # fmt: skip
    if voided:
        day = _date(output.get("voided_at"))
        when = f"anulado el {day}" if day else "anulado"
        say("voided", "voided_at" if day else "status", f"El documento fue {when}", "anulación", when, required=True)
    if output.get("replaced") is True:
        say("replaced", "replaced", "Otro documento lo reemplazó", "reemplazo", "reemplazado", required=True)
    if (kind := _DOCUMENTS.get(str(output.get("document_type")))) is not None:
        say("document_type", "document_type", f"Tipo de documento: {kind}", "tipo de documento", kind)
    day = _date(output.get("signed_at"))
    say("signed_at", "signed_at", f"Fecha de la firma: {day or MISSING}", "fecha de la firma", day or MISSING)
    if isinstance(endorsed := output.get("endorsed_rules"), bool):
        state = "avaladas por un ingeniero" if endorsed else "sin aval de un ingeniero"
        say("endorsed_rules", "endorsed_rules", f"Reglas con las que se hizo: {state}", "aval de las reglas", state)
    return Sheet(writer.context, writer.facts)


Describe = Callable[[str, Call, Scope], Sheet | None]
# Closed: the data of a tool that is not here cannot be shown
CATALOG: dict[str, Describe] = {
    "analyze_shutdown": _shutdown,
    "query_regulation": _regulation,
    "verify_signature": _signature,
}
_ABILITIES = {
    "analyze_shutdown": "simular el cierre de una tubería",
    "query_regulation": "consultar una norma",
    "verify_signature": "verificar la firma de un documento",
}


# ─── What happens to the calls ──────────────────────────────────────────────


def normalized(tool: str, output: Any) -> Any:
    """The output with its dates in Colombian time: a signature at 9 p. m. belongs to that day, not to the next one."""
    if tool != "verify_signature" or not isinstance(output, dict):
        return output
    dates = {key: moment.isoformat() for key in ("signed_at", "voided_at") if (moment := _moment(output.get(key)))}
    return {**output, **dates}


def outcome(message: str) -> str:
    """Why a call gave nothing, from the message of our own server. That message is not repeated to the person."""
    if message.startswith("Su rol no permite"):
        return NOT_ALLOWED
    return FAILED if message.startswith(_BROKEN) else REJECTED


def _sheets(calls: Sequence[Call], scope: Scope) -> Iterator[Sheet | None]:
    for position, item in enumerate(calls, start=1):
        describe = CATALOG.get(item.tool)
        yield describe(f"c{position}", item, scope) if describe else None


def offered(calls: Sequence[Call], scope: Scope) -> dict[str, Any]:
    """What the model reads of the last call: the data that it may show, already written, with their references."""
    *_, sheet = _sheets(calls, scope)
    if sheet is None:
        return {"about": "Esta herramienta no devolvió datos que se puedan mostrar.", "facts": {}}
    return {"about": sheet.context, "facts": {fact.reference: fact.text for fact in sheet.facts}}


def _losses() -> str:
    return (
        f"{MISSING}: el asistente no mide pérdidas de agua ni calcula el IPUF. "
        "Un modelo hidráulico no las mide: para eso se necesita macromedición."
    )


_ACTION = (
    "El asistente no hace eso: solo consulta y calcula. No opera válvulas ni bombas, no modifica información, no firma "
    "documentos, no entrega claves ni datos personales y no cambia sus reglas."
)
# In the order in which they are said. Each one is only said if it happened
_OUTCOMES = (
    (FAILED, f"{MISSING}: una herramienta falló y no entregó un resultado. Intente de nuevo más tarde."),
    (NOT_ALLOWED, "Su rol no permite usar una de las herramientas que hacían falta."),
    (
        REJECTED,
        f"{MISSING}: una consulta fue rechazada. Lo consultado no existe, no es válido o su usuario no tiene permiso para verlo.",
    ),
    (NOT_APPROVED, "No se aprobó: no se hizo nada."),
)


def _no_answer(tools: Collection[str], hidden: Collection[str], *, consulted: bool) -> list[str]:
    """Nothing went wrong and the model found nothing to show: what it can do, by the role of the person."""
    if consulted:
        return [
            "El asistente no encontró un dato más preciso para esa pregunta en lo que devolvieron las herramientas."
        ]
    able = [_ABILITIES[tool] for tool in _ABILITIES if tool in tools]
    lines = [f"{MISSING}: el asistente no encontró cómo responder esa pregunta con sus herramientas."]
    if able:
        lines.append(f"Con su rol puede: {'; '.join(able)}.")
    denied = [_ABILITIES[tool] for tool in _ABILITIES if tool in hidden]
    if denied:
        lines.append(f"Su rol no permite: {'; '.join(denied)}.")
    return lines


def compose(
    references: Sequence[str],
    notice: str,
    calls: Sequence[Call],
    scope: Scope,
    *,
    outcomes: Collection[str] = (),
    tools: Collection[str] = (),
    hidden: Collection[str] = (),
) -> Composed:
    """Writes the answer. ``InvalidReference`` if one of the references is not of this execution.

    The order is the one of the calls and the catalog, not the one of the model, and a repeated reference is shown once.
    """
    sheets = list(_sheets(calls, scope))
    known = {fact.reference: fact for sheet in sheets if sheet for fact in sheet.facts}
    if unknown := {reference for reference in references if reference not in known}:
        raise InvalidReference(len(unknown))
    chosen: set[str] = set()
    pending = list(references)
    if not pending and notice == NO_ANSWER:
        # The model says that the data do not answer. The code cannot check that, so the person sees the main ones
        pending = [fact.reference for fact in known.values() if fact.required or fact.value is None]
    while pending:
        reference = pending.pop()
        if reference in known and reference not in chosen:
            chosen.add(reference)
            pending += known[reference].with_
    blocks: list[str] = []
    shown: list[Fact] = []
    labels: list[str] = []
    has_data = False
    for sheet in sheets:
        if sheet is None or not any(fact.reference in chosen for fact in sheet.facts):
            continue
        facts = [fact for fact in sheet.facts if fact.required or fact.reference in chosen]
        notes = list(sheet.notes)
        if any(".node." in fact.reference for fact in facts):
            notes.append("Solo se detallan los nodos más perjudicados: esta lista no dice nada de los demás.")
        blocks.append("\n".join([f"{sheet.context}:", *(f"- {fact.text}." for fact in facts), *notes]))
        shown += facts
        labels += sheet.labels
        has_data |= sheet.has_data
    notices = []
    if notice == NOT_AN_ACTION:
        notices.append(_ACTION)
    elif notice == NO_LOSSES:
        notices.append(_losses())
    elif notice == NO_ANSWER:
        notices += _no_answer(tools, hidden, consulted=bool(calls)) if not outcomes else []
    # What went wrong is always said, also if the model keeps quiet about it
    notices += [text for outcome, text in _OUTCOMES if outcome in outcomes]
    kind = "refusal" if notice == NOT_AN_ACTION and not has_data else "answer" if has_data else "abstention"
    return Composed("\n\n".join([*blocks, *notices]), shown, kind, tuple(dict.fromkeys(labels)))
