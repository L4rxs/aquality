# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
Módulo: Telemetría IoT/SCADA Router
Fecha: 2026-05-14
Versión: 7.0.0
Dependencias: fastapi, pydantic, sqlalchemy, api.core.database, api.core.security

Descripción:
  Endpoint de ingesta HTTP para datos de sensores SCADA/IoT.

  Implementa:
  - Validación de rangos físicos por tipo de sensor (Pydantic @field_validator)
  - Batch INSERT seguro vía SQLAlchemy text() + lista de dicts
  - RBAC: solo roles 'admin' e 'ingeniero' pueden ingestar datos
  - Datos fuera de rango se marcan como calidad_dato='fuera_rango' pero se persisten
    (nunca rechazar batch; marcar y persistir para auditoría)

  Rangos físicos validados:
  - presion: 0-120 mca (metros columna de agua)
  - caudal:  ≥0 L/s (flujo no negativo)
  - cloro:   0-5 mg/L (concentración residual)

  Timezone: Todo en UTC. Grafana convierte a America/Bogota.
"""

# =============================================================================
# 1. IMPORTS (Orden estricto: stdlib → third-party → locales)
# =============================================================================

from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, field_validator, model_validator
from sqlalchemy import text

from api.core.database import SessionLocal
from api.core.security import require_role

# =============================================================================
# 2. ROUTER
# =============================================================================

router = APIRouter(prefix="/api/v1/telemetria", tags=["Telemetría IoT"])

# =============================================================================
# 3. SCHEMAS (Pydantic v2 con field_validator)
# =============================================================================

# Rangos físicos por tipo de sensor (mca, L/s, mg/L)
RANGOS_FISICOS = {
    "presion": (0, 120),  # 0-120 metros columna de agua
    "caudal": (0, 500),  # 0-500 L/s (no negativo)
    "cloro": (0, 5),  # 0-5 mg/L concentración residual
}


class LecturaSchema(BaseModel):
    """
    Schema de una lectura individual de sensor SCADA/IoT.

    La validación de rangos físicos se realiza DESPUÉS de asignar todos los campos
    mediante @model_validator(mode='after'). Si el valor está fuera de rango,
    se marca calidad_dato='fuera_rango' pero NO se rechaza (persistir para auditoría).
    """

    municipio_id: int
    nodo_id: str
    timestamp: datetime
    tipo_sensor: str
    valor: float
    calidad_dato: str = "valido"

    @field_validator("tipo_sensor")
    @classmethod
    def validar_tipo_sensor(cls, v):
        """Valida que tipo_sensor sea uno de los permitidos."""
        tipos_validos = ("presion", "caudal", "cloro")
        if v not in tipos_validos:
            raise ValueError(f"tipo_sensor '{v}' no válido. Permitidos: {tipos_validos}")
        return v

    @model_validator(mode="after")
    def validar_rango_fisico(self):
        """
        Valida rango físico del valor según tipo de sensor.
        Ejecuta DESPUÉS de todos los campos, garantizando que calidad_dato
        se sobreescribe correctamente.

        Si el valor está fuera de rango, marca calidad_dato='fuera_rango'.
        NUNCA rechaza la lectura (persiste para auditoría SCADA).
        """
        if self.tipo_sensor in RANGOS_FISICOS:
            min_v, max_v = RANGOS_FISICOS[self.tipo_sensor]
            if not (min_v <= self.valor <= max_v):
                self.calidad_dato = "fuera_rango"
        return self


# =============================================================================
# 4. ENDPOINTS
# =============================================================================


@router.post("/ingesta")
def ingesta_telemetria(
    lecturas: list[LecturaSchema], current_user: dict = Depends(require_role(["admin", "ingeniero"]))
):
    """
    Ingesta batch de lecturas de sensores SCADA/IoT.

    Recibe un array JSON de lecturas, valida rangos físicos por tipo de sensor,
    e inserta en telemetria_raw vía batch INSERT (text() + dict).

    - Lecturas fuera de rango se persisten con calidad_dato='fuera_rango'.
    - Array vacío retorna HTTP 400.
    - Protegido por RBAC: solo roles 'admin' e 'ingeniero'.

    Returns:
        dict: {"recibidos": N, "errores": [], "timestamp": "ISO-8601 UTC"}
    """
    if not lecturas:
        raise HTTPException(status_code=400, detail="Array de lecturas vacío")

    errores = []

    with SessionLocal() as db:
        # Validar que cada (municipio_id, nodo_id) exista en el gemelo. Una
        # lectura de un nodo inexistente rompía después el INSERT de promedios
        # (FK compuesta) para TODO el lote de 5 min (auditoría R3).
        pares = {(lec.municipio_id, lec.nodo_id) for lec in lecturas}
        existentes: set[tuple[int, str]] = set()
        for mun_id in {m for m, _ in pares}:
            ids = [n for m, n in pares if m == mun_id]
            rows = db.execute(
                text("""
                SELECT id FROM nodos
                WHERE municipio_id = :m AND id = ANY(:ids)
            """),
                {"m": mun_id, "ids": ids},
            ).fetchall()
            existentes.update((mun_id, r[0]) for r in rows)

        validas = []
        for i, lectura in enumerate(lecturas):
            if (lectura.municipio_id, lectura.nodo_id) not in existentes:
                errores.append(
                    {
                        "indice": i,
                        "nodo_id": lectura.nodo_id,
                        "municipio_id": lectura.municipio_id,
                        "error": "nodo_inexistente",
                    }
                )
            else:
                validas.append(lectura)

        if validas:
            query = text("""
                INSERT INTO telemetria_raw
                    (municipio_id, nodo_id, timestamp, tipo_sensor, valor, calidad_dato)
                VALUES
                    (:m, :n, :t, :tipo, :v, :c)
            """)
            params = [
                {
                    "m": lectura.municipio_id,
                    "n": lectura.nodo_id,
                    "t": lectura.timestamp.astimezone(UTC),
                    "tipo": lectura.tipo_sensor,
                    "v": lectura.valor,
                    "c": lectura.calidad_dato,
                }
                for lectura in validas
            ]
            db.execute(query, params)
            db.commit()

    return {
        "recibidos": len(lecturas) - len(errores),
        "rechazados": len(errores),
        "errores": errores,
        "timestamp": datetime.now(UTC).isoformat(),
    }


# =============================================================================
# 5. ENDPOINT: Consulta Fusión Gemelo-Sensor (Fase 7B)
# =============================================================================


@router.get("/fusion/{nodo_id}")
def consultar_fusion(
    nodo_id: str,
    municipio_id: int = Query(..., description="ID del municipio (PK compuesta)"),
    current_user: dict = Depends(require_role(["admin", "ingeniero"])),
):
    """
    Consulta fusión gemelo-sensor para un nodo específico.

    Retorna las últimas 24 ventanas de comparación entre:
    - valor medido (telemetria_promedios, tipo presión)
    - valor simulado (resultados_simulacion, última simulación)
    - delta (medido - simulado)

    JOIN con resultados_simulacion usa PK compuesta (municipio_id, nodo_id).

    Args:
        nodo_id: ID del nodo a consultar
        municipio_id: ID del municipio (query param, PK compuesta obligatoria)

    Returns:
        dict: {"datos": [{medido, simulado, delta, tiempo}, ...]}
    """
    with SessionLocal() as db:
        rows = db.execute(
            text("""
            SELECT
                p.valor_prom AS medido,
                r.presion    AS simulado,
                p.valor_prom - r.presion AS delta,
                p.ventana_fin AS tiempo
            FROM telemetria_promedios p
            -- Cruce temporal exacto: cada ventana de 5 min se compara con la
            -- hora simulada que la contiene (date_bin 1 h). Antes el JOIN no
            -- tenía condición de tiempo y mezclaba cualquier hora (R3).
            LEFT JOIN resultados_simulacion r
                ON r.nodo_id = p.nodo_id
               AND r.municipio_id = p.municipio_id
               AND r.timestamp = date_bin('1 hour', p.ventana_inicio, TIMESTAMPTZ '2000-01-01 00:00:00+00')
            WHERE p.nodo_id = :n
              AND p.municipio_id = :m
              AND p.tipo_sensor = 'presion'
            ORDER BY p.ventana_fin DESC
            LIMIT 24
        """),
            {"n": nodo_id, "m": municipio_id},
        ).fetchall()

    return {
        "datos": [
            {
                "medido": row[0],
                "simulado": row[1],
                "delta": row[2],
                "tiempo": row[3].isoformat() if row[3] else None,
            }
            for row in rows
        ]
    }
