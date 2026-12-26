# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
Planes de visita de campo preparados desde la oficina (F12).

No hay app offline (PLAN_MAESTRO §1.2): la oficina elige qué medir y dónde, la
cuadrilla ejecuta y la lectura se registra en /campo contra el plan.

- Sugerencias con su porqué, todas de evidencia guardada en la base:
    * confianza N0/N1 y ancho de la banda Monte Carlo (node_confidence);
    * hallazgos de auditoría sobre usuarios de la red existente (empalmes de
      ampliaciones con target en la red);
    * alertas agrupadas vigentes (F5) y sus peores nodos;
    * nodos afectados en análisis de cierre recientes (F4).
  El ingeniero quita y agrega puntos a mano.
- Presión esperada: simulación del modelo activo a la hora prevista de la
  visita (hora del patrón), con banda p05–p95 Monte Carlo a esa misma hora
  (tarea simular_plan_visita). Si no existe, "Sin simulación para esa hora":
  nunca se estima ni se toma otra hora.
- Enlace de solo lectura: token aleatorio (256 bits) limitado a un plan, con
  vencimiento y revocable. Solo se guarda su SHA-256; viaja en el fragmento
  de la URL. Todo uso y rechazo queda en access_logs.
- Cierre: lo cubierto, lo pendiente y el cambio de confianza resultante.

SQLAlchemy Core síncrono con text() y parámetros en diccionario.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import math
import os
import re
import secrets
from datetime import UTC, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy import text
from sqlalchemy.orm import Session

from api.core.column_lists import columns
from api.core.errores import ErrorDeDominio

ZONA = ZoneInfo("America/Bogota")
SUGERENCIAS_POR_DEFECTO = 15
MAX_PUNTOS = 60
VENTANA_CIERRES_DIAS = 30
# F27b: sugerencias a menos de esta distancia son el mismo punto de medición en campo
# (se superponían en el mapa); se agrupan en la de más evidencia.
RADIO_AGRUPACION_M = 15.0
ENLACE_DIAS_POR_DEFECTO = int(os.getenv("VISITA_ENLACE_DIAS", "7"))
ENLACE_DIAS_MAX = 90
INSTRUMENTO_POR_DEFECTO = "Manómetro"
SIN_SIMULACION = "Sin simulación para esa hora"
AFECTADOS_CIERRE = {
    "sin_servicio": "sin servicio",
    "bajo_minimo": "queda bajo la presión mínima",
    "empeora_bajo_minimo": "ya bajo la mínima y empeora",
}
NIVEL_TXT = {0: "N0 · topología", 1: "N1 · simulado", 2: "N2 · calibrado", 3: "N3 · validado en campo"}


class PlanError(ErrorDeDominio):
    """Regla de un plan de visita incumplida (422 por defecto); la API la responde en RFC 9457."""

    def __init__(self, mensaje: str, http_status: int = 422):
        super().__init__(http_status, mensaje)
        self.http_status = http_status


def _mca(v: float | None, d: int = 1) -> str:
    if v is None:
        return "Sin datos"
    return f"{float(v):,.{d}f}".replace(",", "X").replace(".", ",").replace("X", ".") + " mca"


def _f(v) -> float | None:
    return round(float(v), 4) if v is not None else None


def hora_local(fecha: datetime) -> int:
    if fecha.tzinfo is None:
        raise PlanError("fecha_visita debe incluir zona horaria")
    return fecha.astimezone(ZONA).hour


def url_publica_base() -> str:
    """Origen público del frontend (en producción, el mismo dominio de Caddy)."""
    base = os.getenv("PUBLIC_URL") or os.getenv("PUBLIC_API_URL") or "http://localhost:3000"
    return base.rstrip("/")


def url_enlace(token: str) -> str:
    # El token va en el fragmento: el navegador no lo envía al servidor y no
    # queda en logs de Caddy ni de la API.
    return f"{url_publica_base()}/visita#t={token}"


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


# ─────────────────────────────── Red y nodos ────────────────────────────────


def red(db: Session, red_id: int) -> dict:
    r = (
        db.execute(
            text(
                "SELECT id, code AS codigo, name AS nombre, population AS poblacion, is_demo AS es_demostracion FROM networks WHERE id = :r"
            ),
            {"r": red_id},
        )
        .mappings()
        .first()
    )
    if not r:
        raise PlanError("Red hidráulica no encontrada", 404)
    return dict(r)


def _nodos_validos(db: Session, red_id: int, ids: list[str]) -> dict[str, dict]:
    if not ids:
        return {}
    rows = db.execute(
        text("""
        SELECT n.id, n.type AS tipo, ST_Y(n.geom) AS lat, ST_X(n.geom) AS lon, c.level AS nivel
          FROM nodes n
          LEFT JOIN node_confidence c ON c.network_id = n.network_id AND c.node_id = n.id
         WHERE n.network_id = :r AND n.is_active AND n.id = ANY(:ids)
    """),
        {"r": red_id, "ids": list(ids)},
    ).mappings()
    return {x["id"]: dict(x) for x in rows}


# ─────────────────────────────── Sugerencias ────────────────────────────────


def _motivos_confianza(db: Session, red_id: int, cand: dict[str, dict]) -> None:
    rows = (
        db.execute(
            text("""
        SELECT c.node_id AS nodo_id, c.level AS nivel, c.estimated_min_pressure AS presion_min_estimada,
               c.estimated_max_pressure AS presion_max_estimada, c.reference_hour AS hora_referencia
          FROM node_confidence c
          JOIN nodes n ON n.network_id = c.network_id AND n.id = c.node_id
         WHERE c.network_id = :r AND n.is_active AND n.type = 'junction'
    """),
            {"r": red_id},
        )
        .mappings()
        .all()
    )
    con_banda = sorted(
        [x for x in rows if x["presion_min_estimada"] is not None and x["presion_max_estimada"] is not None],
        key=lambda x: float(x["presion_max_estimada"]) - float(x["presion_min_estimada"]),
        reverse=True,
    )
    max_ancho = (
        float(con_banda[0]["presion_max_estimada"]) - float(con_banda[0]["presion_min_estimada"]) if con_banda else 0.0
    )
    puesto = {x["nodo_id"]: i + 1 for i, x in enumerate(con_banda)}
    for x in rows:
        nivel = int(x["nivel"])
        if nivel > 1:
            continue
        c = cand.setdefault(x["nodo_id"], {"motivos": [], "puntaje": 0.0})
        c["puntaje"] += 3.0 if nivel == 0 else 2.0
        if x["nodo_id"] in puesto:
            ancho = float(x["presion_max_estimada"]) - float(x["presion_min_estimada"])
            c["puntaje"] += 3.0 * (ancho / max_ancho if max_ancho > 0 else 0.0)
            hora = f" a las {int(x['hora_referencia']):02d}:00" if x["hora_referencia"] is not None else ""
            c["motivos"].append(
                {
                    "tipo": "confianza",
                    "texto": (
                        f"{NIVEL_TXT[nivel]} y banda Monte Carlo de {_mca(ancho)} "
                        f"(p05 {_mca(x['presion_min_estimada'])} – p95 {_mca(x['presion_max_estimada'])}{hora}); "
                        f"puesto {puesto[x['nodo_id']]} de {len(con_banda)} por ancho de banda en la red."
                    ),
                    "nivel": nivel,
                    "ancho_banda_mca": round(ancho, 3),
                }
            )
        else:
            c["motivos"].append(
                {
                    "tipo": "confianza",
                    "texto": f"{NIVEL_TXT[nivel]}: nunca se ha medido; sin banda Monte Carlo calculada.",
                    "nivel": nivel,
                    "ancho_banda_mca": None,
                }
            )


def _motivos_auditoria(db: Session, red_id: int, cand: dict[str, dict]) -> None:
    # Hallazgos sobre usuarios EXISTENTES de la red (empalme de una ampliación):
    # solo el último run completado de cada proyecto con target en esta red.
    rows = (
        db.execute(
            text("""
        WITH ult AS (
            SELECT DISTINCT ON (r.project_id) r.id, r.project_id, r.completed_at, r.public_id,
                   r.model_version_id, p.name
              FROM audit_runs r JOIN audit_projects p ON p.id = r.project_id
             WHERE p.target_network_id = :r AND r.status = 'completado'
             ORDER BY r.project_id, r.completed_at DESC NULLS LAST
        )
        SELECT f.element_id AS elemento_id, f.severity AS severidad, f.message AS mensaje,
               f.rule_code AS regla_codigo, u.id AS run_id, u.public_id AS id_visible, u.name AS nombre
          FROM audit_findings f JOIN ult u ON u.id = f.run_id
          JOIN nodes n ON n.network_id = :r AND n.id = f.element_id AND n.is_active
          JOIN networks m ON m.id = :r
         WHERE f.element_type = 'red_existente' AND f.severity IN ('incumple', 'advertencia')
           -- F27b: un dictamen anulado (sin otro firmado de la misma corrida) ya no es evidencia
           AND NOT (
               EXISTS (SELECT 1 FROM signed_documents d
                        WHERE d.type = 'dictamen_auditoria' AND d.reference_id = u.id AND d.status = 'anulado')
               AND NOT EXISTS (SELECT 1 FROM signed_documents d
                        WHERE d.type = 'dictamen_auditoria' AND d.reference_id = u.id AND d.status = 'firmado')
           )
           -- ni una corrida sobre otra versión del modelo de la red: el defecto pudo corregirse
           AND (u.model_version_id IS NULL OR m.model_version_id IS NULL
                OR u.model_version_id = m.model_version_id)
    """),
            {"r": red_id},
        )
        .mappings()
        .all()
    )
    for x in rows:
        c = cand.setdefault(x["elemento_id"], {"motivos": [], "puntaje": 0.0})
        c["puntaje"] += 4.0 if x["severidad"] == "incumple" else 2.0
        marca = "■ Incumple" if x["severidad"] == "incumple" else "▲ Advertencia"
        c["motivos"].append(
            {
                "tipo": "auditoria",
                "severidad": x["severidad"],
                "texto": f"Auditoría «{x['nombre']}» ({x['id_visible'] or x['run_id']}): {marca}. {x['mensaje']}",
            }
        )


def _motivos_alertas(db: Session, red_id: int, cand: dict[str, dict]) -> None:
    rows = (
        db.execute(
            text("""
        SELECT id, type AS tipo, node_id AS nodo_id, description AS descripcion, detail AS detalle, origin AS origen,
               created_at
          FROM alerts
         WHERE network_id = :r AND is_active = TRUE
           AND COALESCE(origin, 'simulacion') IN ('simulacion', 'telemetria', 'ia_telemetria')
    """),
            {"r": red_id},
        )
        .mappings()
        .all()
    )
    validos = {
        r[0] for r in db.execute(text("SELECT id FROM nodes WHERE network_id = :r AND is_active"), {"r": red_id})
    }
    for a in rows:
        det = a["detalle"] if isinstance(a["detalle"], dict) else (json.loads(a["detalle"]) if a["detalle"] else {})
        nodos = []
        if a["nodo_id"]:
            nodos.append((a["nodo_id"], None))
        for p in det.get("peores") or []:
            nodos.append((p.get("nodo_id"), p.get("presion_mca")))
        origen = "telemetría" if (a["origen"] or "").find("telemetria") >= 0 else "simulación"
        # F24d (D-M2b-2): nombre para personas, nunca el código interno
        nombre = nombre_tipo_alerta(a["tipo"])
        tipo = nombre[:1].lower() + nombre[1:]
        for nid, p in nodos:
            if nid not in validos:
                continue
            c = cand.setdefault(nid, {"motivos": [], "puntaje": 0.0})
            c["puntaje"] += 3.0
            valor = f" ({_mca(p)})" if p is not None else ""
            c["motivos"].append(
                {
                    "tipo": "alerta",
                    "alerta_id": a["id"],
                    "tipo_alerta": a["tipo"],
                    "origen_alerta": origen,
                    "texto": f"Alerta vigente de {tipo} por {origen} #{a['id']}: entre los peores nodos{valor}.",
                }
            )


def _motivos_cierres(db: Session, red_id: int, cand: dict[str, dict]) -> None:
    rows = (
        db.execute(
            text("""
        SELECT id, created_at AS creado_en, result AS resultado
          FROM async_tasks
         WHERE task_type = 'cierre' AND network_id = :r AND status = 'COMPLETED'
           AND created_at > NOW() - make_interval(days => :d) AND result IS NOT NULL
         ORDER BY created_at DESC LIMIT 10
    """),
            {"r": red_id, "d": VENTANA_CIERRES_DIAS},
        )
        .mappings()
        .all()
    )
    validos = {
        r[0]
        for r in db.execute(
            text("SELECT id FROM nodes WHERE network_id = :r AND is_active AND type = 'junction'"), {"r": red_id}
        )
    }
    vistos = set()  # el mismo tramo analizado varias veces cuenta una vez (el más reciente)
    for t in rows:
        res = t["resultado"] if isinstance(t["resultado"], dict) else json.loads(t["resultado"])
        if res.get("estado") != "completado":
            continue
        fecha = t["creado_en"].astimezone(ZONA).strftime("%d-%m-%Y")
        tramo = res.get("tuberia_id")
        if tramo in vistos:
            continue
        vistos.add(tramo)
        for n in res.get("nodos") or []:
            if n.get("estado") not in AFECTADOS_CIERRE or n.get("id") not in validos:
                continue
            c = cand.setdefault(n["id"], {"motivos": [], "puntaje": 0.0})
            c["puntaje"] += 2.0
            c["motivos"].append(
                {
                    "tipo": "cierre",
                    "texto": (
                        f"Análisis de cierre de la tubería {res.get('tuberia_id')} ({fecha}): "
                        f"{AFECTADOS_CIERRE[n['estado']]} en la simulación."
                    ),
                }
            )


def distancia_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Distancia sobre la esfera (haversine), en metros."""
    r = 6_371_000.0
    f1, f2 = math.radians(lat1), math.radians(lat2)
    df, dl = f2 - f1, math.radians(lon2 - lon1)
    a = math.sin(df / 2) ** 2 + math.cos(f1) * math.cos(f2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def agrupar_cercanos(lista: list[dict], radio_m: float = RADIO_AGRUPACION_M) -> tuple[list[dict], int]:
    """F27b: cada sugerencia (ya ordenada por evidencia) absorbe las que están a menos de ``radio_m``.

    La que queda conserva su puntaje y lista en ``cercanos`` los nodos agrupados con su distancia,
    para que la cuadrilla sepa que esa medición también los cubre. Sin coordenadas no se agrupa.
    """
    elegidas: list[dict] = []
    agrupados = 0
    for s in lista:
        s.setdefault("cercanos", [])
        if s.get("lat") is not None and s.get("lon") is not None:
            cerca = next(
                (
                    (e, d)
                    for e in elegidas
                    if e.get("lat") is not None
                    and e.get("lon") is not None
                    and (d := distancia_m(s["lat"], s["lon"], e["lat"], e["lon"])) < radio_m
                ),
                None,
            )
            if cerca:
                e, d = cerca
                e["cercanos"].append({"nodo_id": s["nodo_id"], "distancia_m": round(d, 1)})
                agrupados += 1
                continue
        elegidas.append(s)
    return elegidas, agrupados


def sugerir(db: Session, red_id: int, limite: int = SUGERENCIAS_POR_DEFECTO) -> dict:
    red(db, red_id)
    cand: dict[str, dict] = {}
    _motivos_confianza(db, red_id, cand)
    _motivos_auditoria(db, red_id, cand)
    _motivos_alertas(db, red_id, cand)
    _motivos_cierres(db, red_id, cand)
    info = _nodos_validos(db, red_id, list(cand))
    lista = []
    for nid, c in cand.items():
        if nid not in info:
            continue
        lista.append(
            {
                "nodo_id": nid,
                "puntaje": round(c["puntaje"], 3),
                "motivos": agrupar_motivos(c["motivos"]),
                "nivel": info[nid]["nivel"],
                "lat": _f(info[nid]["lat"]),
                "lon": _f(info[nid]["lon"]),
            }
        )
    lista.sort(key=lambda x: (-x["puntaje"], x["nodo_id"]))
    lista, agrupados = agrupar_cercanos(lista)
    banda = (
        db.execute(
            text("""
        SELECT COUNT(*) FILTER (WHERE estimated_min_pressure IS NOT NULL) FROM node_confidence WHERE network_id = :r
    """),
            {"r": red_id},
        ).scalar()
        or 0
    )
    return {
        "red_id": red_id,
        "candidatos": len(lista),
        "sugerencias": lista[:limite],
        "nodos_con_banda": int(banda),
        "agrupados": agrupados,
        "criterio": (
            "Confianza N0/N1 y ancho de la banda Monte Carlo, hallazgos de auditoría sobre la red "
            "(sin dictámenes anulados ni corridas sobre otra versión del modelo), "
            "alertas vigentes y nodos afectados en cierres de los últimos "
            f"{VENTANA_CIERRES_DIAS} días. Ordenado por la suma de esa evidencia; los nodos a menos de "
            f"{RADIO_AGRUPACION_M:.0f} m de uno con más evidencia se agrupan en él (un solo punto en campo)."
        ),
    }


# ─────────────────────────────── Planes ─────────────────────────────────────


def _plan(db: Session, plan_id: int) -> dict:
    p = (
        db.execute(text(f"SELECT {columns('visit_plans')} FROM visit_plans WHERE id = :p"), {"p": plan_id})
        .mappings()
        .first()
    )
    if not p:
        raise PlanError("Plan de visita no encontrado", 404)
    return dict(p)


def _plan_abierto(db: Session, plan_id: int) -> dict:
    p = _plan(db, plan_id)
    if p["estado"] != "abierto":
        raise PlanError("El plan está cerrado: no admite cambios", 409)
    return p


def _tocar(db: Session, plan_id: int, resimular: bool) -> None:
    db.execute(
        text("""
        UPDATE visit_plans SET updated_at = NOW(),
               simulation_status = CASE WHEN :s THEN 'pendiente' ELSE simulation_status END,
               simulation_error = CASE WHEN :s THEN NULL ELSE simulation_error END
         WHERE id = :p
    """),
        {"p": plan_id, "s": resimular},
    )
    if resimular:
        db.execute(
            text("""
            UPDATE visit_plan_points SET expected_pressure_mwc = NULL, band_min_mwc = NULL, band_max_mwc = NULL
             WHERE plan_id = :p
        """),
            {"p": plan_id},
        )


def _insertar_puntos(
    db: Session,
    plan: dict,
    nodos: list[str],
    motivos: dict[str, list],
    origen: dict[str, str],
    acceso: dict[str, str] | None = None,
    instrumento: dict[str, str] | None = None,
) -> int:
    info = _nodos_validos(db, plan["red_id"], nodos)
    faltan = [n for n in nodos if n not in info]
    if faltan:
        raise PlanError(f"Nodos que no existen o no están activos en la red: {', '.join(faltan[:10])}", 404)
    no_union = [n for n in nodos if info[n]["tipo"] != "junction"]
    if no_union:
        raise PlanError(f"Solo se miden nudos de consumo (no tanques ni embalses): {', '.join(no_union)}", 422)
    actuales = db.execute(
        text("SELECT COUNT(*), COALESCE(MAX(sort_order), 0) FROM visit_plan_points WHERE plan_id = :p"),
        {"p": plan["id"]},
    ).one()
    if actuales[0] + len(nodos) > MAX_PUNTOS:
        raise PlanError(f"Un plan admite hasta {MAX_PUNTOS} puntos", 422)
    orden = int(actuales[1])
    nuevos = 0
    for n in nodos:
        orden += 1
        r = db.execute(
            text("""
            INSERT INTO visit_plan_points (plan_id, network_id, node_id, sort_order, origin, reasons, access,
                                              instrument, initial_level)
            VALUES (:p, :r, :n, :o, :origen, CAST(:m AS JSONB), :a, :i, :nivel)
            ON CONFLICT (plan_id, node_id) DO NOTHING
            RETURNING id
        """),
            {
                "p": plan["id"],
                "r": plan["red_id"],
                "n": n,
                "o": orden,
                "origen": origen.get(n, "manual"),
                "m": json.dumps(motivos.get(n, []), ensure_ascii=False),
                "a": (acceso or {}).get(n),
                "i": (instrumento or {}).get(n) or INSTRUMENTO_POR_DEFECTO,
                "nivel": info[n]["nivel"],
            },
        ).scalar()
        nuevos += r is not None
    return nuevos


def crear_plan(
    db: Session,
    *,
    red_id: int,
    nombre: str,
    fecha_visita: datetime,
    notas: str | None,
    nodos: list[str] | None,
    limite: int,
    usuario_id: int | None,
) -> dict:
    from api.services.confianza import resumen_niveles

    red(db, red_id)
    hora = hora_local(fecha_visita)
    sug = sugerir(db, red_id, limite=MAX_PUNTOS)
    por_nodo = {s["nodo_id"]: s["motivos"] for s in sug["sugerencias"]}
    if nodos is None:
        elegidos = [s["nodo_id"] for s in sug["sugerencias"][:limite]]
        origen = {n: "sugerido" for n in elegidos}
    else:
        elegidos = list(dict.fromkeys(n.strip() for n in nodos if n and n.strip()))
        origen = {n: ("sugerido" if n in por_nodo else "manual") for n in elegidos}
    if not elegidos:
        raise PlanError(
            "El plan necesita al menos un punto: no hay sugerencias para esta red; agregue nodos a mano", 422
        )
    plan_id = db.execute(
        text("""
        INSERT INTO visit_plans (network_id, name, visit_date, notes, simulation_hour, initial_confidence, created_by)
        VALUES (:r, :n, :f, :notas, :h, CAST(:c AS JSONB), :u) RETURNING id
    """),
        {
            "r": red_id,
            "n": nombre.strip(),
            "f": fecha_visita,
            "notas": notas,
            "h": hora,
            "c": json.dumps(resumen_niveles(db, red_id)),
            "u": usuario_id,
        },
    ).scalar()
    _insertar_puntos(db, {"id": plan_id, "red_id": red_id}, elegidos, por_nodo, origen)
    return {"id": plan_id}


def actualizar_plan(
    db: Session,
    plan_id: int,
    *,
    nombre: str | None,
    fecha_visita: datetime | None,
    notas: str | None,
    notas_dadas: bool,
) -> bool:
    p = _plan_abierto(db, plan_id)
    resimular = False
    if fecha_visita is not None:
        hora = hora_local(fecha_visita)
        resimular = hora != p["simulacion_hora"]
        db.execute(
            text("UPDATE visit_plans SET visit_date = :f, simulation_hour = :h WHERE id = :p"),
            {"f": fecha_visita, "h": hora, "p": plan_id},
        )
    if nombre is not None:
        db.execute(text("UPDATE visit_plans SET name = :n WHERE id = :p"), {"n": nombre.strip(), "p": plan_id})
    if notas_dadas:
        db.execute(text("UPDATE visit_plans SET notes = :n WHERE id = :p"), {"n": notas, "p": plan_id})
    _tocar(db, plan_id, resimular)
    return resimular


def agregar_punto(db: Session, plan_id: int, nodo_id: str, acceso: str | None, instrumento: str | None) -> None:
    p = _plan_abierto(db, plan_id)
    sug = {s["nodo_id"]: s["motivos"] for s in sugerir(db, p["red_id"], limite=MAX_PUNTOS)["sugerencias"]}
    nodo_id = nodo_id.strip()
    if db.execute(
        text("SELECT 1 FROM visit_plan_points WHERE plan_id = :p AND node_id = :n"), {"p": plan_id, "n": nodo_id}
    ).fetchone():
        raise PlanError(f"El nodo {nodo_id} ya está en el plan", 409)
    _insertar_puntos(
        db,
        p,
        [nodo_id],
        sug,
        {nodo_id: "manual"},
        {nodo_id: acceso} if acceso else None,
        {nodo_id: instrumento} if instrumento else None,
    )
    _tocar(db, plan_id, True)


def actualizar_punto(
    db: Session, plan_id: int, punto_id: int, acceso: str | None, acceso_dado: bool, instrumento: str | None
) -> None:
    _plan_abierto(db, plan_id)
    if not db.execute(
        text("SELECT 1 FROM visit_plan_points WHERE id = :i AND plan_id = :p"), {"i": punto_id, "p": plan_id}
    ).fetchone():
        raise PlanError("Punto no encontrado en el plan", 404)
    if acceso_dado:
        db.execute(
            text("UPDATE visit_plan_points SET access = :a WHERE id = :i"),
            {"a": (acceso or "").strip() or None, "i": punto_id},
        )
    if instrumento is not None:
        db.execute(
            text("UPDATE visit_plan_points SET instrument = :x WHERE id = :i"),
            {"x": instrumento.strip() or INSTRUMENTO_POR_DEFECTO, "i": punto_id},
        )
    _tocar(db, plan_id, False)


def quitar_punto(db: Session, plan_id: int, punto_id: int) -> None:
    _plan_abierto(db, plan_id)
    n = db.execute(
        text("SELECT node_id AS nodo_id FROM visit_plan_points WHERE id = :i AND plan_id = :p"),
        {"i": punto_id, "p": plan_id},
    ).scalar()
    if n is None:
        raise PlanError("Punto no encontrado en el plan", 404)
    if db.execute(
        text("SELECT 1 FROM field_measurements WHERE visit_plan_id = :p AND node_id = :n"), {"p": plan_id, "n": n}
    ).fetchone():
        raise PlanError(f"El punto {n} ya tiene lecturas registradas contra el plan: no se puede quitar", 409)
    db.execute(text("DELETE FROM visit_plan_points WHERE id = :i"), {"i": punto_id})
    _tocar(db, plan_id, False)


def listar_planes(db: Session, red_id: int) -> list[dict]:
    rows = (
        db.execute(
            text("""
        SELECT p.id, p.name AS nombre, p.visit_date AS fecha_visita, p.status AS estado,
               p.simulation_status AS simulacion_estado, p.created_at AS creado_en, p.closed_at AS cerrado_en,
               u.username AS creado_por,
               (SELECT COUNT(*) FROM visit_plan_points x WHERE x.plan_id = p.id) AS puntos,
               (SELECT COUNT(DISTINCT m.node_id) FROM field_measurements m
                  JOIN visit_plan_points x ON x.plan_id = p.id AND x.node_id = m.node_id
                 WHERE m.visit_plan_id = p.id) AS cubiertos
          FROM visit_plans p LEFT JOIN users u ON u.id = p.created_by
         WHERE p.network_id = :r ORDER BY p.created_at DESC LIMIT 100
    """),
            {"r": red_id},
        )
        .mappings()
        .all()
    )
    return [
        {
            "id": r["id"],
            "nombre": r["nombre"],
            "fecha_visita": r["fecha_visita"].isoformat(),
            "estado": r["estado"],
            "simulacion_estado": r["simulacion_estado"],
            "creado_en": r["creado_en"].isoformat(),
            "cerrado_en": r["cerrado_en"].isoformat() if r["cerrado_en"] else None,
            "creado_por": r["creado_por"],
            "puntos": int(r["puntos"]),
            "cubiertos": int(r["cubiertos"]),
        }
        for r in rows
    ]


def sha_modelo_activo(codigo_red: str) -> str | None:
    from api.services.auditoria.dictamen import sha256_archivo
    from api.tasks.scenarios import _obtener_ruta_inp_base

    ruta = _obtener_ruta_inp_base(codigo_red)
    return sha256_archivo(ruta) if ruta and os.path.exists(ruta) else None


def _estado_simulacion(p: dict, sha_actual: str | None) -> dict:
    hora = p["simulacion_hora"]
    base = {
        "estado": p["simulacion_estado"],
        "hora": hora,
        "modelo_sha256": p["simulacion_modelo_sha256"],
        "calculada_en": p["simulacion_en"].isoformat() if p["simulacion_en"] else None,
        "supuestos": p["simulacion_supuestos"],
        "vigente": False,
        "motivo": None,
    }
    if p["simulacion_estado"] == "lista":
        if sha_actual and p["simulacion_modelo_sha256"] != sha_actual:
            base["motivo"] = f"{SIN_SIMULACION}: el modelo activo cambió después de simular el plan; vuelva a simular."
        else:
            base["vigente"] = True
    elif p["simulacion_estado"] in ("pendiente", "ejecutando"):
        base["motivo"] = f"{SIN_SIMULACION}: la simulación del plan a las {hora:02d}:00 está en curso."
    else:
        base["motivo"] = f"{SIN_SIMULACION}: {p['simulacion_error'] or 'la simulación del plan falló'}."
    return base


def _lecturas(db: Session, plan_id: int) -> dict[str, dict]:
    rows = (
        db.execute(
            text("""
        SELECT DISTINCT ON (m.node_id) m.node_id AS nodo_id, m.id, m.measured_at AS fecha_hora,
               m.pressure_mwc AS presion_mca, m.simulated_pressure_mwc AS presion_simulada_mca,
               m.delta_mwc AS delta_mca, m.instrument_code AS instrumento_codigo, m.capture_type AS tipo_captura,
               u.username,
               (SELECT COUNT(*) FROM field_measurements z WHERE z.visit_plan_id = :p AND z.node_id = m.node_id) AS n
          FROM field_measurements m LEFT JOIN users u ON u.id = m.field_worker_id
         WHERE m.visit_plan_id = :p
         ORDER BY m.node_id, m.measured_at DESC
    """),
            {"p": plan_id},
        )
        .mappings()
        .all()
    )
    return {
        r["nodo_id"]: {
            "medicion_id": r["id"],
            "fecha_hora": r["fecha_hora"].isoformat(),
            "presion_mca": _f(r["presion_mca"]),
            "presion_simulada_mca": _f(r["presion_simulada_mca"]),
            "delta_mca": _f(r["delta_mca"]),
            "instrumento_codigo": r["instrumento_codigo"],
            "tipo_captura": r["tipo_captura"],
            "operario": r["username"],
            "lecturas": int(r["n"]),
        }
        for r in rows
    }


# F24d (D-M2b-1, D-M2b-2): nombre para personas de cada tipo de alerta (el mismo de
# frontend/aquality-web/src/hooks/useAlertasActivas.ts, NOMBRE_TIPO); nunca el código interno.
NOMBRE_TIPO_ALERTA = {
    "presion_baja": "Presión baja",
    "presion_alta": "Presión alta",
    "rotura_probable": "Rotura probable",
    "demanda_anomala": "Demanda anómala",
    "patron_atipico": "Patrón atípico",
    "cloro_bajo": "Cloro bajo",
    "sin_servicio": "Sin servicio",
    "desviacion_telemetria": "Desviación entre telemetría y modelo",
}

_MOTIVO_ALERTA = re.compile(r"^Alerta vigente de (?P<tipo>.+?) por (?P<origen>.+?) #(?P<id>\d+)\b")
_VALOR_MCA = re.compile(r"\((-?[\d.]*\d(?:,\d+)?) mca\)")


def nombre_tipo_alerta(tipo: str) -> str:
    """Nombre para personas de un tipo de alerta (código o texto ya traducido)."""
    if tipo in NOMBRE_TIPO_ALERTA:
        return NOMBRE_TIPO_ALERTA[tipo]
    t = tipo.replace("_", " ").strip()
    return t[:1].upper() + t[1:]


def _ids_txt(ids: list[int]) -> str:
    ids = sorted(ids)
    if len(ids) <= 3:
        return ", ".join(f"#{i}" for i in ids)
    return f"#{ids[0]}, #{ids[1]} … #{ids[-1]}"


def agrupar_motivos(motivos: list[dict] | None) -> list[dict]:
    """Agrupa los motivos de alerta de un punto por tipo y origen, con su conteo (F24d).

    Un punto puede acumular decenas de alertas del mismo tipo (D-M2b-1: 38 de desviación de
    telemetría en un nudo): en lugar de una línea por alerta, una por tipo
    ("Desviación entre telemetría y modelo × 38: …"). Lee también los motivos guardados antes
    de F24d, que solo traen el texto. El resto de motivos no cambia ni de orden.
    """
    salida: list[dict] = []
    grupos: dict[tuple[str, str], dict] = {}
    for m in motivos or []:
        # Los ya agrupados (sugerencias de F24d guardadas en un plan) pasan tal cual
        if m.get("tipo") != "alerta" or "conteo" in m:
            salida.append(m)
            continue
        hallado = _MOTIVO_ALERTA.match(m.get("texto") or "")
        tipo = m.get("tipo_alerta") or (hallado["tipo"] if hallado else "alerta")
        origen = m.get("origen_alerta") or (hallado["origen"] if hallado else "simulación")
        aid = m.get("alerta_id") if m.get("alerta_id") is not None else (int(hallado["id"]) if hallado else None)
        clave = (nombre_tipo_alerta(tipo), origen)
        g = grupos.get(clave)
        if g is None:
            g = {
                "tipo": "alerta",
                "nombre": clave[0],
                "origen_alerta": origen,
                "alerta_ids": [],
                "valores": [],
                "base": m,
            }
            grupos[clave] = g
            salida.append(g)
        if aid is not None and aid not in g["alerta_ids"]:
            g["alerta_ids"].append(aid)
        v = _VALOR_MCA.search(m.get("texto") or "")
        if v:
            g["valores"].append(float(v.group(1).replace(".", "").replace(",", ".")))
    out: list[dict] = []
    for m in salida:
        if "base" not in m:
            out.append(m)
            continue
        n = max(len(m["alerta_ids"]), 1)
        valores = m["valores"]
        if valores:
            lo, hi = min(valores), max(valores)
            valor = f" ({_mca(lo)})" if lo == hi else f" ({_mca(lo)} a {_mca(hi)})"
        else:
            valor = ""
        if n == 1:
            ids = f" {_ids_txt(m['alerta_ids'])}" if m["alerta_ids"] else ""
            texto = (
                f"{m['nombre']}: alerta vigente por {m['origen_alerta']}{ids}; el nodo está entre los peores{valor}."
            )
        else:
            texto = (
                f"{m['nombre']} × {n}: alertas vigentes por {m['origen_alerta']} ({_ids_txt(m['alerta_ids'])}); "
                f"el nodo está entre los peores{valor}."
            )
        out.append(
            {
                "tipo": "alerta",
                "tipo_alerta": m["base"].get("tipo_alerta"),
                "nombre": m["nombre"],
                "origen_alerta": m["origen_alerta"],
                "conteo": n,
                "alerta_ids": sorted(m["alerta_ids"]),
                "texto": texto,
            }
        )
    return out


def motivos_del_punto(
    motivos: list[dict] | None, banda_min: float | None, banda_max: float | None, hora: int | None
) -> list[dict]:
    """
    Motivos de un punto tal como se muestran (panel, enlace y PDF).

    Los motivos se guardan al crear el plan, con la banda de `node_confidence`
    (hora pico) si existía. El plan calcula después su propia banda a la hora
    de la visita. Para que el texto no contradiga la fila (verificación de F12:
    "sin banda Monte Carlo" junto a una banda), el motivo de confianza sin banda
    se reescribe con la banda del plan cuando la hay. Además se quitan los
    textos repetidos, conservando el orden.
    """
    salida: list[dict] = []
    vistos: set = set()
    for m in motivos or []:
        m = dict(m)
        if (
            m.get("tipo") == "confianza"
            and m.get("ancho_banda_mca") is None
            and banda_min is not None
            and banda_max is not None
        ):
            nivel = m.get("nivel")
            prefijo = NIVEL_TXT.get(int(nivel), f"N{nivel}") if nivel is not None else "Confianza baja"
            a_la_hora = f" a las {int(hora):02d}:00" if hora is not None else " a la hora de la visita"
            m["texto"] = (
                f"{prefijo}: nunca se ha medido; banda Monte Carlo del plan{a_la_hora} de "
                f"{_mca(float(banda_max) - float(banda_min))} "
                f"(p05 {_mca(banda_min)} – p95 {_mca(banda_max)})."
            )
            m["ancho_banda_mca"] = round(float(banda_max) - float(banda_min), 3)
        texto = (m.get("texto") or "").strip()
        if texto in vistos:
            continue
        vistos.add(texto)
        salida.append(m)
    # F24d (D-M2b-2): una línea por tipo de alerta, con su conteo y su nombre para personas
    return agrupar_motivos(salida)


def puntos_plan(db: Session, plan: dict, vigente: bool, motivo: str | None) -> list[dict]:
    rows = (
        db.execute(
            text(f"""
        SELECT {columns("visit_plan_points", "x")}, ST_Y(n.geom) AS lat, ST_X(n.geom) AS lon, c.level AS nivel_actual
          FROM visit_plan_points x
          JOIN nodes n ON n.network_id = x.network_id AND n.id = x.node_id
          LEFT JOIN node_confidence c ON c.network_id = x.network_id AND c.node_id = x.node_id
         WHERE x.plan_id = :p ORDER BY x.sort_order, x.id
    """),
            {"p": plan["id"]},
        )
        .mappings()
        .all()
    )
    out = []
    for i, x in enumerate(rows, start=1):
        tiene = vigente and x["presion_esperada_mca"] is not None
        motivos = motivos_del_punto(
            x["motivos"],
            _f(x["banda_min_mca"]) if tiene else None,
            _f(x["banda_max_mca"]) if tiene else None,
            plan.get("simulacion_hora"),
        )
        out.append(
            {
                "id": x["id"],
                "numero": i,
                "nodo_id": x["nodo_id"],
                "origen": x["origen"],
                "motivos": motivos,
                "acceso": x["acceso"],
                "instrumento": x["instrumento"],
                "lat": _f(x["lat"]),
                "lon": _f(x["lon"]),
                "presion_esperada_mca": _f(x["presion_esperada_mca"]) if tiene else None,
                "banda_min_mca": _f(x["banda_min_mca"]) if tiene else None,
                "banda_max_mca": _f(x["banda_max_mca"]) if tiene else None,
                "sin_simulacion": None
                if tiene
                else (motivo or f"{SIN_SIMULACION}: el nodo no tiene resultado a esa hora."),
                "nivel_inicial": x["nivel_inicial"],
                "nivel_actual": x["nivel_actual"],
            }
        )
    return out


def detalle_plan(db: Session, plan_id: int) -> dict:
    p = _plan(db, plan_id)
    r = red(db, p["red_id"])
    sim = _estado_simulacion(p, sha_modelo_activo(r["codigo"]))
    pts = puntos_plan(db, p, sim["vigente"], sim["motivo"])
    lect = _lecturas(db, plan_id)
    for x in pts:
        x["lectura"] = lect.get(x["nodo_id"])
    cubiertos = [x for x in pts if x["lectura"]]
    enlaces = (
        db.execute(
            text("""
        SELECT e.id, e.created_at AS creado_en, e.expires_at AS vence_en, e.revoked_at AS revocado_en,
               e.last_used_at AS ultimo_uso_en, e.use_count AS usos, u.username
          FROM visit_plan_links e LEFT JOIN users u ON u.id = e.created_by
         WHERE e.plan_id = :p ORDER BY e.created_at DESC
    """),
            {"p": plan_id},
        )
        .mappings()
        .all()
    )
    ahora = datetime.now(UTC)
    usuarios: dict[Any, Any] = {
        fila[0]: fila[1]
        for fila in db.execute(
            text("SELECT id, username FROM users WHERE id = ANY(:ids)"),
            {"ids": [i for i in (p["creado_por"], p["cerrado_por"]) if i]},
        ).fetchall()
    }
    return {
        "id": p["id"],
        "nombre": p["nombre"],
        "notas": p["notas"],
        "estado": p["estado"],
        "red": {
            "id": r["id"],
            "codigo": r["codigo"],
            "nombre": r["nombre"],
            "es_demostracion": bool(r.get("es_demostracion")),
        },
        "fecha_visita": p["fecha_visita"].isoformat(),
        "hora_local": p["simulacion_hora"],
        "creado_por": usuarios.get(p["creado_por"]),
        "creado_en": p["creado_en"].isoformat(),
        "cerrado_por": usuarios.get(p["cerrado_por"]),
        "cerrado_en": p["cerrado_en"].isoformat() if p["cerrado_en"] else None,
        "simulacion": sim,
        "puntos": pts,
        "cobertura": {"total": len(pts), "cubiertos": len(cubiertos), "pendientes": len(pts) - len(cubiertos)},
        "confianza_inicial": p["confianza_inicial"],
        "resumen_cierre": p["resumen_cierre"],
        "enlaces": [
            {
                "id": e["id"],
                "creado_en": e["creado_en"].isoformat(),
                "vence_en": e["vence_en"].isoformat(),
                "revocado_en": e["revocado_en"].isoformat() if e["revocado_en"] else None,
                "ultimo_uso_en": e["ultimo_uso_en"].isoformat() if e["ultimo_uso_en"] else None,
                "usos": e["usos"],
                "creado_por": e["username"],
                "vigente": e["revocado_en"] is None and e["vence_en"] > ahora,
            }
            for e in enlaces
        ],
    }


# ─────────────────────────────── Simulación ─────────────────────────────────


def simular(db: Session, plan_id: int, ruta_inp: str, sha: str) -> dict:
    """Simula el modelo a la hora local del plan y guarda presión y banda por punto."""
    from api.services.confianza import calcular_banda_montecarlo

    p = _plan(db, plan_id)
    hora = int(p["simulacion_hora"])
    niveles: dict[Any, Any] = {
        fila[0]: fila[1]
        for fila in db.execute(
            text("SELECT node_id AS nodo_id, level AS nivel FROM node_confidence WHERE network_id = :r"),
            {"r": p["red_id"]},
        ).fetchall()
    }
    # F24d (D-M2b-4): sin transacción abierta mientras simula, y dentro del límite de la tarea (180 s)
    db.commit()
    res = calcular_banda_montecarlo(ruta_inp, niveles, hora_objetivo=hora, presupuesto_s=120)
    # El plan se bloquea antes que sus puntos, en el mismo orden que un borrado en cascada: al revés,
    # borrar el plan mientras termina la simulación acaba en un interbloqueo (S0)
    db.execute(text("SELECT 1 FROM visit_plans WHERE id = :p FOR UPDATE"), {"p": plan_id})
    puntos = [
        r[0]
        for r in db.execute(text("SELECT node_id AS nodo_id FROM visit_plan_points WHERE plan_id = :p"), {"p": plan_id})
    ]
    sin = []
    for n in puntos:
        v = res["banda"].get(n)
        if v is None:
            sin.append(n)
            continue
        db.execute(
            text("""
            UPDATE visit_plan_points SET expected_pressure_mwc = :ref, band_min_mwc = :pmin, band_max_mwc = :pmax
             WHERE plan_id = :p AND node_id = :n
        """),
            {"ref": round(v[2], 4), "pmin": round(v[0], 4), "pmax": round(v[1], 4), "p": plan_id, "n": n},
        )
    sup = dict(res["supuestos"])
    sup["nota"] = (
        "Presión del modelo activo a la hora prevista (hora del patrón del .inp) y banda p05–p95 "
        "Monte Carlo a esa hora. Es una simulación, no una medición."
    )
    db.execute(
        text("""
        UPDATE visit_plans SET simulation_status = 'lista', simulation_model_sha256 = :sha,
               simulation_assumptions = CAST(:s AS JSONB), simulation_error = NULL, simulated_at = NOW()
         WHERE id = :p
    """),
        {"sha": sha, "s": json.dumps(sup), "p": plan_id},
    )
    db.commit()
    return {"plan_id": plan_id, "hora": hora, "puntos": len(puntos), "sin_resultado": sin}


# ─────────────────────────────── Enlaces ────────────────────────────────────


def token_de_semilla(semilla: str) -> str:
    """
    Token público de un enlace a partir de su semilla (paso 0 de F10a):
    HMAC-SHA256 con la SECRET_KEY, en base64 URL sin relleno (43 caracteres,
    256 bits, como `secrets.token_urlsafe(32)`). Sin la clave, la semilla
    guardada en la base no sirve para abrir el plan.
    """
    from api.core.security import SECRET_KEY

    clave = (SECRET_KEY or "").encode("utf-8")
    firma = hmac.new(clave, b"aquality:enlace-visita:" + semilla.encode("ascii"), hashlib.sha256).digest()
    return base64.urlsafe_b64encode(firma).rstrip(b"=").decode("ascii")


def crear_enlace(db: Session, plan_id: int, dias: int, usuario_id: int | None) -> dict:
    _plan_abierto(db, plan_id)
    if not 1 <= dias <= ENLACE_DIAS_MAX:
        raise PlanError(f"La vigencia debe estar entre 1 y {ENLACE_DIAS_MAX} días", 422)
    semilla = secrets.token_hex(32)
    token = token_de_semilla(semilla)
    vence = datetime.now(UTC) + timedelta(days=dias)
    eid = db.execute(
        text("""
        INSERT INTO visit_plan_links (plan_id, token_sha256, token_seed, created_by, expires_at)
        VALUES (:p, :h, :s, :u, :v) RETURNING id
    """),
        {"p": plan_id, "h": hash_token(token), "s": semilla, "u": usuario_id, "v": vence},
    ).scalar()
    return {"id": eid, "token": token, "url": url_enlace(token), "vence_en": vence.isoformat()}


def enlace_reimprimible(db: Session, plan_id: int) -> dict | None:
    """
    El enlace vigente más reciente del plan que el servidor puede volver a
    escribir (tiene semilla y su token coincide con la SECRET_KEY actual), o
    None. Los enlaces anteriores a F10a no tienen semilla.
    """
    filas = (
        db.execute(
            text("""
        SELECT id, token_sha256, token_seed AS token_semilla, expires_at AS vence_en FROM visit_plan_links
         WHERE plan_id = :p AND revoked_at IS NULL AND expires_at > NOW() AND token_seed IS NOT NULL
         ORDER BY created_at DESC, id DESC
    """),
            {"p": plan_id},
        )
        .mappings()
        .all()
    )
    for f in filas:
        token = token_de_semilla(f["token_semilla"])
        if hmac.compare_digest(hash_token(token), f["token_sha256"].strip()):
            return {"id": f["id"], "token": token, "url": url_enlace(token), "vence_en": f["vence_en"].isoformat()}
    return None


def enlaces_vigentes(db: Session, plan_id: int) -> list[int]:
    """Ids de los enlaces vigentes (no revocados ni vencidos) del plan."""
    return [
        r[0]
        for r in db.execute(
            text("""
        SELECT id FROM visit_plan_links
         WHERE plan_id = :p AND revoked_at IS NULL AND expires_at > NOW() ORDER BY id
    """),
            {"p": plan_id},
        ).all()
    ]


def renovar_enlace(db: Session, plan_id: int, dias: int, usuario_id: int | None) -> dict:
    """
    "Generar enlace nuevo": revoca todos los enlaces vigentes del plan y crea
    uno. Devuelve el enlace nuevo con `revocados` (ids). No confirma la
    transacción.
    """
    _plan_abierto(db, plan_id)
    revocados = [
        r[0]
        for r in db.execute(
            text("""
        UPDATE visit_plan_links SET revoked_at = NOW(), revoked_by = :u
         WHERE plan_id = :p AND revoked_at IS NULL AND expires_at > NOW() RETURNING id
    """),
            {"p": plan_id, "u": usuario_id},
        ).all()
    ]
    nuevo = crear_enlace(db, plan_id, dias, usuario_id)
    return {**nuevo, "revocados": sorted(revocados)}


def enlace_de_token(db: Session, plan_id: int, token: str) -> dict | None:
    e = (
        db.execute(
            text("""
        SELECT id, expires_at AS vence_en FROM visit_plan_links
         WHERE plan_id = :p AND token_sha256 = :h AND revoked_at IS NULL AND expires_at > NOW()
    """),
            {"p": plan_id, "h": hash_token(token)},
        )
        .mappings()
        .first()
    )
    return dict(e) if e else None


def revocar_enlace(db: Session, plan_id: int, enlace_id: int, usuario_id: int | None) -> None:
    n = db.execute(
        text("""
        UPDATE visit_plan_links SET revoked_at = NOW(), revoked_by = :u
         WHERE id = :e AND plan_id = :p AND revoked_at IS NULL RETURNING id
    """),
        {"e": enlace_id, "p": plan_id, "u": usuario_id},
    ).scalar()
    if n is None:
        raise PlanError("Enlace no encontrado o ya revocado", 404)


def resolver_token(db: Session, token: str) -> dict | None:
    """Enlace vigente del token (o None). Registra el uso."""
    if not token or len(token) > 200:
        return None
    e = (
        db.execute(
            text("""
        UPDATE visit_plan_links SET use_count = use_count + 1, last_used_at = NOW()
         WHERE token_sha256 = :h AND revoked_at IS NULL AND expires_at > NOW()
         RETURNING id, plan_id, expires_at AS vence_en, organization_id AS organizacion_id
    """),
            {"h": hash_token(token)},
        )
        .mappings()
        .first()
    )
    db.commit()
    return dict(e) if e else None


def vista_publica(db: Session, plan_id: int, vence_en: datetime) -> dict:
    """Solo lo que la cuadrilla necesita para medir: sin usuarios, enlaces ni lecturas."""
    d = detalle_plan(db, plan_id)
    return {
        "nombre": d["nombre"],
        "red": d["red"]["nombre"],
        "fecha_visita": d["fecha_visita"],
        "hora_local": d["hora_local"],
        "notas": d["notas"],
        "estado": d["estado"],
        "simulacion": {
            "vigente": d["simulacion"]["vigente"],
            "motivo": d["simulacion"]["motivo"],
            "hora": d["simulacion"]["hora"],
        },
        "enlace_vence_en": vence_en.isoformat(),
        "puntos": [
            {
                "numero": x["numero"],
                "nodo_id": x["nodo_id"],
                "lat": x["lat"],
                "lon": x["lon"],
                "acceso": x["acceso"],
                "instrumento": x["instrumento"],
                "presion_esperada_mca": x["presion_esperada_mca"],
                "banda_min_mca": x["banda_min_mca"],
                "banda_max_mca": x["banda_max_mca"],
                "sin_simulacion": x["sin_simulacion"],
                "motivos": [m.get("texto") for m in (x["motivos"] or [])],
            }
            for x in d["puntos"]
        ],
    }


# ─────────────────────────────── Lecturas y cierre ──────────────────────────


def validar_lectura(db: Session, plan_id: int, red_id: int, nodo_id: str) -> None:
    p = db.execute(
        text("SELECT network_id AS red_id, status AS estado FROM visit_plans WHERE id = :p"), {"p": plan_id}
    ).fetchone()
    if not p:
        raise PlanError("Plan de visita no encontrado", 404)
    if int(p[0]) != int(red_id):
        raise PlanError("El plan de visita es de otra red", 422)
    if p[1] != "abierto":
        raise PlanError("El plan de visita está cerrado: registre la lectura sin plan o en un plan abierto", 409)
    if not db.execute(
        text("SELECT 1 FROM visit_plan_points WHERE plan_id = :p AND node_id = :n"), {"p": plan_id, "n": nodo_id}
    ).fetchone():
        raise PlanError(f"El nodo {nodo_id} no es un punto del plan de visita", 422)


def cerrar_plan(db: Session, plan_id: int, confirmar_pendientes: bool, usuario_id: int | None) -> dict:
    from api.services.confianza import recalcular_niveles, resumen_niveles

    p = _plan_abierto(db, plan_id)
    recalcular_niveles(db, p["red_id"])
    d = detalle_plan(db, plan_id)
    pendientes = [x["nodo_id"] for x in d["puntos"] if not x["lectura"]]
    if pendientes and not confirmar_pendientes:
        raise PlanError(
            f"Quedan {len(pendientes)} puntos sin lectura ({', '.join(pendientes[:10])}). "
            "Confirme que cierra el plan con pendientes.",
            409,
        )
    deltas = [x["lectura"]["delta_mca"] for x in d["puntos"] if x["lectura"] and x["lectura"]["delta_mca"] is not None]
    por_punto = [
        {
            "nodo_id": x["nodo_id"],
            "nivel_inicial": x["nivel_inicial"],
            "nivel_final": x["nivel_actual"],
            "cubierto": x["lectura"] is not None,
            "comparada": bool(x["lectura"] and x["lectura"]["delta_mca"] is not None),
            "delta_mca": x["lectura"]["delta_mca"] if x["lectura"] else None,
        }
        for x in d["puntos"]
    ]
    final = resumen_niveles(db, p["red_id"])
    resumen = {
        "puntos": len(por_punto),
        "cubiertos": len(por_punto) - len(pendientes),
        "pendientes": pendientes,
        "comparados": len(deltas),
        "sin_comparar": [x["nodo_id"] for x in por_punto if x["cubierto"] and not x["comparada"]],
        "nuevos_n3": [
            x["nodo_id"]
            for x in por_punto
            if x["nivel_final"] == 3 and (x["nivel_inicial"] is None or x["nivel_inicial"] < 3)
        ],
        "en_n3": sum(1 for x in por_punto if x["nivel_final"] == 3),
        "mae_mca": round(sum(abs(v) for v in deltas) / len(deltas), 4) if deltas else None,
        "sesgo_mca": round(sum(deltas) / len(deltas), 4) if deltas else None,
        "por_punto": por_punto,
        "red_antes": (p["confianza_inicial"] or {}).get("conteo"),
        "red_despues": final["conteo"],
        "porcentaje_n3_antes": (p["confianza_inicial"] or {}).get("porcentaje_validado_campo"),
        "porcentaje_n3_despues": final["porcentaje_validado_campo"],
        "nota": "Un punto pasa a N3 solo si su lectura se comparó con la simulación guardada de su misma hora.",
    }
    db.execute(
        text("""
        UPDATE visit_plans SET status = 'cerrado', closed_by = :u, closed_at = NOW(),
               closing_summary = CAST(:r AS JSONB), updated_at = NOW()
         WHERE id = :p
    """),
        {"u": usuario_id, "r": json.dumps(resumen), "p": plan_id},
    )
    revocados = db.execute(
        text("""
        UPDATE visit_plan_links SET revoked_at = NOW(), revoked_by = :u
         WHERE plan_id = :p AND revoked_at IS NULL RETURNING id
    """),
        {"u": usuario_id, "p": plan_id},
    ).fetchall()
    db.commit()
    resumen["enlaces_revocados"] = len(revocados)
    return resumen


# ─────────────────────────────── Croquis ────────────────────────────────────


def geometria_red(db: Session, red_id: int) -> list[list[list[float]]]:
    """Tramos de la red (lon, lat) para el croquis del PDF; sin mapa base externo."""
    rows = db.execute(
        text("""
        SELECT ST_AsGeoJSON(geom) FROM pipes WHERE network_id = :r AND geom IS NOT NULL
    """),
        {"r": red_id},
    ).fetchall()
    lineas = []
    for (g,) in rows:
        gj = json.loads(g)
        if gj["type"] == "LineString":
            lineas.append(gj["coordinates"])
        elif gj["type"] == "MultiLineString":
            lineas.extend(gj["coordinates"])
    return lineas
