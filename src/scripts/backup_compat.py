# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
Compatibility of a backup with this code (F9). `scripts/restore.sh` uses it on the
host, before touching anything; it only uses the standard library.

- Backup with Alembic (`alembic_version` in the manifest): the revision must exist in
  alembic/versions of this code.
- Backup from before F9 (no `alembic_version`): the recorded files of the legacy chain
  (`migraciones`) must be in sql/legacy/. On start-up, the `init` completes what is
  missing, stamps the database and takes it to head.

Usage: python3 backup_compat.py <manifiesto.json> <repository root>
It prints the unknown ones separated by spaces (empty if it is compatible) and, on the
second line, "alembic" or "legado" depending on the kind of backup.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path
from typing import Any


def revisions(root: Path) -> set[str]:
    """Revisions declared in alembic/versions (`revision = "..."`)."""
    output: set[str] = set()
    for file in (root / "alembic" / "versions").glob("*.py"):
        output.update(re.findall(r'^revision\s*=\s*["\']([^"\']+)["\']', file.read_text(encoding="utf-8"), re.M))
    return output


def unknown_items(manifest: dict[str, Any], root: Path) -> tuple[list[str], str]:
    missing: list[str] = []
    version = manifest.get("alembic_version")
    if version and version not in revisions(root):
        missing.append(f"alembic:{version}")
    legacy = {p.name for p in (root / "sql" / "legacy").glob("*.sql")}
    missing += sorted(set(manifest.get("migraciones") or []) - legacy)
    return missing, ("alembic" if version else "legado")


def main() -> int:
    if len(sys.argv) != 3:
        print("Uso: python3 backup_compat.py <manifiesto.json> <raíz del repositorio>", file=sys.stderr)
        return 2
    manifest = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    missing, kind = unknown_items(manifest, Path(sys.argv[2]))
    print(" ".join(missing))
    print(kind)
    return 0


if __name__ == "__main__":
    sys.exit(main())
