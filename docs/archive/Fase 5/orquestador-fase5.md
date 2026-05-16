# 🎼 ORQUESTADOR — Fase 5: IA Predictiva Ligera

## Estado
- Fase actual: 5
- Dependencia: Fase 4 completada (50 tests passing)
- BLOCKER: No hay datos históricos suficientes en `resultados_simulacion`
- Solución al BLOCKER: Paso 5A (Siembra de Datos)

## Vista General

```
5A ──> 5B ──> 5C ──> 5D ──> 5E ──> 5F ──> 5G
│       │       │       │       │       │       │
Siembra Infra   ETL     N-HiTS  STUMPY  Router  Tests
Datos   Docker   Datos   Train   Anom.   KPIs   Pytest
```

## Regla de Ejecución
**NO avances al siguiente paso hasta que el paso actual esté verificado.**
Si el paso dice "PAUSA — Verificar", detente y espera confirmación del usuario.

---

## PASO 5A: Siembra de Datos Históricos

### Archivo de instrucciones
`.agents/workflows/5a-siembra-datos.md`

### Qué se construye
- Script `src/scripts/sembrar_datos.py`
- Ejecuta 720 simulaciones WNTR (30 días × 24 horas)
- Inserta en `resultados_simulacion` con timestamps progresivos
- Agrega variación realista (patrón diurno + ruido ±5%)

### Verificación (PAUSA)
```sql
SELECT COUNT(*), MIN(timestamp), MAX(timestamp) 
FROM resultados_simulacion;
-- Esperado: ~millones de registros, 30 días de rango
```

### ⚠️ NO continuar hasta tener ≥ 336 registros por nodo

---

## PASO 5B: Infraestructura Docker

### Archivo de instrucciones
`.agents/workflows/5b-infraestructura.md`

### Qué se construye
- Modificación de `Dockerfile` (PyTorch CPU, eliminar CmdStan)
- Modificación de `requirements.txt` (neuralforecast, stumpy)
- Crear directorios `/app/ia/datasets/` y `/app/ia/modelos/`
- Reconstruir imagen: `docker compose build api`

### Verificación (PAUSA)
```bash
docker exec bm_app python -c "import torch; print(torch.__version__)"
docker exec bm_app python -c "import neuralforecast; print('OK')"
docker exec bm_app python -c "import stumpy; print('OK')"
```

### ⚠️ NO continuar hasta que las 3 importaciones funcionen

---

## PASO 5C: ETL de Datos

### Archivo de instrucciones
`.agents/workflows/5c-etl-datos.md`

### Qué se construye
- Función `_preparar_dataset_global()` dentro de `src/api/tasks/ai_tasks.py`
- Extrae de `resultados_simulacion`, filtra nodos con ≥ 336 registros
- Transforma a formato NeuralForecast: `unique_id | ds | y`
- Normaliza con MinMaxScaler por nodo
- Guarda en `/app/ia/datasets/dataset_global.parquet`

### Verificación (PAUSA)
```bash
docker exec bm_app python -c "
import pandas as pd
df = pd.read_parquet('/app/ia/datasets/dataset_global.parquet')
print(df.columns.tolist())
print(df.shape)
"
# Esperado: ['unique_id', 'ds', 'y'] y shape (N, 3)
```

### ⚠️ NO continuar hasta ver exactamente 3 columnas con esos nombres

---

## PASO 5D: Entrenamiento N-HiTS

### Archivo de instrucciones
`.agents/workflows/5d-nhits-entrenamiento.md`

### Qué se construye
- Task Celery `entrenar_nhits()` en `src/api/tasks/ai_tasks.py`
- Registra en `celery_app.py` beat schedule (cada 6 horas)
- Entrena UN SOLO modelo global para toda la red
- Guarda en `/app/ia/modelos/global_nhits/`
- Guarda scaler en `/app/ia/modelos/scaler_global.pkl`

### Verificación (PAUSA)
```bash
# Ejecutar manualmente una vez:
docker exec bm_app python -c "
from src.api.tasks.ai_tasks import entrenar_nhits
resultado = entrenar_nhits()
print(resultado)
"
# Esperado: "N-HiTS entrenado: X nodos, Y total registros"
```

### ⚠️ NO continuar hasta ver el mensaje de éxito

---

## PASO 5E: Detección de Anomalías STUMPY

### Archivo de instrucciones
`.agents/workflows/5e-stumpy-anomalias.md`

### Qué se construye
- Task Celery `detectar_anomalias_stumpy()` en `src/api/tasks/ai_tasks.py`
- Registra en `celery_app.py` beat schedule (cada 5 minutos)
- Calcula Matrix Profile por nodo
- Si discordancia > percentil 95 → INSERT en tabla `alertas`

### Verificación (PAUSA)
```bash
docker exec bm_app python -c "
from src.api.tasks.ai_tasks import detectar_anomalias_stumpy
resultado = detectar_anomalias_stumpy()
print(resultado)
"
# Esperado: "STUMPY: X nodos analizados, Y anomalías detectadas"
```

### ⚠️ NO continuar hasta ver el mensaje de éxito

---

## PASO 5F: Router de KPIs (Inferencia)

### Archivo de instrucciones
`.agents/workflows/5f-router-kpis.md`

### Qué se construye
- Router `src/api/routers/kpis.py`
- Endpoint `GET /api/v1/kpis/prediccion_demanda?nodos=J-105,J-110`
- Registra router en `src/api/main.py`

### Verificación (PAUSA)
```bash
curl -s http://localhost:8000/api/v1/kpis/prediccion_demanda?nodos=J-105 \
  -H "Authorization: Bearer $TOKEN" | jq
# Esperado: JSON con predicciones de 24 horas
```

### ⚠️ NO continuar hasta ver el JSON con predicciones

---

## PASO 5G: Tests Automatizados

### Archivo de instrucciones
`.agents/workflows/5g-tests-ia.md`

### Qué se construye
- `tests/test_ia.py` con tests mockeados
- Zero regressions contra Fases 1-4

### Verificación (FINAL)
```bash
docker exec -e PYTHONPATH=/app/src bm_app python -m pytest tests/ -v --tb=short
# Esperado: 50+ tests passing, 0 failures
```

### ✅ FASE 5 COMPLETA cuando todos los tests pasen

---

## Checklist Final de Fase 5

- [ ] Script de siembra ejecutado con éxito
- [ ] PyTorch CPU instalado sin CUDA
- [ ] neuralforecast y stumpy importan correctamente
- [ ] dataset_global.parquet tiene formato `unique_id | ds | y`
- [ ] Modelo N-HiTS entrenado y guardado
- [ ] STUMPY detecta anomalías e inserta en `alertas`
- [ ] Endpoint `/prediccion_demanda` retorna JSON
- [ ] Tests pasan (50 anteriores + nuevos)
- [ ] Celery beat registrado con las 2 nuevas tareas
- [ ] Zero regressions en Fases 1-4