# 🧠 STEP 5D — Entrenamiento Global N-HiTS

## Objetivo
Crear la task Celery que entrena UN SOLO modelo N-HiTS para toda la red hidráulica.

## Contexto Crítico
- N-HiTS aprende TODOS los nodos al mismo tiempo. NO usar bucle `for nodo in nodos`.
- El modelo se guarda como una carpeta (no .pkl) en `/app/ia/modelos/global_nhits/`.
- `max_steps=1000` es un buen balance entre calidad y tiempo en CPU.
- `input_size=48` (mira 2 días atrás) y `h=24` (predice 24 horas).
- La task debe ir al queue `general` (concurrency=4), NUNCA al queue `simulacion`.

## Archivo a Modificar
`src/api/tasks/ai_tasks.py` — Agregar la task después de la función ETL.

## Código a Generar

```python
# Agregar estos imports al inicio del archivo (junto con los existentes):
from neuralforecast import NeuralForecast
from neuralforecast.models import NHiTS


# Agregar esta función después de _preparar_dataset_global():

def entrenar_nhits() -> str:
    """
    Entrena un modelo N-HiTS global para toda la red.
    
    Returns:
        str con resumen del entrenamiento
    """
    logger.info("🧠 Iniciando entrenamiento N-HiTS global...")
    
    # 1. Preparar dataset (ETL)
    info_etl = _preparar_dataset_global()
    
    # 2. Cargar dataset
    df = pd.read_parquet(info_etl["ruta_dataset"])
    logger.info(f"   Dataset cargado: {df.shape}")
    
    # 3. Configurar modelo N-HiTS
    # h=24: predecir 24 horas
    # input_size=48: mirar 48 horas hacia atrás
    # max_steps=1000: iteraciones de entrenamiento (compromiso calidad/tiempo en CPU)
    # learning_rate=1e-3: tasa de aprendizaje estándar
    modelo = NHiTS(
        h=24,
        input_size=48,
        max_steps=1000,
        learning_rate=1e-3,
        scaler_type='standard',  # NeuralForecast normaliza internamente también
        dropout=0.1,
    )
    
    # 4. Envolver en NeuralForecast
    nf = NeuralForecast(
        models=[modelo],
        freq='H',  # Frecuencia horaria
    )
    
    # 5. Entrenar (UN SOLO fit para TODA la red)
    logger.info(f"   Entrenando {info_etl['nodos_entrenados']} nodos en paralelo...")
    nf.fit(df=df)
    logger.info("   ✅ Entrenamiento completado")
    
    # 6. Guardar modelo
    ruta_modelo = "/app/ia/modelos/global_nhits"
    # Si ya existe un modelo anterior, eliminarlo
    import shutil
    if os.path.exists(ruta_modelo):
        shutil.rmtree(ruta_modelo)
    
    nf.save(ruta_modelo)
    logger.info(f"   Modelo guardado: {ruta_modelo}")
    
    # 7. Guardar metadatos del entrenamiento
    metadatos = {
        "fecha_entrenamiento": datetime.now(timezone.utc).isoformat(),
        "nodos_entrenados": info_etl["nodos_entrenados"],
        "nodos_descartados": info_etl["nodos_descartados"],
        "total_registros": info_etl["total_registros"],
        "h": 24,
        "input_size": 48,
        "max_steps": 1000,
        "ruta_dataset": info_etl["ruta_dataset"],
    }
    ruta_metadatos = "/app/ia/modelos/global_nhits/metadatos.json"
    import json
    with open(ruta_metadatos, "w") as f:
        json.dump(metadatos, f, indent=2)
    
    return (
        f"N-HiTS entrenado: {info_etl['nodos_entrenados']} nodos, "
        f"{info_etl['total_registros']:,} registros, "
        f"{info_etl['nodos_descartados']} descartados"
    )
```

## Registro en Celery Beat

Modificar `src/core/celery_app.py`:

**Agregar al `include`:**
```python
include=[
    # ... existentes ...
    "src.api.tasks.ai_tasks",  # ← AGREGAR
]
```

**Agregar al `beat_schedule`:**
```python
"entrenar-nhits": {
    "task": "src.api.tasks.ai_tasks.entrenar_nhits",
    "schedule": crontab(minute=0, hour="*/6"),  # Cada 6 horas
    'options': {'queue': 'general'},  # NUNCA 'simulacion'
},
```

## Ejecución Manual (para verificar)

```bash
docker exec -e PYTHONPATH=/app/src bm_app python -c "
from src.api.tasks.ai_tasks import entrenar_nhits
resultado = entrenar_nhits()
print(resultado)
"
```

## Tiempo Estimado
- 200 nodos, max_steps=1000, CPU: ~10-15 minutos
- 500 nodos: ~30-40 minutos
- El primer entrenamiento es el más lento. Los siguientes (cada 6h) usan los pesos previos si se implementa `nf.fit(df, val_size=0)`.

## Verificación Post-Entrenamiento

```bash
# Verificar que la carpeta del modelo existe:
docker exec bm_app ls -la /app/ia/modelos/global_nhits/

# Verificar metadatos:
docker exec bm_app cat /app/ia/modelos/global_nhits/metadatos.json | python -m json.tool

# Probar carga del modelo:
docker exec bm_app python -c "
from neuralforecast import NeuralForecast
nf = NeuralForecast.load('/app/ia/modelos/global_nhits/')
print('✅ Modelo cargado correctamente')
print(f'Modelos: {nf.models}')
"
```

## ⚠️ Errores Comunes

| Error | Causa | Fix |
|-------|-------|-----|
| `KeyError: 'unique_id'` | El Parquet no tiene las 3 columnas correctas | Volver al paso 5C |
| `ValueError: ds must be datetime` | La columna `ds` no es datetime | Verificar `pd.to_datetime()` en ETL |
| `RuntimeError: CUDA out of memory` | PyTorch instaló CUDA | Reconstruir con `ENV TORCH_CUDA=0` |
| Entrenamiento > 2 horas | Demasiados nodos o max_steps muy alto | Reducir nodos o bajar max_steps a 500 |
| `File exists` al guardar | Modelo anterior sin eliminar | El `shutil.rmtree()` ya maneja esto |