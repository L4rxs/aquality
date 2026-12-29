# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
RegulatoryService (F5): the only reader of `audit_rules`.

Every regulatory or operational pressure threshold comes from here:

- the project audit (`api.services.audit`), which freezes a copy of the rules in each opinion;
- the simulation alerts (`epanet.simulator.check_alerts`);
- the shutdown analysis (`api.tasks.scenarios.analyze_shutdown`);
- the traffic light of the scenarios and the pre-simulation of the remote control;
- the anomaly classifier on telemetry (`api.tasks.ai_tasks`).

Rules it uses:

- `P_MIN_DIN_*` (Res. 0330 de 2017, art. 61): minimum dynamic pressure for the population
  (parameter 'presion', scenario 'qmh').
- `P_MAX_EST` (art. 62): maximum static pressure.
- `CAIDA_CRITICA_OPERACION` and `CAIDA_RIESGO_TELECONTROL` (scenario 'operacion', migration
  025): pressure drops of the scenarios and the remote control.
- `VALIDACION_DELTA_ADVERTENCIA` and `VALIDACION_DELTA_ALARMA` (scenario 'operacion',
  migration 026, F6): |measured − simulated| of the field validation (/field, confidence
  layer and field summary). They used to be fixed at 2 and 5 mwc in the frontend.
- `DESVIACION_TELEMETRIA_PCT` (scenario 'operacion', E1b): percentage between the measured and the
  simulated pressure that raises the alert of `api.tasks.telemetry_tasks`. It used to be fixed at 15 %.
- `CUSUM_K`, `CUSUM_H`, `CUSUM_H_RESIDUO`, `MNF_VENTANA` and `MNF_HORAS_MIN` (scenario 'operacion', E1b): leak
  detection (`api.services.analytics.rules`).

Without an applicable rule (no population recorded, inactive rule or no value) it returns
`valor=None` with a note: a number is never assumed.

The SQL views that classify pressures (`network_min_pressure()` of migration 025) replicate
the same selection; the F5 tests check that they agree.

Access is SQLAlchemy Core with `text()`: `db` can be a `Session` or a `Connection`.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy import text
from sqlalchemy.orm import Session

from api.core.stored_json import RULE_STORED_KEYS

# Scope of the operational rules (not evaluated in the project audit).
OPERATING_SCENARIO = "operacion"
CRITICAL_DROP = "CAIDA_CRITICA_OPERACION"
REMOTE_CONTROL_RISK_DROP = "CAIDA_RIESGO_TELECONTROL"
P_MAX_EST = "P_MAX_EST"
VALIDATION_WARNING = "VALIDACION_DELTA_ADVERTENCIA"
VALIDATION_ALARM = "VALIDACION_DELTA_ALARMA"
TELEMETRY_DEVIATION = "DESVIACION_TELEMETRIA_PCT"


def _f(v):
    return float(v) if v is not None else None


def _normalize(row) -> dict[str, Any]:
    # The audit freezes these rules in the opinion and in its fingerprint: they keep the stored keys.
    d: dict[str, Any] = {RULE_STORED_KEYS.get(str(k), str(k)): v for k, v in dict(row).items()}
    d["valor_min"], d["valor_max"] = _f(d.get("valor_min")), _f(d.get("valor_max"))
    if d.get("actualizado_en") is not None and hasattr(d["actualizado_en"], "isoformat"):
        d["actualizado_en"] = d["actualizado_en"].isoformat()
    return d


def _note(rule: dict) -> str:
    return f"{rule.get('norma_referencia') or ''} {rule.get('articulo') or ''}".strip()


def _applies(rule: dict, population: int | None, zone: str | None, altitude: float | None) -> bool:
    """The rule applies to that population, zone and altitude (a ``None`` limit does not restrict)."""
    lo, hi = rule.get("poblacion_min"), rule.get("poblacion_max")
    if lo is not None or hi is not None:
        if population is None or (lo is not None and population < lo) or (hi is not None and population > hi):
            return False
    if rule.get("zona") is not None and rule.get("zona") != zone:
        return False
    amin, amax = rule.get("altitud_min_m"), rule.get("altitud_max_m")
    if amin is not None or amax is not None:
        if (
            altitude is None
            or (amin is not None and altitude < float(amin))
            or (amax is not None and altitude >= float(amax))
        ):
            return False
    return True


def choose_rule(
    rules: dict[str, dict],
    parameter: str,
    scenario: str,
    *,
    population: int | None = None,
    zone: str | None = None,
    altitude: float | None = None,
) -> dict | None:
    """
    Active rule of that parameter/scenario that applies for population, zone and altitude (F27; pure function).

    The audit (on the copy of rules it freezes in the opinion) and `RegulatoryService` (on the
    current ones) use it: there is only one way to choose it. If several apply, the strictest
    wins: the highest ``min_value`` or, for a maximum rule, the lowest ``max_value``. Without an
    applicable rule it returns ``None`` (a value is never assumed).
    """
    candidate_items = [
        r
        for r in rules.values()
        if r.get("parametro") == parameter
        and r.get("escenario") == scenario
        and r.get("activo", True)
        and _applies(r, population, zone, altitude)
    ]
    if not candidate_items:
        return None

    def requirement(r: dict) -> tuple:
        if r.get("valor_min") is not None:
            return (2, float(r["valor_min"]))
        if r.get("valor_max") is not None:
            return (1, -float(r["valor_max"]))
        return (0, 0.0)

    return max(candidate_items, key=requirement)


def choose_min_pressure(rules: dict[str, dict], population: int | None) -> dict | None:
    """Art. 61 rule that applies for the population (``None`` without population)."""
    if population is None:
        return None
    return choose_rule(rules, "presion", "qmh", population=population)


def _threshold(rule: dict | None, field: str, without_rule: str) -> dict[str, Any]:
    """{valor, regla, nota, estado} of a rule for a field (its minimum or maximum value)."""
    if rule is None:
        return {"valor": None, "regla": None, "nota": without_rule, "estado": None}
    value = rule.get(field)
    if value is None:
        return {
            "valor": None,
            "regla": rule["codigo"],
            "estado": rule.get("estado_confirmacion"),
            "nota": f"La regla {rule['codigo']} no tiene valor definido en las reglas de auditoría.",
        }
    return {
        "valor": float(value),
        "regla": rule["codigo"],
        "estado": rule.get("estado_confirmacion"),
        "nota": _note(rule),
    }


class RegulatoryService:
    """Only reader of `audit_rules`. One instance per query or task."""

    def __init__(self, db: Session) -> None:
        self.db = db
        self._cache: dict[str, dict] | None = None

    # ── Lectura ──────────────────────────────────────────────────────────
    def rules(self) -> dict[str, dict]:
        """Every rule (panel "Reglas normativas"), by code."""
        if self._cache is None:
            rows = self.db.execute(text("SELECT * FROM audit_rules ORDER BY id")).mappings().all()
            self._cache = {f["code"]: _normalize(f) for f in rows}
        return self._cache

    def audit_rules(self) -> dict[str, dict]:
        """Rules the project audit evaluates and freezes (without the operational ones)."""
        return {c: r for c, r in self.rules().items() if r["escenario"] != OPERATING_SCENARIO}

    def rule(self, code: str) -> dict | None:
        r = self.rules().get(code)
        return r if r and r.get("activo", True) else None

    # ── Presiones ────────────────────────────────────────────────────────
    def min_pressure(self, population: int | None) -> dict[str, Any]:
        """Minimum dynamic pressure (art. 61) for the population."""
        if population is None:
            return {
                "valor": None,
                "regla": None,
                "estado": None,
                "nota": "La red no tiene población registrada: no se puede elegir la presión mínima de las reglas de auditoría.",
            }
        return _threshold(
            choose_min_pressure(self.rules(), population),
            "valor_min",
            "No hay regla activa de presión mínima en las reglas de auditoría para esta población.",
        )

    def max_pressure(self) -> dict[str, Any]:
        """Maximum static pressure (art. 62)."""
        return _threshold(
            self.rule(P_MAX_EST),
            "valor_max",
            "No hay regla activa de presión máxima (P_MAX_EST) en las reglas de auditoría.",
        )

    def critical_drop(self) -> dict[str, Any]:
        """Pressure drop (mwc, positive) marked as critical in scenarios and remote control."""
        return _threshold(
            self.rule(CRITICAL_DROP), "valor_max", f"No hay regla activa {CRITICAL_DROP} en las reglas de auditoría."
        )

    def remote_control_risk_drop(self) -> dict[str, Any]:
        """Pressure drop (mwc, positive) that rejects a remote control order."""
        return _threshold(
            self.rule(REMOTE_CONTROL_RISK_DROP),
            "valor_max",
            f"No hay regla activa {REMOTE_CONTROL_RISK_DROP} en las reglas de auditoría.",
        )

    def validation_thresholds(self) -> dict[str, dict[str, Any]]:
        """|measured − simulated| (mwc) marked ▲ (warning) and ■ (alarm) in the field validation."""
        return {
            "advertencia": _threshold(
                self.rule(VALIDATION_WARNING),
                "valor_max",
                f"No hay regla activa {VALIDATION_WARNING} en las reglas de auditoría.",
            ),
            "alarma": _threshold(
                self.rule(VALIDATION_ALARM),
                "valor_max",
                f"No hay regla activa {VALIDATION_ALARM} en las reglas de auditoría.",
            ),
        }

    # ── Per network ──────────────────────────────────────────────────────
    def network_population(self, network_id: int) -> int | None:
        row = self.db.execute(text("SELECT population FROM networks WHERE id = :id"), {"id": network_id}).first()
        return int(row[0]) if row and row[0] is not None else None

    def network_pressure_thresholds(self, network_id: int) -> dict[str, dict[str, Any]]:
        """Current minimum pressure (for the network's population) and maximum pressure."""
        return {"minima": self.min_pressure(self.network_population(network_id)), "maxima": self.max_pressure()}
