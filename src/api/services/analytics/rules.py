# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
Rules of the leak detection (E1b), read from `audit_rules` through `RegulatoryService`.

No threshold lives in the code: a rule that does not exist, is inactive or has no usable value leaves its
method **without evaluating**, and `RuleUnavailable` carries the reason in Spanish.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from sqlalchemy.orm import Session

from api.services.regulatory import RegulatoryService

CUSUM_SLACK = "CUSUM_K"
CUSUM_LIMIT = "CUSUM_H"  # minimum night flow
CUSUM_RESIDUAL_LIMIT = "CUSUM_H_RESIDUO"  # difference with the model
NIGHT_WINDOW = "MNF_VENTANA"
NIGHT_HOURS = "MNF_HORAS_MIN"


class RuleUnavailable(ValueError):
    """The method cannot be evaluated; the text is the reason for people."""


def _rule(regulatory: RegulatoryService, code: str, *fields: str) -> dict[str, Any]:
    rule = regulatory.rule(code)
    if rule is None:
        raise RuleUnavailable(f"Sin evaluar: la regla {code} no existe o está inactiva")
    if any(rule[field] is None for field in fields):
        raise RuleUnavailable(f"Sin evaluar: la regla {code} no tiene valor")
    return rule


def _used(*rules: dict[str, Any]) -> list[dict[str, Any]]:
    """What the evidence keeps of each rule: its value and its version when it was used."""
    kept = ("codigo", "valor_min", "valor_max", "version", "estado_confirmacion")
    return [{key: rule[key] for key in kept} for rule in rules]


@dataclass(frozen=True)
class CusumRules:
    k: float
    h: float
    used: list[dict[str, Any]]


@dataclass(frozen=True)
class NightRules:
    start_hour: int
    end_hour: int
    min_hours: int
    used: list[dict[str, Any]]


def cusum_rules(db: Session, limit_code: str) -> CusumRules:
    """The slack is shared; each method has its own limit (`CUSUM_LIMIT` or `CUSUM_RESIDUAL_LIMIT`)."""
    regulatory = RegulatoryService(db)
    slack, limit = _rule(regulatory, CUSUM_SLACK, "valor_max"), _rule(regulatory, limit_code, "valor_max")
    if slack["valor_max"] < 0:
        raise RuleUnavailable(f"Sin evaluar: la regla {CUSUM_SLACK} no puede ser negativa")
    if limit["valor_max"] <= 0:
        raise RuleUnavailable(f"Sin evaluar: la regla {limit_code} debe ser mayor que cero")
    return CusumRules(slack["valor_max"], limit["valor_max"], _used(slack, limit))


def night_rules(db: Session) -> NightRules:
    regulatory = RegulatoryService(db)
    window = _rule(regulatory, NIGHT_WINDOW, "valor_min", "valor_max")
    hours = _rule(regulatory, NIGHT_HOURS, "valor_min")
    start, end, minimum = window["valor_min"], window["valor_max"], hours["valor_min"]
    if start % 1 or end % 1 or not 0 <= start < end <= 24:
        raise RuleUnavailable(
            f"Sin evaluar: la regla {NIGHT_WINDOW} debe tener horas enteras del mismo día, de menor a mayor"
        )
    if minimum % 1 or not 1 <= minimum <= end - start:
        raise RuleUnavailable(f"Sin evaluar: la regla {NIGHT_HOURS} no cabe en la ventana de {NIGHT_WINDOW}")
    return NightRules(int(start), int(end), int(minimum), _used(window, hours))
