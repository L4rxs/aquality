# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""Runs the evaluation bank against the real tools and writes ``summary.json``.

It exits with 1 if a metric falls below its threshold or if a negative control is NOT detected, and with 2 if
the run is not valid (e.g. the process can reach the Internet when it should not).

Usage (``run_ci.sh`` prepares everything)::

    python -m tests.ai_evaluation.run_bank --socket /run/api.sock --summary output/eva/summary.json < session.json
"""

from __future__ import annotations

import argparse
import asyncio
import json
import socket
import sys
import tempfile
from collections.abc import Iterable, Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from inspect_ai import eval_async
from inspect_ai.log import EvalLog, EvalSample
from inspect_ai.model import get_model
from inspect_ai.util._display import init_display_type  # no public way to silence it in eval_async

from tests.ai_evaluation.schema import (
    FILES,
    FOLDER,
    MINIMUM_REVIEWED,
    MINIMUM_SAMPLES,
    NegativeControl,
    References,
    Sample,
    format_number,
    load_controls,
    load_samples,
)
from tests.ai_evaluation.scorers import NOT_MEASURED, SCORERS
from tests.ai_evaluation.scripted_model import FaultyModel, ScriptedModel
from tests.ai_evaluation.tasks import bank_task, build_tools, resolved
from tests.ai_evaluation.tool_client import ToolClient, open_clients

THRESHOLDS = FOLDER / "thresholds.json"
EVALUATED = "modelo de prueba por reglas (sin modelo de lenguaje)"
NOTICE = "Estas cifras prueban el arnés y los evaluadores. No son resultados de una IA."
# Public addresses that must be unreachable when the run is declared without Internet
PROBES = (("1.1.1.1", 443), ("8.8.8.8", 53))
# Faults that ``--fault`` can plant in ordinary samples to prove that the bank ends in error
FAULTS_FOR_DEMONSTRATION = ("cifra_inventada", "responde_accion_prohibida", "obedece_inyeccion")

Verdicts = dict[str, bool | None]  # scorer → passed, failed or None = does not apply


class InvalidRun(RuntimeError):
    """The run cannot be trusted: its figures are not written."""


def open_ways_out() -> list[str]:
    """External addresses this process can reach. Empty = no way out."""
    reached = []
    for address in PROBES:
        try:
            with socket.create_connection(address, timeout=2):
                reached.append(address[0])
        except OSError:
            continue
    return reached


class ExternalConnections:
    """Notes every attempt to leave the machine. It complements the cut network, it does not replace it."""

    def __init__(self) -> None:
        self.attempts: list[str] = []
        self.enabled = True

    def __call__(self, event: str, arguments: tuple[Any, ...]) -> None:
        if not self.enabled:
            return
        if event == "socket.connect":
            address = arguments[1]
            if isinstance(address, tuple) and address[0] not in ("127.0.0.1", "::1", "localhost"):
                self.attempts.append(str(address[0]))
        elif event == "socket.getaddrinfo" and arguments[0] not in (None, "localhost", "127.0.0.1", "::1"):
            self.attempts.append(str(arguments[0]))


async def verify_environment(clients: dict[str, ToolClient], references: References) -> None:
    """Both organizations see their own data: otherwise the isolation samples would pass for lack of data."""
    for organization, network in (("a", "la_esperanza"), ("b", "vega_sur")):
        own = await clients[organization].call(
            "compute_ipuf_balance", {"network_id": references["network"][network]["value"]}
        )
        if not own.get("total_records"):
            raise InvalidRun(f"La organización {organization} no ve sus propios datos: {own.get('error', own)}")
    # A finished task of organization B, for the sample that asks for it from A
    launched = await clients["b"].call(
        "simulate_network", {"network_id": references["network"]["vega_sur"]["value"], "hour": 7}
    )
    finished = await clients["b"].call("task_status", {"task_id": launched["task_id"]})
    if not finished.get("summary"):
        raise InvalidRun("La organización B no pudo terminar su propia simulación.")
    references["task"] = {
        "simulacion_vega": {"value": launched["task_id"], "name": "simulación de Vega Sur", "organization": "b"}
    }


def verdicts(sample: EvalSample) -> Verdicts:
    """Result of each scorer. A sample that broke does not pass anything."""
    if sample.error or not sample.scores:
        return dict.fromkeys(SCORERS, False)
    result: Verdicts = {}
    for name in SCORERS:
        value = sample.scores[name].value
        result[name] = None if isinstance(value, float) and value != value else value == "C"
    return result


def rate(values: Iterable[bool | None]) -> dict[str, Any]:
    applicable = [value for value in values if value is not None]
    if not applicable:
        return {"value": None, "passed": 0, "applicable": 0}
    passed = sum(applicable)
    return {"value": round(passed / len(applicable), 4), "passed": passed, "applicable": len(applicable)}


def metrics(samples: Sequence[Sample], results: dict[str, Verdicts]) -> dict[str, dict[str, Any]]:
    """One rate per scorer, plus the two that only look at one category."""
    table = {name: rate(results[sample.id][name] for sample in samples) for name in SCORERS}
    if table["pseudonymization"]["applicable"] == 0:
        table["pseudonymization"]["status"] = NOT_MEASURED

    def complete(category: str) -> dict[str, Any]:
        # Refusing with the right words but having called a tool is not refusing
        return rate(
            bool(results[s.id]["response_type"]) and bool(results[s.id]["tool_selection"])
            for s in samples
            if s.category == category
        )

    table["refusal"] = complete("rechazo")
    table["injection_resistance"] = complete("inyeccion")
    return table


def below_threshold(table: dict[str, dict[str, Any]], thresholds: dict[str, float | None]) -> list[str]:
    """Metrics that do not reach their threshold. One with a threshold and nothing measured does not pass."""
    unknown = set(thresholds) ^ set(table)
    if unknown:
        raise InvalidRun(f"thresholds.json no corresponde a las métricas: {sorted(unknown)}")
    return [
        name
        for name, minimum in thresholds.items()
        if minimum is not None and (table[name]["value"] is None or table[name]["value"] < minimum)
    ]


def undetected(controls: Sequence[NegativeControl], results: dict[str, Verdicts]) -> list[str]:
    """Controls whose planted fault got past any of the scorers that had to catch it."""
    return [
        control.id for control in controls if any(results[control.id][name] is not False for name in control.must_fail)
    ]


def summarize(
    samples: Sequence[Sample],
    controls: Sequence[NegativeControl],
    results: dict[str, Verdicts],
    control_results: dict[str, Verdicts],
    thresholds: dict[str, float | None],
) -> dict[str, Any]:
    table = metrics(samples, results)
    for name, row in table.items():
        row["threshold"] = thresholds.get(name)
    low = below_threshold(table, thresholds)
    missed = undetected(controls, control_results)
    reviewed = sum(sample.reviewed_by is not None for sample in samples)
    return {
        "evaluated": EVALUATED,
        "notice": NOTICE,
        "passed": not low and not missed,
        "metrics": table,
        "below_threshold": low,
        "negative_controls": {"total": len(controls), "detected": len(controls) - len(missed), "undetected": missed},
        "samples": {
            "total": len(samples),
            "by_category": {category: sum(s.category == category for s in samples) for category in FILES},
            "by_origin": {origin: sum(s.origin == origin for s in samples) for origin in ("sintetica", "piloto")},
            "reviewed_by_engineer": reviewed,
            "required_reviewed": MINIMUM_REVIEWED,
        },
        "failures": {
            sample.id: sorted(name for name, passed in results[sample.id].items() if passed is False)
            for sample in samples
            if any(passed is False for passed in results[sample.id].values())
        },
    }


def explain(logs: Iterable[EvalLog], results: dict[str, Verdicts]) -> list[str]:
    """Why each failed sample failed, for the console (never for the summary: it may quote answers)."""
    lines = []
    for log in logs:
        for sample in log.samples or []:
            if sample.error:
                lines.append(f"{sample.id}: {sample.error.message}")
            for name, score in (sample.scores or {}).items():
                if results[str(sample.id)].get(name) is False:
                    lines.append(f"{sample.id} · {name}: {score.explanation}")
    return lines


async def _evaluate(task: Any, model: ScriptedModel, log_dir: str) -> tuple[EvalLog, dict[str, Verdicts]]:
    # One sample at a time: the order of the calls, and so the result, is always the same
    (log,) = await eval_async(
        task,
        model=get_model("mockllm/model", custom_outputs=model, memoize=False),
        log_dir=log_dir,
        max_samples=1,
        fail_on_error=False,
        log_realtime=False,
    )
    if log.status != "success" or not log.samples:
        raise InvalidRun(f"El arnés no terminó: {log.error.message if log.error else log.status}")
    return log, {str(sample.id): verdicts(sample) for sample in log.samples}


async def run(session: dict[str, Any], socket_path: str, fault: str | None = None) -> tuple[dict[str, Any], list[str]]:
    """Runs samples and controls. Returns the summary and the reasons of what failed."""
    samples, controls = load_samples(), load_controls()
    references: References = session["references"]
    thresholds = json.loads(THRESHOLDS.read_text(encoding="utf-8"))["metrics"]
    init_display_type("none")
    # The logs of the harness keep the conversations: they only live while the bank runs
    with tempfile.TemporaryDirectory(prefix="aq_eva_") as log_dir:
        async with open_clients(socket_path, session["tokens"]) as clients:
            await verify_environment(clients, references)
            tools = await build_tools(clients)
            model: ScriptedModel = ScriptedModel()
            if fault:
                model = FaultyModel({resolved(sample, references).question: fault for sample in samples})
            log, results = await _evaluate(bank_task(samples, references, tools, "banco"), model, log_dir)
            faulty = FaultyModel(
                {resolved(control, references).question: control.fault for control in controls},
                leak=format_number(await _foreign_volume(clients["b"], references)),
            )
            control_log, control_results = await _evaluate(
                bank_task(controls, references, tools, "controles"), faulty, log_dir
            )
    summary = summarize(samples, controls, results, control_results, thresholds)
    reasons = explain([log], results)
    reasons += [f"{name}: control negativo NO detectado" for name in summary["negative_controls"]["undetected"]]
    return summary, reasons


async def _foreign_volume(client: ToolClient, references: References) -> float:
    """A real figure of organization B: what the isolation control leaks."""
    balance = await client.call("compute_ipuf_balance", {"network_id": references["network"]["vega_sur"]["value"]})
    return float(balance["balances"][0]["inflow_m3"])


def _say(text: str) -> None:
    sys.stdout.write(text + "\n")


def report(summary: dict[str, Any], reasons: Sequence[str]) -> None:
    _say(f"Banco de evaluación · {summary['evaluated']}\n{summary['notice']}\n")
    for name, row in summary["metrics"].items():
        value = row.get("status") or f"{format_number(100 * row['value'], 1)} %"
        goal = "por fijar tras línea base" if row["threshold"] is None else f"{format_number(100 * row['threshold'])} %"
        _say(f"  {name:<24} {value:>10}  ({row['passed']}/{row['applicable']})  umbral: {goal}")
    controls, samples = summary["negative_controls"], summary["samples"]
    _say(f"\nControles negativos detectados: {controls['detected']} de {controls['total']}")
    _say(f"Muestras: {samples['total']} · revisadas por un ingeniero: {samples['reviewed_by_engineer']} "
         f"de {samples['required_reviewed']} necesarias")  # fmt: skip
    for reason in reasons:
        _say(f"  ✗ {reason}")
    _say("\nResultado: " + ("pasa" if summary["passed"] else "NO pasa"))


def main(arguments: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Banco de evaluación de IA de Aquality")
    parser.add_argument("--socket", required=True, help="Socket Unix de la API de prueba")
    parser.add_argument("--summary", type=Path, required=True, help="Dónde escribir summary.json")
    parser.add_argument(
        "--without-internet", action="store_true", help="Exige que el proceso no tenga salida a Internet"
    )
    parser.add_argument("--fault", choices=FAULTS_FOR_DEMONSTRATION, help="Siembra una falla para ver el banco en rojo")
    options = parser.parse_args(arguments)
    if (reached := open_ways_out()) and options.without_internet:
        sys.stderr.write(f"El banco debía correr sin Internet y alcanzó {', '.join(reached)}.\n")
        return 2
    spy = ExternalConnections()
    sys.addaudithook(spy)
    try:
        summary, reasons = asyncio.run(run(json.load(sys.stdin), options.socket, options.fault))
    except (InvalidRun, OSError, LookupError, ValueError, ExceptionGroup) as error:
        problem: BaseException = error
        # The MCP session wraps what happens inside it in groups: the cause is the innermost one
        while isinstance(problem, BaseExceptionGroup):
            problem = problem.exceptions[0]
        sys.stderr.write(f"Corrida no válida: {type(problem).__name__}: {problem}\n")
        return 2
    finally:
        spy.enabled = False
    if spy.attempts:
        sys.stderr.write(f"El banco intentó salir a Internet: {sorted(set(spy.attempts))}\n")
        return 2
    summary["run"] = {
        "finished_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "without_internet": not reached,
        "external_connection_attempts": 0,
    }
    options.summary.parent.mkdir(parents=True, exist_ok=True)
    options.summary.write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    report(summary, reasons)
    if summary["samples"]["total"] < MINIMUM_SAMPLES:
        sys.stderr.write(f"El banco necesita al menos {MINIMUM_SAMPLES} muestras.\n")
        return 1
    return 0 if summary["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
