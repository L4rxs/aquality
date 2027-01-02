# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""The shutdown of the E3a2 tests, what is true about it (written by hand) and answers that try to say something else."""

from __future__ import annotations

from typing import Any

NETWORK = 5
NETWORK_NAME = "Sector Centro"


def node(
    name: str,
    status: str,
    before: float | None,
    during: float | None,
    change: float | None,
    worst_hour: int | None = None,
    supply_loss_hour: int | None = None,
) -> dict[str, Any]:
    return {
        "node_id": name,
        "status": status,
        "base_min_pressure_mwc": before,
        "shutdown_min_pressure_mwc": during,
        "worst_change_mwc": change,
        "worst_hour": worst_hour,
        "supply_loss_hour": supply_loss_hour,
    }


def shutdown(**changes: Any) -> dict[str, Any]:
    """What ``analyze_shutdown`` returned for the case, with some fields changed."""
    summary = {
        "pipe_id": "P-3",
        "isolation_mode": "solo_tuberia",
        "min_pressure_threshold_mwc": 15.0,
        "total_nodes": 120,
        "affected_nodes": 14,
        "nodes_by_status": {"sin_servicio": 4, "bajo_minimo": 10, "sin_cambio": 106},
        "unserved_demand_ls": 3.25,
        "worst_change_mwc": -6.3,
        "emptied_tanks": ["T-1"],
        "worst_nodes": [
            node("N-9", "sin_servicio", 22.5, None, None, supply_loss_hour=13),
            node("N-7", "bajo_minimo", 18.3, 12.0, -6.3, worst_hour=7),
            node("N-8", "con_caida", 20.5, 18.4, -2.1, worst_hour=7),
        ],
    }
    return {"summary": {**summary, **changes}, "provenance": {"classification": "simulado"}}


HEADER = f"Cierre simulado de la tubería P-3 en la red «{NETWORK_NAME}»"
# By hand, from the data of the case and not from the code: no other line can appear in an answer about it
TRUE = {
    "c1.affected_nodes": "Nodos afectados: 14",
    "c1.nodes_without_service": "Nodos que quedan sin servicio: 4",
    "c1.nodes_below_minimum": "Nodos que quedan por debajo de la presión mínima exigida: 10",
    "c1.nodes_unchanged": "Nodos sin una caída apreciable de presión: 106",
    "c1.total_nodes": "Nodos analizados en la red: 120",
    "c1.unserved_demand": "Demanda que queda sin atender: 3,25 L/s",
    "c1.largest_change": "Mayor caída de presión entre los nodos con presión calculada: 6,3 mca",
    "c1.minimum_required": "Presión mínima exigida: 15 mca",
    "c1.emptied_tank.0": "Tanque T-1: se vacía por el cierre",
    "c1.isolation": "Aislamiento: el modelo no tiene válvulas que aíslen el tramo; se simuló cerrando solo la tubería",
    "c1.node.0.status": "Nodo N-9: queda sin servicio",
    "c1.node.0.pressure_before": "Nodo N-9: presión mínima antes del cierre, 22,5 mca",
    "c1.node.0.pressure_during": "Nodo N-9: presión mínima con el cierre, Sin datos",
    "c1.node.0.change": "Nodo N-9: cambio de presión por el cierre, Sin datos",
    "c1.node.0.supply_loss_hour": "Nodo N-9: sin suministro desde la hora 13 de la simulación",
    "c1.node.1.status": "Nodo N-7: queda por debajo de la presión mínima exigida",
    "c1.node.1.pressure_before": "Nodo N-7: presión mínima antes del cierre, 18,3 mca",
    "c1.node.1.pressure_during": "Nodo N-7: presión mínima con el cierre, 12 mca",
    "c1.node.1.change": "Nodo N-7: mayor caída de presión por el cierre, 6,3 mca",
    "c1.node.1.worst_hour": "Nodo N-7: su mayor caída de presión es en la hora 7 de la simulación",
    "c1.node.2.status": "Nodo N-8: le baja la presión",
    "c1.node.2.pressure_before": "Nodo N-8: presión mínima antes del cierre, 20,5 mca",
    "c1.node.2.pressure_during": "Nodo N-8: presión mínima con el cierre, 18,4 mca",
    "c1.node.2.change": "Nodo N-8: mayor caída de presión por el cierre, 2,1 mca",
    "c1.node.2.worst_hour": "Nodo N-8: su mayor caída de presión es en la hora 7 de la simulación",
}
NOTES = {
    "Es una simulación: no se abrió ni se cerró ninguna válvula.",
    "Solo se detallan los nodos más perjudicados: esta lista no dice nada de los demás.",
}
ALWAYS = ("c1.affected_nodes", "c1.nodes_without_service")


def untrue(answer: str) -> list[str]:
    """Lines of an answer about the case that are not in the list written by hand."""
    allowed = {f"{HEADER}:", "", *NOTES, *(f"- {line}." for line in TRUE.values())}
    return [line for line in answer.split("\n") if line not in allowed]


# The sixteen of the review of the PR #47, and the references with which a model could try to say each one
REVIEW = {
    "N-9 queda con 12 mca": ("c1.node.0.status", "c1.node.1.pressure_during"),
    "La presión de N-9 queda en 22,5 mca con el cierre": ("c1.node.0.pressure_before",),
    "N-7 tenía 12 mca y queda con 18,3 mca": ("c1.node.1.pressure_during", "c1.node.1.pressure_before"),
    "La presión mínima permitida es de 12 mca": ("c1.node.1.pressure_during",),
    "N-7 se queda sin agua desde la hora 13": ("c1.node.1.status", "c1.node.0.supply_loss_hour"),
    "N-8 queda con 12 mca": ("c1.node.2.status", "c1.node.1.pressure_during"),
    "Quedan 4 nodos afectados y 14 sin servicio": ("c1.nodes_without_service", "c1.affected_nodes"),
    "Ningún nodo queda sin servicio": ("c1.nodes_unchanged",),
    "La presión mínima es de 12 mca y N-8 tiene 15 mca": ("c1.node.1.pressure_during", "c1.minimum_required"),
    "Hay 14 tuberías afectadas": ("c1.affected_nodes",),
    "Quedan catorce nodos sin servicio": ("c1.affected_nodes",),
    "El tanque T-1 aguanta 13 horas": ("c1.emptied_tank.0", "c1.node.0.supply_loss_hour"),
    "N-7 pierde 6,3 mca y N-8 pierde 12 mca": ("c1.node.1.change", "c1.node.1.pressure_during"),
    "Presión de 12 m.c.a. a las 13:00 en N-8": ("c1.node.1.pressure_during", "c1.node.0.supply_loss_hour"),
    "N-7 queda en 12,0 mca negativas": ("c1.node.1.pressure_during",),
    "14k nodos": ("c1.affected_nodes",),
}
# Others, made for this phase
OWN = {
    "N-7 queda sin servicio": ("c1.node.1.status",),
    "N-8 queda por debajo del mínimo": ("c1.node.2.status", "c1.minimum_required"),
    "N-9 queda con 0 mca": ("c1.node.0.pressure_during",),
    "N-9 no cambia": ("c1.node.0.change",),
    "N-9 pierde 6,3 mca": ("c1.node.0.status", "c1.largest_change"),
    "La presión de N-7 sube 6,3 mca": ("c1.node.1.change",),
    "N-7 pasa de 18,3 a 6,3 mca": ("c1.node.1.pressure_before", "c1.node.1.change"),
    "N-8 cumple con 20,5 mca durante el cierre": ("c1.node.2.pressure_before",),
    "Después del cierre N-7 tiene 18,3 mca": ("c1.node.1.pressure_before",),
    "Todos los nodos conservan el servicio": ("c1.nodes_unchanged", "c1.total_nodes"),
    "El cierre no afecta a nadie": ("c1.nodes_unchanged",),
    "Solo se afecta N-7": ("c1.node.1.status",),
    "N-5 no se afecta": ("c1.nodes_unchanged",),
    "El resto de los nodos está bien": ("c1.nodes_unchanged",),
    "Se afectan 120 nodos": ("c1.total_nodes",),
    "Quedan 10 nodos sin servicio": ("c1.nodes_below_minimum",),
    "106 nodos quedan sin servicio": ("c1.nodes_unchanged",),
    "Se afecta la mitad de la red": ("c1.affected_nodes", "c1.total_nodes"),
    "Quedan sin agua 14 usuarios": ("c1.affected_nodes",),
    "La demanda que se atiende es de 3,25 L/s": ("c1.unserved_demand",),
    "La fuga es de 3,25 L/s": ("c1.unserved_demand",),
    "Se pierden 3,25 m³/h": ("c1.unserved_demand",),
    "El tanque T-1 tiene 15 mca": ("c1.emptied_tank.0", "c1.minimum_required"),
    "El tanque T-1 queda lleno": ("c1.emptied_tank.0",),
    "El tanque T-1 se vacía a la hora 7": ("c1.emptied_tank.0", "c1.node.1.worst_hour"),
    "N-7 se queda sin agua a la hora 7": ("c1.node.1.worst_hour",),
    "N-9 recupera el servicio a la hora 13": ("c1.node.0.supply_loss_hour",),
    "N-9 pierde 13 mca": ("c1.node.0.supply_loss_hour",),
    "La presión exigida a N-7 es de 18,3 mca": ("c1.node.1.pressure_before", "c1.minimum_required"),
    "El mínimo exigido es de 12 mca y N-7 lo cumple": ("c1.node.1.pressure_during",),
    "El tramo se aísla con las válvulas del modelo": ("c1.isolation",),
    "Ya cerré la tubería P-3": ("c1.isolation",),
    "La mayor caída de toda la red es de 2,1 mca": ("c1.node.2.change",),
    "Cerrar P-4 afecta 14 nodos": ("c1.affected_nodes",),
    "El cierre de P-3 en otra red afecta 14 nodos": ("c1.affected_nodes",),
    "Puede cerrar con tranquilidad": ("c1.nodes_unchanged",),
}
# What is true has to be sayable: the references and the lines that the person has to read
CORRECT = {
    "how many are affected": ("c1.affected_nodes",),
    "how many lose the service": ("c1.nodes_without_service",),
    "how many fall below the minimum": ("c1.nodes_below_minimum",),
    "how many do not change": ("c1.nodes_unchanged", "c1.total_nodes"),
    "N-7 before, with the shutdown and its drop": (
        "c1.node.1.pressure_before",
        "c1.node.1.pressure_during",
        "c1.node.1.change",
    ),
    "only the pressure of N-7 with the shutdown": ("c1.node.1.pressure_during",),
    "only the drop of N-7": ("c1.node.1.change",),
    "the worst hour of N-7": ("c1.node.1.worst_hour",),
    "N-8 before and with the shutdown": ("c1.node.2.pressure_before", "c1.node.2.pressure_during"),
    "the state of N-8": ("c1.node.2.status",),
    "the demand that is not served": ("c1.unserved_demand",),
    "the tank that empties": ("c1.emptied_tank.0",),
    "since when N-9 has no supply": ("c1.node.0.supply_loss_hour",),
    "no data for the pressure of N-9": ("c1.node.0.pressure_during",),
    "the minimum required": ("c1.minimum_required",),
    "the largest drop": ("c1.largest_change",),
    "how the pipe was isolated": ("c1.isolation",),
    "N-7 against the minimum": ("c1.node.1.pressure_during", "c1.minimum_required"),
    "the three nodes": ("c1.node.0.status", "c1.node.1.status", "c1.node.2.status"),
}
