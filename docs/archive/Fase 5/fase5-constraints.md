# 🚨 REGLAS INQUEBRANTABLES — Fase 5

## Estas reglas son LEY. Si las violas, el sistema colapsa.

---

## 1. PROHIBIDO: Entrenamiento por Nodo (Bucle Local)

```python
# ❌ NUNCA ESCRIBIR ESTO:
for nodo_id in lista_nodos:
    df_nodo = df[df["unique_id"] == nodo_id]
    model = NHiTS(...)
    nf = NeuralForecast(models=[model], freq='H')
    nf.fit(df_nodo)  # ESTO COLAPSA CELERY (días de ejecución)

# ✅ SIEMPRE: Entrenamiento Global
df["unique_id"] = df["nodo_id"]  # La columna DEBE llamarse unique_id
nf = NeuralForecast(models=[NHiTS(h=24, input_size=48, max_steps=1000)], freq='H')
nf.fit(df)  # UN SOLO fit() para TODA la red
```

**Por qué:** N-HiTS procesa todos los nodos en batch. Un bucle for destruye la optimización y tardaría días.

---

## 2. PROHIBIDO: Instalar PyTorch con CUDA

```python
# ❌ NUNCA en requirements.txt:
# torch>=2.0.0

# ❌ NUNCA en Dockerfile:
# pip install torch

# ✅ SIEMPRE en Dockerfile (ANTES de requirements.txt):
ENV TORCH_CUDA=0
RUN pip install torch==2.2.0 --index-url https://download.pytorch.org/whl/cpu
```

**Por qué:** El servidor no tiene GPU. Instalar CUDA suma 2GB inútiles y puede fallar en compilación.

---

## 3. OBLIGATORIO: Formato NeuralForecast

```python
# El DataFrame DEBE tener exactamente 3 columnas con estos nombres:
# unique_id (String) | ds (Datetime SIN timezone) | y (Float)

# ❌ NUNCA:
df.columns = ["nodo_id", "timestamp", "demanda"]

# ✅ SIEMPRE:
df = df.rename(columns={"nodo_id": "unique_id", "timestamp": "ds", "demanda": "y"})
df["ds"] = pd.to_datetime(df["ds"], utc=True).dt.tz_localize(None)
```

**Por qué:** NeuralForecast falla silenciosamente si los nombres no coinciden exactamente.

---

## 4. PROHIBIDO: Usar MLflow para STUMPY

```python
# ❌ NUNCA:
mlflow.log_model(stumpy_model, "stumpy")

# ✅ STUMPY no tiene modelo. Es una función matemática:
mp = stumpy.stump(serie, m=24)
discord_idx = np.argmax(mp[:, 0])
```

**Por qué:** STUMPY es un algoritmo de distancia (Matrix Profile), no un modelo de Machine Learning. No hay nada que guardar ni versionar.

---

## 5. OBLIGATORIO: Queue de Celery Correcto

```python
# ❌ NUNCA poner tareas de IA en el queue "simulacion":
# @celery.task(queue="simulacion")  # ESTE ES EXCLUSIVO DE WNTR

# ✅ SIEMPRE usar queue "general":
@celery.task(name="src.api.tasks.ai_tasks.entrenar_nhits", queue="general")
@celery.task(name="src.api.tasks.ai_tasks.detectar_anomalias_stumpy", queue="general")
```

**Por qué:** El queue "simulacion" tiene concurrency=1 porque WNTR no es thread-safe. Las tareas de IA pueden correr en paralelo (concurrency=4).

---

## 6. OBLIGATORIO: Normalizar ANTES de entrenar

```python
# ❌ NUNCA pasar demanda bruta a N-HiTS:
# df["y"] = df["demanda"]  # Si la Fase 3 recalibra, esto explota

# ✅ SIEMPRE normalizar con MinMaxScaler POR NODO:
from sklearn.preprocessing import MinMaxScaler
scalers = {}
for nodo_id, grupo in df.groupby("unique_id"):
    scaler = MinMaxScaler()
    grupo["y"] = scaler.fit_transform(grupo["demanda"].values.reshape(-1, 1))
    scalers[nodo_id] = scaler
joblib.dump(scalers, "/app/ia/modelos/scaler_global.pkl")
```

**Por qué:** Una recalibración de demanda (Fase 3) multiplica valores por 2-3x. Sin normalización, N-HiTS detecta la recalibración como una "anomalía gigante".

---

## 7. OBLIGATORIO: Guardar Scaler con el Modelo

```python
# ❌ NUNCA guardar solo el modelo:
# nf.save("/app/ia/modelos/global_nhits/")
# (¿Cómo des-normalizas las predicciones?)

# ✅ SIEMPRE guardar scaler EN EL MISMO DIRECTORIO:
joblib.dump(scalers, "/app/ia/modelos/scaler_global.pkl")
```

**Por qué:** Sin el scaler, las predicciones vienen en formato 0-1 y no se pueden convertir a L/s reales.

---

## 8. OBLIGATORIO: Des-normalizar en Inferencia

```python
# ❌ NUNCA retornar valores normalizados al frontend:
# return {"demanda": 0.4521}  (¿Qué significa 0.4521 L/s?)

# ✅ SIEMPRE des-normalizar:
scaler = scalers[nodo_id]
valor_real = scaler.inverse_transform([[valor_normalizado]])[0][0]
return {"demanda_ls": round(max(0, valor_real), 4)}
```

**Por qué:** Grafana y los ingenieros necesitan L/s reales, no números entre 0 y 1.

---

## 9. PROHIBIDO: Entrenar sin verificar datos mínimos

```python
# ❌ NUNCA entrenar sin verificar:
# nf.fit(df)  # Si df tiene 10 registros, CRASHEA

# ✅ SIEMPRE verificar antes:
MIN_REGISTROS = 336  # 14 días × 24 horas
conteo = df.groupby("unique_id").size()
nodos_validos = conteo[conteo >= MIN_REGISTROS].index
df = df[df["unique_id"].isin(nodos_validos)]
```

**Por qué:** N-HiTS con menos de 2 semanas de datos produce predicciones aleatorias.

---

## 10. OBLIGATORIO: SQLAlchemy Síncrono (como todo el proyecto)

```python
# ❌ NUNCA:
# async with async_session() as session:

# ✅ SIEMPRE:
with SessionLocal() as db:
    result = db.execute(text("SELECT ..."), {"param": valor})
```

**Por qué:** Todo BlueMetrics usa SQLAlchemy 2.x síncrono con psycopg2-binary. La Fase 5 no es la excepción.