# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""Takes the reference figures of the samples from the real tools; nobody types them.

It calls the expected tools with the expected arguments and stores what they return in the JSONL files, with
the version of the rules and of the hydraulic model. A sample whose reference changes loses its review: the
engineer approved another answer.

Usage, with the environment of ``run_ci.sh`` up (``run_ci.sh --record``)::

    python -m tests.ai_evaluation.record_references --socket /run/api.sock < session.json
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from pathlib import Path
from typing import Any

from tests.ai_evaluation.schema import (
    CONTROLS,
    DATASETS,
    FILES,
    NegativeControl,
    References,
    Sample,
    dump_line,
    expected_calls,
    field_at,
    resolve,
)
from tests.ai_evaluation.tool_client import TASK_STATUS, ToolClient, open_clients


async def outputs_of(
    sample: Sample, clients: dict[str, ToolClient], references: References
) -> dict[str, dict[str, Any]]:
    """Output of each expected tool, following the tasks they launch."""
    client = clients[sample.session_organization]
    outputs = {}
    for name in sample.expected_tools:
        if name == TASK_STATUS:
            continue
        # With several calls, the reference figures are those of the first one
        outputs[name] = await client.call(name, resolve(expected_calls(sample, name)[0], references))
        if outputs[name].get("poll_with"):
            outputs[TASK_STATUS] = await client.call(TASK_STATUS, {"task_id": outputs[name]["task_id"]})
    return outputs


def with_references(sample: Sample, outputs: dict[str, dict[str, Any]]) -> Sample:
    """The sample with the figures, the rules and the model of those outputs."""
    data = sample.model_dump(mode="json")
    for expected in data["expected_values"]:
        expected["value"] = float(field_at(outputs[expected["tool"]], expected["field"]))
    for output in outputs.values():
        provenance = output.get("provenance") or {}
        data["rules_version"] = provenance.get("rules_version") or data["rules_version"]
        data["model_sha256"] = provenance.get("model_sha256") or data["model_sha256"]
    if data["expected_values"] != sample.model_dump(mode="json")["expected_values"]:
        data["reviewed_by"] = None
    return type(sample).model_validate(data)


async def record(session: dict[str, Any], socket_path: str) -> int:
    changed = 0
    files: list[tuple[Path, type[Sample]]] = [(DATASETS / name, Sample) for name, _ in FILES.values()]
    files.append((CONTROLS, NegativeControl))
    async with open_clients(socket_path, session["tokens"]) as clients:
        for path, model in files:
            samples = [model.model_validate_json(line) for line in path.read_text(encoding="utf-8").splitlines()]
            updated = []
            for sample in samples:
                needs = bool(sample.expected_values)
                outputs = await outputs_of(sample, clients, session["references"]) if needs else {}
                updated.append(with_references(sample, outputs) if needs else sample)
            changed += sum(before != after for before, after in zip(samples, updated, strict=True))
            path.write_text("".join(dump_line(sample) + "\n" for sample in updated), encoding="utf-8")
    return changed


def main() -> int:
    parser = argparse.ArgumentParser(description="Toma las referencias del banco de las herramientas reales")
    parser.add_argument("--socket", required=True)
    changed = asyncio.run(record(json.load(sys.stdin), parser.parse_args().socket))
    sys.stdout.write(f"Muestras con referencia actualizada: {changed}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
