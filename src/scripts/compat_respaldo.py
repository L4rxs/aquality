# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
Compatibilidad de un respaldo con este código (F9). Lo usa `scripts/restore.sh`
en el host, antes de tocar nada; solo usa la biblioteca estándar.

- Respaldo con Alembic (`alembic_version` en el manifiesto): la revisión debe
  existir en alembic/versions de este código.
- Respaldo anterior a F9 (sin `alembic_version`): los archivos de la cadena
  legada registrados (`migraciones`) deben estar en sql/legacy/. Al arrancar,
  el `init` completa lo que falte, estampa la base y la lleva a head.

Uso: python3 compat_respaldo.py <manifiesto.json> <raíz del repositorio>
Imprime lo desconocido separado por espacios (vacío si es compatible) y, en la
segunda línea, "alembic" o "legado" según el tipo de respaldo.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path
from typing import Any


def revisiones(raiz: Path) -> set[str]:
    """Revisiones declaradas en alembic/versions (`revision = "..."`)."""
    salida: set[str] = set()
    for archivo in (raiz / "alembic" / "versions").glob("*.py"):
        salida.update(re.findall(r'^revision\s*=\s*["\']([^"\']+)["\']', archivo.read_text(encoding="utf-8"), re.M))
    return salida


def desconocidas(manifiesto: dict[str, Any], raiz: Path) -> tuple[list[str], str]:
    faltan: list[str] = []
    version = manifiesto.get("alembic_version")
    if version and version not in revisiones(raiz):
        faltan.append(f"alembic:{version}")
    legado = {p.name for p in (raiz / "sql" / "legacy").glob("*.sql")}
    faltan += sorted(set(manifiesto.get("migraciones") or []) - legado)
    return faltan, ("alembic" if version else "legado")


def main() -> int:
    from api.core import rls

    rls.usar_por_defecto(rls.SISTEMA)  # F13: herramienta del operador, recorre todas las organizaciones
    if len(sys.argv) != 3:
        print(__doc__, file=sys.stderr)
        return 2
    manifiesto = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    faltan, tipo = desconocidas(manifiesto, Path(sys.argv[2]))
    print(" ".join(faltan))
    print(tipo)
    return 0


if __name__ == "__main__":
    sys.exit(main())
