# IA entrenada sobre simulación (retirado en F5)

`sembrar_datos.py` corría 720 simulaciones WNTR (30 días × 24 h) con ±5 % de
variación de demanda y las guardaba en `resultados_simulacion` para "entrenar
la IA". N-HiTS y STUMPY aprendían así las salidas del propio modelo, no la red.

Desde F5 (`docs/proximos-pasos/PLAN_MAESTRO.md`) la IA solo trabaja sobre
telemetría real (`telemetria_promedios`, ver `src/api/services/telemetria_ia.py`).
Sin sensores, los módulos dicen "Sin datos de sensores: la detección requiere
telemetría real" y no generan alertas. Este script se conserva solo como
histórico; no debe usarse para alimentar la IA.
