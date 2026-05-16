# 🔍 STEP 5E — Detección de Anomalías con STUMPY

## Objetivo
Crear la task Celery que usa Matrix Profile (STUMPY) para detectar patrones anómalos de presión y generar alertas automáticas.

## Contexto Crítico
- STUMPY NO es Machine Learning. No hay `fit()`, no hay `predict()`, no hay modelo que guardar.
- STUMPY calcula distancias entre ventanas de tiempo. La ventana más "distinta" es la anomalía.
- `m=24` significa ventanas de 24 horas. Busca patrones diarios anómalos.
- El umbral NO es fijo. Usar percentil 95 del Matrix Profile como umbral dinámico.
- Si se detecta anomalía, insertar en la tabla `alertas` existente (Fase 2).
- La task debe ir al queue `general`, NUNCA al queue `simulacion`.

## Archivo a Modificar
`src/api/tasks/ai_tasks.py` — Agregar la task después de entrenar_nhits.

## Código a Generar

```python
# Agregar estos imports al inicio del archivo:
import stumpy


# Función auxiliar para clasificar el tipo de anomalía:
def _clasificar_anomalia_stumpy(presion_actual: float, demanda_actual: float, delta_presion: float) -> dict:
    """
    Clasifica el tipo de anomalía basado en las señales.
    
    Returns:
        dict con tipo, severidad, descripcion, accion_sugerida
    """
    if presion_actual < 10:
        return {
            "tipo": "presion_critica",
            "severidad": "critica",
            "descripcion": f"Presión {presion_actual:.1f} mca — por debajo del mínimo normativo (10 mca). Posible fuga o bloqueo.",
            "accion_sugerida": "Verificar campo. Enviar cuadrilla si persiste más de 1 hora.",
        }
    elif delta_presion < -5:
        return {
            "tipo": "caida_presion_brusca",
            "severidad": "alta",
            "descripcion": f"Caída de presión de {abs(delta_presion):.1f} mca en las últimas 24h. Patrón atípico vs historial.",
            "accion_sugerida": "Revisar operacion de valvulas cercanas. Verificar SCADA si disponible.",
        }
    elif demanda_actual == 0 and presion_actual > 20:
        return {
            "tipo": "demanda_cero_anomala",
            "severidad": "media",
            "descripcion": "Demanda cero con presión alta. Posible medidor dañado o cierre no registrado.",
            "accion_sugerida": "Verificar estado de conexion en campo.",
        }
    else:
        return {
            "tipo": "patron_atipico",
            "severidad": "media",
            "descripcion": f"Patrón de presión/demanda atípico vs los últimos 7 días (discordancia STUMPY alta).",
            "accion_sugerida": "Monitorear. Si persiste 3+ horas, escalar a ingeniero.",
        }


# Agregar esta task después de entrenar_nhits():

def detectar_anomalias_stumpy() -> str:
    """
    Detecta anomalías en presión usando Matrix Profile (STUMPY).
    Genera alertas en la tabla 'alertas' si encuentra discordancias.
    
    Returns:
        str con resumen de la detección
    """
    logger.info("🔍 Iniciando detección de anomalías STUMPY...")
    
    # 1. Extraer datos de los últimos 7 días
    with SessionLocal() as db:
        rows = db.execute(text("""
            SELECT 
                nodo_id,
                timestamp,
                presion,
                demanda
            FROM resultados_simulacion
            WHERE timestamp > NOW() - INTERVAL '7 days'
              AND presion IS NOT NULL
            ORDER BY nodo_id, timestamp
        """)).fetchall()
    
    if not rows:
        return "Sin datos para analizar (últimos 7 días vacíos)"
    
    df = pd.DataFrame(rows, columns=["nodo_id", "timestamp", "presion", "demanda"])
    df["timestamp"] = pd.to_datetime(df["timestamp"], utc=True)
    
    # 2. Obtener municipios para las alertas
    with SessionLocal() as db:
        nodo_municipio = {}
        mun_rows = db.execute(text("""
            SELECT n.id, n.municipio_id FROM nodos n
        """)).fetchall()
        for nodo_id, mun_id in mun_rows:
            nodo_municipio[nodo_id] = mun_id
    
    # 3. Analizar cada nodo
    nodos_analizados = 0
    anomalias_detectadas = 0
    m = 24  # Ventana de 24 horas
    
    for nodo_id, grupo in df.groupby("nodo_id"):
        if len(grupo) < m * 2:  # Necesita al menos 48 horas
            continue
        
        nodos_analizados += 1
        presion_serie = grupo["presion"].values.astype(float)
        
        # 4. Calcular Matrix Profile
        mp = stumpy.stump(presion_serie, m=m)
        
        # 5. El valor más alto es la discordancia (anomalía más grande)
        discord_idx = int(np.argmax(mp[:, 0]))
        anomaly_score = float(mp[discord_idx, 0])
        
        # 6. Umbral dinámico: percentil 95 del Matrix Profile
        umbral = float(np.percentile(mp[:, 0], 95))
        
        if anomaly_score > umbral:
            # 7. Obtener datos del punto anómalo
            idx_real = discord_idx + m - 1  # Ajustar índice al punto central de la ventana
            if idx_real >= len(grupo):
                idx_real = len(grupo) - 1
            
            presion_actual = float(grupo.iloc[idx_real]["presion"])
            demanda_actual = float(grupo.iloc[idx_real]["demanda"])
            timestamp_anomalia = grupo.iloc[idx_real]["timestamp"]
            
            # Calcular delta de presión (vs promedio del nodo)
            presion_promedio = float(grupo["presion"].mean())
            delta_presion = presion_actual - presion_promedio
            
            # 8. Clasificar anomalía
            info_anomalia = _clasificar_anomalia_stumpy(presion_actual, demanda_actual, delta_presion)
            
            # 9. Insertar alerta (solo si no existe una reciente para el mismo nodo)
            municipio_id = nodo_municipio.get(nodo_id)
            if not municipio_id:
                continue
            
            with SessionLocal() as db:
                # Verificar si ya hay una alerta reciente (última hora) para este nodo
                existente = db.execute(text("""
                    SELECT id FROM alertas 
                    WHERE nodo_id = :nodo 
                      AND tipo = :tipo 
                      AND atendida_en IS NULL
                      AND creada_en > NOW() - INTERVAL '1 hour'
                """), {
                    "nodo": nodo_id,
                    "tipo": info_anomalia["tipo"],
                }).fetchone()
                
                if not existente:
                    db.execute(text("""
                        INSERT INTO alertas 
                        (municipio_id, nodo_id, tipo, severidad, descripcion, accion_sugerida)
                        VALUES (:mun, :nodo, :tipo, :sev, :desc, :accion)
                    """), {
                        "mun": municipio_id,
                        "nodo": nodo_id,
                        "tipo": info_anomalia["tipo"],
                        "sev": info_anomalia["severidad"],
                        "desc": info_anomalia["descripcion"],
                        "accion": info_anomalia["accion_sugerida"],
                    })
                    db.commit()
                    anomalias_detectadas += 1
                    logger.warning(
                        f"   ⚠️ Anomalía [{info_anomalia['tipo']}] en {nodo_id}: "
                        f"score={anomaly_score:.2f}, umbral={umbral:.2f}"
                    )
    
    resultado = f"STUMPY: {nodos_analizados} nodos analizados, {anomalias_detectadas} anomalías nuevas"
    logger.info(f"   {resultado}")
    return resultado
```

## Registro en Celery Beat

Modificar `src/core/celery_app.py`:

**Agregar al `beat_schedule` (junto con la de N-HiTS):**
```python
"detectar-anomalias-stumpy": {
    "task": "src.api.tasks.ai_tasks.detectar_anomalias_stumpy",
    "schedule": crontab(minute="*/5"),  # Cada 5 minutos
    'options': {'queue': 'general'},  # NUNCA 'simulacion'
},
```

## Ejecución Manual

```bash
docker exec -e PYTHONPATH=/app/src bm_app python -c "
from src.api.tasks.ai_tasks import detectar_anomalias_stumpy
resultado = detectar_anomalias_stumpy()
print(resultado)
"
```

## Verificación

```sql
-- Verificar alertas generadas:
SELECT tipo, severidad, nodo_id, descripcion, creada_en 
FROM alertas 
WHERE tipo IN ('presion_critica', 'caida_presion_brusca', 'patron_atipico')
ORDER BY creada_en DESC 
LIMIT 10;
```

## Tiempo Estimado
- 200 nodos con 168 horas cada uno: ~5-10 segundos
- STUMPY es extremadamente rápido (algoritmo O(n²) optimizado con Numba)

## ⚠️ Errores Comunes

| Error | Causa | Fix |
|-------|-------|-----|
| `ValueError: The time series is too short` | Menos de `m*2` registros por nodo | Aumentar días de siembra o bajar `m` a 12 |
| Demasiadas alertas | Umbral percentil 95 muy bajo para red variable | Cambiar a percentil 98 o 99 |
| Cero anomalías | Datos muy uniformes (sin variación) | Normal en primera semana; mejora con más datos |
| `nodo_id` no encontrado en `nodo_municipio` | Nodos en simulación no están en tabla `nodos` | Verificar importación de red (Fase 1) |