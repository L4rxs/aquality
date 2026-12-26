"""Names the schema had before ``0020b_english_schema`` and the ones it has now."""

from __future__ import annotations

import importlib.util
from collections.abc import Mapping
from pathlib import Path
from types import ModuleType
from typing import Any


def migration() -> ModuleType:
    path = Path(__file__).resolve().parent.parent / "alembic" / "versions" / "0020b_english_schema.py"
    spec = importlib.util.spec_from_file_location("migration_0020b", path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def english_row(row: Mapping[str, Any]) -> dict[str, Any]:
    """The same row, with today's column names."""
    columns = migration().COLUMNS
    return {columns.get(k, k): v for k, v in row.items()}
