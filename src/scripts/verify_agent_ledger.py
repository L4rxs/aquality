# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""End-to-end verification CLI for the chained agent ledger (``agent_ledger``).

Usage::

    PYTHONPATH=src:. python -m scripts.verify_agent_ledger
    PYTHONPATH=src:. python -m scripts.verify_agent_ledger --organization-id 1
    PYTHONPATH=src:. python -m scripts.verify_agent_ledger --save-anchor /tmp/anchor.json
    PYTHONPATH=src:. python -m scripts.verify_agent_ledger --anchor /tmp/anchor.json

Exit code 0 if the chain is intact across all checked organizations; exit code 1 if any gap,
broken link, hash mismatch, head mismatch or external anchor divergence is detected.

Limitation (``G-REG-09``): without ``--anchor``, a PostgreSQL superuser with full database control
could rewrite an organization's entire chain from position 1 and recompute every fingerprint
undetected. Comparing against an external anchor stored in immutable object storage or outside the
database host closes that gap.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from api.core.database import system_session
from api.services import agent_ledger


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Verifica la integridad de la cadena SHA-256 del registro de agentes (agent_ledger)."
    )
    parser.add_argument(
        "--organization-id",
        type=int,
        default=None,
        help="Verificar solo una organización (por defecto verifica todas).",
    )
    parser.add_argument(
        "--anchor",
        type=Path,
        default=None,
        help="Archivo JSON con un ancla externa guardada previamente.",
    )
    parser.add_argument(
        "--save-anchor",
        type=Path,
        default=None,
        help="Guardar el ancla externa actual en el archivo JSON indicado (solo si la verificación pasa).",
    )
    parser.add_argument(
        "--json",
        dest="as_json",
        action="store_true",
        help="Imprimir el informe completo en formato JSON.",
    )
    args = parser.parse_args(argv)

    anchor_data = None
    if args.anchor is not None:
        try:
            anchor_data = json.loads(args.anchor.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError, ValueError) as exc:
            sys.stderr.write(f"No se pudo leer el ancla externa {args.anchor}: {exc}\n")
            return 1

    with system_session() as db:
        report = agent_ledger.verify(db, organization_id=args.organization_id, anchor=anchor_data)
        anchor_out = (
            agent_ledger.export_anchor(db, organization_id=args.organization_id)
            if (args.save_anchor is not None and report.ok)
            else None
        )

    if args.save_anchor is not None and report.ok and anchor_out is not None:
        args.save_anchor.parent.mkdir(parents=True, exist_ok=True)
        args.save_anchor.write_text(
            json.dumps(anchor_out, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )

    if args.as_json:
        sys.stdout.write(json.dumps(report.as_dict(), ensure_ascii=False, indent=2) + "\n")
    elif report.ok:
        sys.stdout.write(
            f"OK: cadena íntegra ({report.checked_organizations} organizaciones, {report.total_rows} filas).\n"
        )
    else:
        sys.stderr.write(
            f"FALLO: se encontraron {len(report.issues)} inconsistencias en agent_ledger "
            f"({report.checked_organizations} organizaciones, {report.total_rows} filas):\n"
        )
        for issue in report.issues:
            sys.stderr.write(
                f"  - org={issue.organization_id} pos={issue.chain_position} id={issue.row_id}: {issue.problem}\n"
            )

    return 0 if report.ok else 1


if __name__ == "__main__":
    sys.exit(main())
