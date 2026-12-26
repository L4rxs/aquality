# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
ServicioNormativo (F5): el único lector de `audit_rules`.

Todo umbral normativo u operativo de presión sale de aquí:

- la auditoría de proyectos (`api.services.auditoria`), que congela una copia
  de las reglas en cada dictamen;
- las alertas de la simulación (`epanet.simulator.check_alertas`);
- el análisis de cierre (`api.tasks.scenarios.analizar_cierre`);
- la semaforización de escenarios y la simulación previa del telecontrol;
- el clasificador de anomalías sobre telemetría (`api.tasks.ai_tasks`).

Reglas que usa:

- `P_MIN_DIN_*` (Res. 0330 de 2017, Art. 61): presión dinámica mínima según la
  población (`parametro='presion'`, `escenario='qmh'`).
- `P_MAX_EST` (Art. 62): presión estática máxima.
- `CAIDA_CRITICA_OPERACION` y `CAIDA_RIESGO_TELECONTROL` (`escenario='operacion'`,
  migración 025): caídas de presión de los escenarios y del telecontrol.
- `VALIDACION_DELTA_ADVERTENCIA` y `VALIDACION_DELTA_ALARMA` (`escenario='operacion'`,
  migración 026, F6): |medido − simulado| de la validación de campo (/campo,
  capa de confianza y resumen de campo). Antes, 2 y 5 mca fijos en el frontend.

Sin regla aplicable (sin población registrada, regla inactiva o sin valor) se
devuelve `valor=None` con una nota: nunca se supone un número.

Las vistas SQL que clasifican presiones (`network_min_pressure()` de la
migración 025) replican la misma selección; `tests/test_f05_ia_honesta.py`
comprueba que coinciden.

El acceso es SQLAlchemy Core con `text()`: `db` puede ser una `Session` o una
`Connection`.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy import text
from sqlalchemy.orm import Session

from api.core.column_lists import columns

# Ámbito de las reglas operativas (no se evalúan en la auditoría de proyectos).
ESCENARIO_OPERACION = "operacion"
CAIDA_CRITICA = "CAIDA_CRITICA_OPERACION"
CAIDA_RIESGO_TELECONTROL = "CAIDA_RIESGO_TELECONTROL"
P_MAX_EST = "P_MAX_EST"
VALIDACION_ADVERTENCIA = "VALIDACION_DELTA_ADVERTENCIA"
VALIDACION_ALARMA = "VALIDACION_DELTA_ALARMA"


def _f(v):
    return float(v) if v is not None else None


def _normalizar(fila) -> dict[str, Any]:
    d = dict(fila)
    d["valor_min"], d["valor_max"] = _f(d.get("valor_min")), _f(d.get("valor_max"))
    if d.get("actualizado_en") is not None and hasattr(d["actualizado_en"], "isoformat"):
        d["actualizado_en"] = d["actualizado_en"].isoformat()
    return d


def _nota(regla: dict) -> str:
    return f"{regla.get('norma_referencia') or ''} {regla.get('articulo') or ''}".strip()


def _aplica(regla: dict, poblacion: int | None, zona: str | None, altitud: float | None) -> bool:
    """La regla aplica a esa población, zona y altitud (un límite ``None`` no restringe)."""
    lo, hi = regla.get("poblacion_min"), regla.get("poblacion_max")
    if lo is not None or hi is not None:
        if poblacion is None or (lo is not None and poblacion < lo) or (hi is not None and poblacion > hi):
            return False
    if regla.get("zona") is not None and regla.get("zona") != zona:
        return False
    amin, amax = regla.get("altitud_min_m"), regla.get("altitud_max_m")
    if amin is not None or amax is not None:
        if (
            altitud is None
            or (amin is not None and altitud < float(amin))
            or (amax is not None and altitud >= float(amax))
        ):
            return False
    return True


def elegir_regla(
    reglas: dict[str, dict],
    parametro: str,
    escenario: str,
    *,
    poblacion: int | None = None,
    zona: str | None = None,
    altitud: float | None = None,
) -> dict | None:
    """
    Regla activa de ``parametro``/``escenario`` que aplica según población, zona y altitud (F27; función pura).

    La usan la auditoría (sobre la copia de reglas que congela en el dictamen) y
    `ServicioNormativo` (sobre las vigentes): hay una sola forma de elegirla.
    Si varias aplican, gana la más exigente: mayor ``valor_min`` o, si la regla
    es de máximo, menor ``valor_max``. Sin regla aplicable devuelve ``None``
    (nunca se supone un valor).
    """
    candidatas = [
        r
        for r in reglas.values()
        if r.get("parametro") == parametro
        and r.get("escenario") == escenario
        and r.get("activo", True)
        and _aplica(r, poblacion, zona, altitud)
    ]
    if not candidatas:
        return None

    def exigencia(r: dict) -> tuple:
        if r.get("valor_min") is not None:
            return (2, float(r["valor_min"]))
        if r.get("valor_max") is not None:
            return (1, -float(r["valor_max"]))
        return (0, 0.0)

    return max(candidatas, key=exigencia)


def elegir_presion_minima(reglas: dict[str, dict], poblacion: int | None) -> dict | None:
    """Regla del Art. 61 que aplica según la población (``None`` sin población)."""
    if poblacion is None:
        return None
    return elegir_regla(reglas, "presion", "qmh", poblacion=poblacion)


def _umbral(regla: dict | None, campo: str, sin_regla: str) -> dict[str, Any]:
    """{valor, regla, nota, estado} de una regla para un campo (valor_min/valor_max)."""
    if regla is None:
        return {"valor": None, "regla": None, "nota": sin_regla, "estado": None}
    valor = regla.get(campo)
    if valor is None:
        return {
            "valor": None,
            "regla": regla["codigo"],
            "estado": regla.get("estado_confirmacion"),
            "nota": f"La regla {regla['codigo']} no tiene valor definido en auditoria_reglas.",
        }
    return {
        "valor": float(valor),
        "regla": regla["codigo"],
        "estado": regla.get("estado_confirmacion"),
        "nota": _nota(regla),
    }


class ServicioNormativo:
    """Lector único de `audit_rules`. Una instancia por consulta o tarea."""

    def __init__(self, db: Session) -> None:
        self.db = db
        self._cache: dict[str, dict] | None = None

    # ── Lectura ──────────────────────────────────────────────────────────
    def reglas(self) -> dict[str, dict]:
        """Todas las reglas (panel "Reglas normativas"), por código."""
        if self._cache is None:
            filas = (
                self.db.execute(text(f"SELECT {columns('audit_rules')} FROM audit_rules ORDER BY id")).mappings().all()
            )
            self._cache = {f["codigo"]: _normalizar(f) for f in filas}
        return self._cache

    def reglas_auditoria(self) -> dict[str, dict]:
        """Reglas que evalúa y congela la auditoría de proyectos (sin las operativas)."""
        return {c: r for c, r in self.reglas().items() if r["escenario"] != ESCENARIO_OPERACION}

    def regla(self, codigo: str) -> dict | None:
        r = self.reglas().get(codigo)
        return r if r and r.get("activo", True) else None

    # ── Presiones ────────────────────────────────────────────────────────
    def presion_minima(self, poblacion: int | None) -> dict[str, Any]:
        """Presión dinámica mínima (Art. 61) según la población."""
        if poblacion is None:
            return {
                "valor": None,
                "regla": None,
                "estado": None,
                "nota": "La red no tiene población registrada: no se puede elegir la presión mínima de auditoria_reglas.",
            }
        return _umbral(
            elegir_presion_minima(self.reglas(), poblacion),
            "valor_min",
            "No hay regla activa de presión mínima en auditoria_reglas para esta población.",
        )

    def presion_maxima(self) -> dict[str, Any]:
        """Presión estática máxima (Art. 62)."""
        return _umbral(
            self.regla(P_MAX_EST), "valor_max", "No hay regla activa de presión máxima (P_MAX_EST) en auditoria_reglas."
        )

    def caida_critica(self) -> dict[str, Any]:
        """Caída de presión (mca, positiva) que se marca crítica en escenarios y telecontrol."""
        return _umbral(
            self.regla(CAIDA_CRITICA), "valor_max", f"No hay regla activa {CAIDA_CRITICA} en auditoria_reglas."
        )

    def caida_riesgo_telecontrol(self) -> dict[str, Any]:
        """Caída de presión (mca, positiva) que rechaza una orden de telecontrol."""
        return _umbral(
            self.regla(CAIDA_RIESGO_TELECONTROL),
            "valor_max",
            f"No hay regla activa {CAIDA_RIESGO_TELECONTROL} en auditoria_reglas.",
        )

    def umbrales_validacion(self) -> dict[str, dict[str, Any]]:
        """|medido − simulado| (mca) que se marca ▲ (advertencia) y ■ (alarma) en la validación de campo."""
        return {
            "advertencia": _umbral(
                self.regla(VALIDACION_ADVERTENCIA),
                "valor_max",
                f"No hay regla activa {VALIDACION_ADVERTENCIA} en auditoria_reglas.",
            ),
            "alarma": _umbral(
                self.regla(VALIDACION_ALARMA),
                "valor_max",
                f"No hay regla activa {VALIDACION_ALARMA} en auditoria_reglas.",
            ),
        }

    # ── Por red ──────────────────────────────────────────────────────────
    def poblacion_red(self, red_id: int) -> int | None:
        fila = self.db.execute(
            text("SELECT population AS poblacion FROM networks WHERE id = :id"), {"id": red_id}
        ).first()
        return int(fila[0]) if fila and fila[0] is not None else None

    def umbrales_presion_red(self, red_id: int) -> dict[str, dict[str, Any]]:
        """Presión mínima (según la población de la red) y máxima vigentes."""
        return {"minima": self.presion_minima(self.poblacion_red(red_id)), "maxima": self.presion_maxima()}
