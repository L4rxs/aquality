# Aquality: auditoría técnica para el piloto MinVivienda

**Fecha:** 22-nov-2026 · **Alcance:** `src/`, `sql/`, `docker-compose.yml`, `Dockerfile`, `requirements.txt`, `tests/`, `.github/workflows/`, `frontend/blue360platform`, modelos `epanet/modelos/*`
**Método:** lectura directa del código, no de los Markdown. Además se ejecutó WNTR (1.5.0, Python 3.13) en un entorno aislado sobre `epanet/modelos/red_cerete_profesional_v9/red_activa.inp`, para comprobar los supuestos del código sobre unidades e índices.

> **Conclusión corta:** la arquitectura es correcta y sirve: FastAPI, colas Celery separadas, PostGIS, MapLibre, un worker WNTR serializado y migraciones idempotentes. La parte de **ciencia hidráulica**, que es lo que el Ministerio va a revisar, tiene errores silenciosos. La calibración no calibra, la serie temporal simulada se aplana sola, la "fusión" con sensores compara contra horas equivocadas y el frontend muestra números aleatorios cuando falla el backend. Ninguno de estos errores produce una excepción. Todos producen pantallas bonitas con datos incorrectos. Es la peor clase de fallo para presentar ante un ente técnico.

---

## MISIÓN 1: Auditoría forense y madurez real

### 1.1 Clasificación por módulo

| Módulo | Evidencia en el código | Estado real |
|---|---|---|
| **API FastAPI, routers, RBAC con JWT (cookie HttpOnly + Bearer)** | `src/api/main.py`, `src/api/core/security.py` (`SECRET_KEY` obligatorio, HS256) | **Producción, con deuda menor** |
| **Infraestructura Docker** (PostGIS 15, Redis, colas `general`/`simulacion`/`ml`, beat, Martin, Grafana, Caddy) | `docker-compose.yml`, `celery_app.py` | **Beta funcional.** Hay que fijar `martin:latest` y separar el compose de desarrollo del de piloto |
| **Esquema SQL y migraciones** | `sql/schema.sql` + 003…017; PK compuesta `(municipio_id, id)` | **Beta funcional.** Hay migraciones parche (014, 016, 017) que revelan deriva entre el esquema y el código; no hay herramienta de migración (Alembic) |
| **Importador `.inp` a PostGIS** | `src/epanet/importer.py` | **Beta con deuda grave**: supone que las coordenadas del `.inp` son lon/lat WGS84 (`importer.py:97`); las tuberías se dibujan como recta entre nodos, sin vértices; no hay validación topológica |
| **Simulación horaria** | `src/epanet/simulator.py`, `tasks/simulation_tasks.py` | **Beta con fallo silencioso crítico** (ver R1) |
| **Alertas de presión** | `simulator.py:239,261` | **Beta.** Umbrales fijos en código (10/70 mca); no son los de la Res. 0330 (ver Misión 4) |
| **Calibración por facturación** | `src/api/tasks/calibration.py` | **No funcional.** Corre de punta a punta pero el resultado es incorrecto (ver R2) |
| **Escenarios what-if / telecontrol** | `api/tasks/scenarios.py`, `scada_tasks.py` (copia temporal del `.inp`, base vs modificado) | **Beta funcional** en backend; el frontend lo enmascara con *fallback* aleatorio (R4) |
| **Calidad (cloro, edad del agua)** | `api/tasks/quality_tasks.py` | **Beta funcional**, sin validar contra mediciones |
| **Balance hídrico / IANC** | `api/tasks/balance_tasks.py` | **Conceptualmente inválido**: calcula el IANC a partir de **demandas simuladas** (`resultados_simulacion`), no de macromedición contra facturación. Un IANC simulado mide el modelo, no las pérdidas |
| **Telemetría IoT** | `routers/telemetria.py`, `tasks/telemetry_tasks.py`, `sql/008` | **Beta. Ingesta real, fusión defectuosa** (R3). No hay dispositivos reales, no hay carga CSV y no existe flujo para lecturas manuales |
| **IA N-HiTS** | `api/tasks/ai_tasks.py` | **Stub disfrazado.** Entrena **sobre la salida del propio simulador** (aprende el patrón `PAT_DOM` del `.inp`) y **nunca escribe** en `predicciones_demanda`: ningún código hace `INSERT` en esa tabla. `overview.py` y `kpis.py` leen una tabla vacía |
| **IA STUMPY** | `ai_tasks.py:239-357` | **Genera falsos positivos por diseño**: `argmax(mp) > percentile(mp,95)` es casi siempre verdadero (`ai_tasks.py:294-298`), así que produce una "anomalía" por nodo cada vez que corre, sobre datos sintéticos. Además el mapa nodo→municipio ignora la PK compuesta (`ai_tasks.py:273`) y `detecciones_anomalias` tampoco se escribe |
| **Reportes PDF** | `report_tasks.py` (reportlab, SHA-256, tabla inmutable) | **Beta funcional, muy básico** (párrafos sin mapas ni tablas normativas) |
| **Scheduler** | `src/orchestrator/scheduler.py` | **Código muerto.** Está desactivado en `main.py` y Celery Beat lo reemplazó. Conviene borrarlo para que nadie lo reactive |
| **Acceso a datos** | psycopg2 crudo en `simulator.py`, `importer.py`, `db/database.py`, `core/database.py`; SQLAlchemy Core en API y tareas | **Deuda técnica**: dos *drivers*, tres módulos de conexión, dos raíces de import (`src.core.config` frente a `core.config`), lo que da módulos duplicados en memoria |
| **Frontend `blue360platform`** (Next 16, React 19, MapLibre 5, React Query, Zustand) | `src/app/(platform)/*` | **Beta visual alta, beta funcional baja**: el diseño está pulido, pero varios módulos sustituyen la respuesta real por *mocks* |
| **Tests** | `tests/` (unos 105, de integración con BD), CI con servicios Postgres y Redis | **Beta.** Los E2E de Playwright usan `?test=true`, que **desconecta la red** en los hooks (`useSimulacion.ts:76`, `useTelecontrol.ts:93`): prueban la UI contra *mocks*, no el sistema |

### 1.2 Madurez real

| Dimensión | % | Comentario |
|---|---|---|
| Infraestructura / plataforma | **65 %** | Contenedores, colas, auth y CI existen y funcionan |
| Motor hidráulico (simular y persistir) | **45 %** | WNTR corre bien (0,18 s para 1.585 nodos), pero la persistencia degrada la serie |
| Ciencia de datos (calibración, fusión, IA) | **15 %** | Hoy nada de esto produce un resultado válido |
| Producto (flujos completos y confiables para un usuario externo) | **30 %** | Las demos funcionan con el guion del equipo; fallan con datos de un tercero |
| **Global ponderado** | **≈ 35–40 %** | La documentación (README: "Fases 1–9.1 ✅") sobrestima el estado en unos 40 puntos |

Un dato que el Ministerio va a notar: los modelos `sahagun`, `san_carlos` y `cienaga_de_oro` son **plantillas clonadas**. Contienen nodos llamados `RIO_SINU` y `PTAP_CERETE` con coordenadas casi idénticas, y Cereté "básico" tiene **17 nodos**. El único modelo con densidad realista es `red_cerete_profesional_v9`: 1.585 nudos y 1.583 tuberías, de las cuales **1.475 son de 13 mm**, es decir, acometidas modeladas como tramos. Es una red prácticamente ramificada. Su presión mínima simulada es de **2,37 mca**.

### 1.3 Los 5 fallos silenciosos que pueden romper una demo en vivo

**R1. La serie de presiones se aplana sola** (`simulator.py:340-367` + `:167`).
Cada corrida horaria simula 24 h y escribe las horas EPANET 0…23 en la ventana `[ahora-24h, ahora-1h]` con `ON CONFLICT DO NOTHING`. Las 23 horas anteriores ya existen y se descartan; solo entra la hora nueva, que **siempre es la hora 23 del patrón**. Tras 24 h de *beat*, todas las horas almacenadas contienen el valor de la hora 23. Se pierde la curva diaria (pico de las 7:00, valle nocturno), y por eso STUMPY y N-HiTS trabajan sobre una serie casi constante. Además, el patrón queda desfasado del reloj: la hora 0 del patrón (medianoche) se escribe a la hora en que corrió el *beat*. Las calibraciones o los cambios de modelo tardan 24 h en verse.
*Cómo confirmarlo:* `SELECT nodo_id, stddev(presion) FROM resultados_simulacion WHERE timestamp > now()-'72h' GROUP BY 1 ORDER BY 2 LIMIT 20;` (una desviación cercana a 0 confirma el problema).

**R2. La calibración siempre "tiene éxito" y triplica demandas** (`calibration.py:362-369`, `:432`).
- WNTR guarda las demandas en **m³/s** (SI) aunque el `.inp` esté en LPS; esto se verificó ejecutando WNTR. El código las trata como L/s, así que `factor_raw` sale unas 1.000 veces mayor, se recorta a **3,0** y **cada nodo emparejado queda con el triple de demanda**.
- Para el MAE se pregunta `nodo_id in presiones_sim.index`, pero el índice de WNTR es el **tiempo** y los nodos están en las **columnas**, así que la condición nunca se cumple (verificado). El MAE queda en `None`, el estado en `'exitoso'`, el `.inp` se sobrescribe y **nunca se revierte**.
- Aunque funcionara, el MAE se calcula contra `resultados_simulacion`, es decir, contra el propio modelo y no contra mediciones. Es circular.
- Hay 41 *backups* en `epanet/calibrados/cerete/`: la red activa de Cereté **ya fue modificada** varias veces por este proceso (la suma de demandas pasó de 51,5 a 58,64 L/s).

**R3. La fusión gemelo-sensor compara horas que no corresponden** (`telemetria.py:191`, `telemetry_tasks.py`).
El endpoint `/fusion/{nodo}` hace `LEFT JOIN resultados_simulacion` **sin condición de tiempo**, lo que produce un producto cartesiano: cada medición se compara con cualquier hora simulada. La tarea periódica compara contra "la última fila simulada" y no contra la hora de la medición. Con R1 de por medio, el delta es ruido. También falta un FK en `telemetria_raw`: un `nodo_id` inexistente se acepta en la ingesta y después revienta el `INSERT` de promedios (que sí tiene FK) para **todo el lote** de los 5 minutos.

**R4. El frontend inventa resultados cuando el backend falla.**
- Telecontrol: si la API falla, `useTelecontrol.ts:255-300` produce un "impacto" con `Math.random()` y nodos ficticios `N-101`, `N-120`…
- Escenarios: `useSimulacion.ts:95-110` crea escenarios en memoria con IDs aleatorios.
- Anomalías: `useAnomalias.ts:141,148` muestra `ANOMALIAS_MOCK` si la API está vacía **o** caída.
- El redirect por 401 está comentado (`client.ts:53`): una sesión vencida no lleva al login, **se ven mocks**.

Ante MinVivienda, un número aleatorio presentado como resultado hidráulico destruye la credibilidad del producto. Esto se debe eliminar en la semana 1.

**R5. Errores tragados y tareas que reportan éxito en falso.**
- `simulate_municipio()` **devuelve** `{'success': False}` en lugar de lanzar la excepción, así que Celery marca SUCCESS y nunca reintenta (`simulation_tasks.py:36`).
- `save_results_to_db` inserta fila por fila y silencia los errores con `logger.debug` (`simulator.py:174`). Si falla una fila, la transacción queda abortada y fallan todas las siguientes sin que nadie se entere.
- `export-inp` busca la carpeta por `nombre.lower()` en vez de `codigo` (`red.py:311`): con "Cereté" o "Ciénaga de Oro" responde 404 y el motor WASM del navegador no carga.
- La cola `simulacion` tiene concurrencia 1 y recibe el *beat* horario (N municipios), la calidad cada 4 h (2 simulaciones por municipio), las calibraciones, los escenarios y las cargas de red. Un "simular escenario" en vivo puede quedar **varios minutos detrás de la cola** si coincide con el *beat*.

---

## MISIÓN 2: Respuesta a MinVivienda sobre fiabilidad y mediciones de campo

### 2.1 Cómo funciona hoy (respuesta honesta)

- **Duda A:** el gemelo resuelve las ecuaciones de conservación de masa y energía (Hazen-Williams, EPANET 2.2 vía WNTR) para **todos** los nudos a partir de la topología, los diámetros, la rugosidad C, las cotas, las demandas y las condiciones de borde (nivel de tanque y PTAP). No necesita un sensor por esquina porque la física interpola entre los puntos conocidos. Su **confiabilidad depende de la calidad de las entradas** y debe **demostrarse** comparando contra mediciones. Hoy **no existe esa demostración**: no hay mediciones reales cargadas, la calibración está rota (R2) y el MAE es circular.
- **Duda B:** el endpoint `POST /api/v1/telemetria/ingesta` acepta JSON (rol ingeniero o admin), pero no hay pantalla, ni CSV, ni lectura manual con coordenada, ni asociación GPS→nodo, ni registro del instrumento, ni ajuste del modelo a partir de la medición.

### 2.2 Modelo de confianza por nodo (backend)

Nueva tabla `confianza_nodo`, recalculada después de cada simulación o calibración:

| Nivel | Color | Criterio |
|---|---|---|
| **N0. Solo topología** | gris | Cota por defecto (0) o ausente, demanda 0 o asignada uniformemente |
| **N1. Simulado** | azul claro | Datos de diseño del `.inp` completos (cota, diámetro, C) |
| **N2. Calibrado por facturación** | azul | Demanda base derivada de suscriptores reales asignados (≤100 m), con fecha del periodo |
| **N3. Validado en campo** | verde / ámbar / rojo | Hay una medición física a ≤ *d* saltos hidráulicos y menos de *T* días; el color depende de \|Δ\| (verde ≤ 2 mca, ámbar 2–5, rojo > 5) |

Cálculo de la **incertidumbre** (banda ±σ en mca):
1. **Propagación Monte Carlo** (barata con EPANET: 0,18 s por corrida para 1.585 nodos; 200 corridas tardan unos 40 s en el worker): muestrear C ~ U(C±15 %), demanda ~ N(μ, 20 %) (o 8 % si está calibrada) y cota ± 1 m si no viene de DEM o topografía. El resultado es σ_presión por nodo y hora. Se guarda como `presion_p05` y `presion_p95`.
2. **Decaimiento por distancia hidráulica** a la medición validada más cercana: la σ se reduce cerca de los puntos medidos.
3. Exponer `GET /api/v1/red/nodos/{id}/confianza` → `{nivel, sigma_mca, fuente, ultima_validacion, delta_mca}`.

**UX en el mapa:**
- Selector de capa "Presión | **Confianza** | Desviación campo".
- En la capa de confianza, el halo del nodo muestra el nivel N0–N3 y su tamaño crece con σ.
- Panel del nodo: "41,2 mca **±3,8** · Simulado (N1) · sin validación de campo" o "38,9 mca ±0,9 · Validado 14-nov (manómetro M-07, Δ −1,2 mca)".
- Indicador global en la barra superior: "**Cobertura de validación: 12 % de nodos a ≤ 300 m de una medición**". Este número le responde al Ministerio sin necesidad de explicaciones.

### 2.3 Ingesta de mediciones de campo (flujo a prueba de errores)

**Modelo de datos** (nueva migración `018_mediciones_campo.sql`):
```sql
CREATE TABLE instrumentos (id serial PK, municipio_id int, codigo text UNIQUE,
  tipo text CHECK (tipo IN ('manometro','datalogger','macromedidor')),
  marca text, rango_mca numeric, precision_mca numeric, certificado_calibracion text,
  vence_calibracion date);
CREATE TABLE campanas_medicion (id serial PK, municipio_id int, nombre text,
  responsable_id int REFERENCES usuarios, creada_en timestamptz DEFAULT now());
CREATE TABLE mediciones_campo (
  id bigserial PK, municipio_id int NOT NULL, campana_id int, instrumento_id int,
  nodo_id varchar(50), geom geometry(Point,4326) NOT NULL, precision_gps_m numeric,
  distancia_nodo_m numeric, timestamp timestamptz NOT NULL,
  tipo text CHECK (tipo IN ('presion','caudal','cloro')), valor numeric NOT NULL,
  cota_toma_m numeric,              -- altura del manómetro respecto a la rasante
  foto_url text, observacion text, estado text DEFAULT 'pendiente'
     CHECK (estado IN ('pendiente','aceptada','rechazada','outlier')),
  simulado_valor numeric, delta numeric, delta_pct numeric,  -- calculados
  creado_por int, creado_en timestamptz DEFAULT now(),
  FOREIGN KEY (municipio_id, nodo_id) REFERENCES nodos(municipio_id, id));
```

**Flujo A: lectura puntual con manómetro (PWA móvil, funciona sin conexión)**
1. Ruta `/campo` instalable como PWA, con cola offline en IndexedDB que se sincroniza con el endpoint `/sync` ya existente.
2. Botón **"Capturar en mi ubicación"**: toma el GPS con `enableHighAccuracy`, sugiere el **nodo más cercano** (`ST_DWithin` ≤ 30 m, configurable) y lo muestra sobre el mapa. Si la precisión GPS es mayor que la distancia al siguiente nodo, obliga a elegir el nodo a mano.
3. Formulario mínimo: instrumento (lista que **bloquea** instrumentos con calibración vencida), valor con su unidad (mca, psi o bar, **convertido en el servidor**), hora (por defecto la del dispositivo y editable), foto del manómetro (obligatoria en el piloto, como evidencia de interventoría) y altura de la toma.
4. Validaciones duras: rango físico del instrumento; timestamp ni futuro ni de más de 30 días; aviso si el valor supera ±3σ respecto de la banda simulada ("¿confirmas? podría ser error de lectura o una anomalía real").
5. Respuesta inmediata en pantalla: **"Medido 32,0 · Simulado 36,4 ±2,1 · Δ −4,4 mca (−12 %) · fuera de banda"**.

**Flujo B: CSV de data-logger (web)**
1. Asistente de 3 pasos: subir el archivo, **mapear columnas** (fecha, valor, unidad, zona horaria) con vista previa de 20 filas, y elegir nodo e instrumento.
2. Normaliza a UTC, detecta huecos y *spikes* (filtro de Hampel), remuestrea a 15 min y lo guarda en `telemetria_raw` con `fuente='datalogger'`.
3. Gráfico superpuesto de la **curva medida contra la simulada, alineadas por hora del día**, con RMSE, sesgo y correlación.

**Comparación correcta** (corrige R1 y R3): la presión simulada se interpola **a la hora exacta de la medición** dentro de una simulación diaria anclada al reloj (hora 0 del patrón = 00:00 hora Colombia). No vale "la última fila". Ver el arreglo de R1 en la Misión 3.

### 2.4 Recalibración automática (asimilar la medición)

Tarea `calibrar_con_mediciones(municipio_id, campana_id)` en la cola `simulacion`:
1. **Agrupar los parámetros** para que el problema esté bien planteado: unas pocas mediciones no pueden ajustar 1.583 rugosidades. Se agrupa la C por *(material, rango de diámetro, década de instalación)*, normalmente 4–10 grupos, y la demanda por **sector hidráulico o DMA** (factor multiplicador por zona).
2. **Función objetivo:** minimizar Σ wᵢ (P_medidaᵢ − P_simᵢ(θ))², con wᵢ = 1/σ²_instrumento, más una regularización λ‖θ − θ₀‖² que impide alejarse sin justificación de los valores de diseño.
3. **Optimizador:** `scipy.optimize.least_squares` con límites (C ∈ [60, 150], factor de demanda ∈ [0,5, 2,0]). Cada evaluación es una corrida EPANET de 0,2 s, así que 100–300 evaluaciones tardan menos de 1 min. Se pueden fijar las cotas de los tanques con las lecturas de nivel si las hay.
4. **Validación cruzada:** el 20 % de las mediciones queda fuera del ajuste. El ajuste se acepta solo si el RMSE de validación baja y además cumple el umbral (sugerido: ≤ 2 mca en 75 % de los puntos y ≤ 5 mca en 95 %; criterio de práctica internacional y parámetro ajustable).
5. **Versionado, no sobrescritura:** cada calibración crea `modelos_version(id, municipio_id, padre_id, sha256_inp, parametros_jsonb, metricas_jsonb, aprobado_por, estado)`. El `.inp` activo cambia **solo cuando un ingeniero aprueba**, y el rollback es un clic. Así se resuelve la cadena de *backups* sin trazabilidad que existe hoy.
6. Después de aprobar, se recalcula la confianza (N3) y se regenera el reporte "Informe de calibración", que contiene la tabla de mediciones, los deltas antes y después y el diagrama de dispersión medido contra simulado.

Mensaje para el Ministerio: *"El gemelo calcula toda la red con física. Cada medición de campo que ustedes tomen se convierte en un punto de control. El sistema ajusta automáticamente los parámetros inciertos, muestra cuánto mejoró el error y deja constancia firmada de cada versión del modelo."*

---

## MISIÓN 3: Plan de alistamiento (de "muy verde" a "listo para piloto")

### 3.1 Por qué se percibe verde

1. **Datos de juguete:** municipios clonados, Cereté con 17 nodos y la red v9 con presiones mínimas de 2 mca sin explicación.
2. **Módulos que prometen y no entregan:** N-HiTS muestra un forecast de demo (`DEMO_MODE`) porque la tabla está vacía; STUMPY emite alertas en serie; el IANC se calcula sobre la simulación; el toggle "Activar IA" del formulario de carga no hace nada (`redes_tasks.py`: *"no implementada… omitiendo"*).
3. **Resultados no reproducibles** porque se mezclan *mocks* con la API (R4).
4. **Fricción operativa:** dos frontends más dos en `archive/` y otro en `blue360-reforma/`; Grafana coexistiendo con el hub; la marca mezcla BlueMetrics, Blue360 y Aquality (título de la API: "BlueMetrics API"); se loguea en consola cada request en producción (`client.ts`).
5. **Sin flujo de onboarding:** cargar un municipio real exige `.inp`, scripts manuales (`seed_demo`, `sembrar_datos`) y conocimiento interno.

### 3.2 Plan de choque de 4 semanas

**Semana 1: verdad antes que brillo (eliminar todo dato falso)**
- [ ] Quitar los *fallbacks* `Math.random`, `ANOMALIAS_MOCK` y los escenarios en memoria. Reemplazarlos por estados vacíos o de error explícitos: "Sin conexión al motor. No se muestran resultados." `DEMO_MODE` solo con una marca de agua visible.
- [ ] Reactivar el redirect por 401. Quitar los `console.log` de producción.
- [ ] **Arreglar R1:** simulación diaria anclada a 00:00 America/Bogota con `ON CONFLICT DO UPDATE` y `simulacion_id`. Las consultas leen "la última simulación válida" y no "la primera escrita". `COPY` o `execute_values` en vez de inserts fila por fila.
- [ ] **Arreglar R2:** convertir unidades (`base_value*1000`), MAE por `columns` y, mientras no haya mediciones, **desactivar el MAE circular**: el estado pasa a `"requiere_validacion"` y no a `"exitoso"`.
- [ ] **Arreglar R3:** el `JOIN` por hora y FK en `telemetria_raw`, o validar el nodo en la ingesta y devolver la fila rechazada en `errores[]`.
- [ ] **Arreglar R5:** que `simulate_municipio` lance excepciones; `export-inp` por `codigo`; registro de errores a nivel `warning`.
- [ ] Desactivar en el *beat* STUMPY y N-HiTS hasta tener datos reales. Esconder esas pantallas detrás de una bandera "Laboratorio IA".
- [ ] Restaurar la red de Cereté al *backup* original `20260428_150951` y congelarla como versión v1.

**Semana 2: onboarding de datos limpio y trazable**
- [ ] Nuevo asistente "Añadir red" (Misión 4.1): CRS, reporte de validación y vista previa en mapa **antes** de confirmar.
- [ ] Tabla `modelos_version` y flujo de aprobación (Misión 2.4).
- [ ] Importación de suscriptores y facturación (CSV con mapeo de columnas) y reporte de asignación espacial (% asignado, distancias).
- [ ] Ruta `/campo` (PWA) y asistente CSV de data-logger (Misión 2.3).
- [ ] Capa de confianza N0–N3 (Monte Carlo puede venir después; en el piloto basta con los niveles y una σ heurística).
- [ ] **Umbrales normativos en tabla** (`reglas_normativas`), no en el código; por población de diseño (Res. 0330 art. 61).

**Semana 3: hardening**
- [ ] Separar la cola: `simulacion_interactiva` (escenarios, validación de carga, campo) con un worker propio frente a `simulacion_batch` (*beat*, calidad). Usar `-Ofork --max-tasks-per-child=50` y `task_acks_late=True`. Cada tarea trabaja en `tempfile.mkdtemp()` con `file_prefix` propio. Hoy `EpanetSimulator` escribe `temp.inp/.rpt/.bin` en el CWD por defecto, y si se sube la concurrencia, dos tareas se pisan los archivos.
- [ ] `task_time_limit` diferenciado (interactivo 120 s, batch 900 s). La UI muestra el progreso y el puesto en la cola.
- [ ] Middleware de errores: cada 5xx devuelve un `error_id` correlacionable en los logs (structlog ya existe) y la UI lo muestra.
- [ ] Respaldos: `pg_dump` diario (el script existe) **más** un *snapshot* de `epanet/modelos/` y `epanet/calibrados/`. **Hacer un ensayo de restauración** y documentarlo.
- [ ] Uptime Kuma o alertas de Grafana sobre la frescura de la última simulación (> 2 h = alarma).
- [ ] Fijar `martin` por versión. Quitar la exposición de Redis y Postgres a `0.0.0.0` en el compose del piloto.
- [ ] E2E de Playwright **sin `?test=true`**, contra el stack real levantado en CI: login → mapa → nodo → escenario → reporte.

**Semana 4: ensayo general y guion**
- [ ] Datos reales de Cereté: catastro de redes de la ESP, cotas DEM (SRTM o ALOS de 12,5 m, o topografía), facturación de 1 mes y **una campaña de 15–30 lecturas con manómetro** en puntos repartidos (cerca de la PTAP, nudos altos, finales de red, zonas que reportan baja presión).
- [ ] Calibración real, aprobada y versionada. Medir el RMSE antes y después.
- [ ] Tres ensayos completos de la demo con cronómetro. Un ensayo con el backend caído para verificar que la UI **no miente**.

**Guion técnico de la demo (todo debe correr en vivo sin fallar):**
1. Login con rol "Interventor MinVivienda" (solo lectura y auditoría).
2. Mapa de Cereté: presiones a la hora pico (07:00) y cambio a la capa **Confianza**, con la cobertura de validación a la vista.
3. Abrir un nodo validado: medido contra simulado, Δ y foto de la evidencia.
4. **En vivo**: un funcionario registra una lectura desde el celular → aparece en el mapa en menos de 10 s con su Δ.
5. Ejecutar "Recalibrar con campaña" → antes y después (RMSE de 4,8 a 1,6 mca, por ejemplo) → aprobar → versión v2.
6. Escenario: cierre de válvula en un sector → nodos afectados y semáforo normativo.
7. **Auditoría de proyecto nuevo** (Misión 4): subir el `.inp` de una ampliación → hallazgos → dictamen PDF con hash.
8. Descargar el reporte con su SHA-256 y verificar la integridad.

---

## MISIÓN 4: Pivote hacia la auditoría e interventoría de proyectos

### 4.1 Por qué "Añadir Red" está tan cruda (código actual)

Frontend (`features/redes/AnadirRedPanel.tsx`) y backend (`routers/redes.py`, `tasks/redes_tasks.py`, `epanet/importer.py`):

1. **Validación de juguete:** el único chequeo es que el texto contenga `[JUNCTIONS]` y `[PIPES]`. El `.inp` se escribe en disco y el municipio se crea **antes** de saber si WNTR puede leerlo. Si el pipeline falla, queda un municipio activo y vacío.
2. **CRS asumido:** `x, y = nodo.coordinates` se inserta como `ST_MakePoint(x, y)` en 4326. Los `.inp` de consultoría colombianos suelen venir en **MAGNA-SIRGAS / Origen Nacional (EPSG:9377)** o en orígenes Bogotá o Oeste. Con esas coordenadas, la red cae en el océano o rompe el *bbox*. No se pregunta el sistema de coordenadas ni se detecta.
3. **Geometría pobre:** ignora `[VERTICES]`. Cada tubería se dibuja como una recta y `longitud_m` se toma del `.inp` sin compararla con la longitud geométrica.
4. **Sin topología:** no detecta nudos huérfanos, componentes desconectadas sin fuente, tuberías de longitud 0, diámetros o rugosidades nulas, cotas en 0, nodos duplicados en la misma coordenada, válvulas o bombas mal orientadas ni unidades (UNITS LPS/GPM/CMH, HEADLOSS H-W/D-W) inconsistentes con el resto del sistema.
5. **Destructivo:** `recreate=True` borra **los resultados, nodos, tuberías y patrones** del municipio antes de importar. "Reemplazar" guarda un *backup* del archivo, pero no de la BD.
6. **Errores por elemento silenciados:** un nodo que falla se registra como "omitido" y el proceso sigue. El usuario ve "Red desplegada", no las 200 tuberías que se perdieron.
7. **UX:** sin vista previa, sin informe de validación, sin selección de departamento o DANE (los campos existen en el backend y la UI no los envía) y con un toggle "Activar IA" que no hace nada. El *polling* llega a 6 min sin poder cancelar.

### 4.2 Diseño del Módulo de Auditoría e Interventoría Hidráulica

**Concepto central:** separar la **red operativa** (el gemelo del municipio) de los **proyectos auditables**. Un proyecto nunca toca la red operativa: vive en una *sandbox* y solo se fusiona cuando se aprueba.

```
proyectos (id, municipio_id, nombre, tipo['nuevo','ampliacion','optimizacion','plan_maestro'],
           contratista, interventor, poblacion_diseno, horizonte_anos, nivel_complejidad RAS,
           dotacion_neta_l_hab_dia, k1, k2, estado['borrador','en_revision','con_hallazgos','conforme','rechazado'])
proyecto_versiones (id, proyecto_id, sha256_fuente, formato, crs_origen, geom_extent, creado_por, ...)
proyecto_nodos / proyecto_tuberias   (mismo esquema que nodos/tuberias + proyecto_version_id)
empalmes (proyecto_version_id, nodo_proyecto, nodo_existente, distancia_m, tipo)
auditorias (id, proyecto_version_id, reglas_version, escenario, estado, resumen_jsonb, pdf_sha256)
hallazgos (auditoria_id, regla_codigo, severidad['bloqueante','mayor','menor','obs'],
           elemento_tipo, elemento_id, valor, limite, hora, geom, mensaje, articulo)
reglas_normativas (codigo, norma, articulo, version, parametro, operador, valor, condicion_jsonb, vigente_desde)
```

#### A. Ingesta y saneamiento topológico (pipeline en etapas, cada una con su informe)

1. **Lectura**, con un adaptador por formato:
   - `.inp`: WNTR.
   - GeoJSON o Shapefile o GeoPackage: GeoPandas/pyogrio, con una plantilla de atributos obligatoria (`id, diam_mm, material, c_hw, cota`).
   - Plantilla Excel estructurada (nodos y tramos) para consultores sin SIG.
   - *Opcional:* DXF por capas.
2. **CRS:** se detecta por rango (lon/lat frente a métricas de 6–7 dígitos) y se le **pide confirmación** al usuario entre EPSG:9377, 3116, 3115 y 4326. Reproyección con `pyproj`.
3. **Unidades:** se normalizan a SI y se exige la fórmula de pérdidas que corresponde al proyecto.
4. **Checks topológicos** con `networkx` (`wn.to_graph()`) y PostGIS:
   - componentes conexas sin fuente (embalse o tanque);
   - nudos huérfanos o de grado 0;
   - tramos con longitud ≤ 0 o con diferencia mayor al 10 % entre la longitud declarada y la geométrica;
   - nodos a menos de 0,5 m entre sí sin estar conectados (posible empalme olvidado);
   - cruces de tuberías sin nodo (`ST_Crosses`);
   - diámetro, C o cota nulos o fuera de catálogo comercial;
   - **cotas contra DEM**: si \|cota_inp − DEM\| > 5 m, el hallazgo es "cota sospechosa".
5. **Colisión y empalme con la red existente (PostGIS):** buscar en un buffer de 2–5 m los puntos donde el proyecto toca la red operativa; proponer los empalmes y **pedir confirmación** de cada uno. Detectar los tramos del proyecto que se **superponen** con tuberías existentes (posible duplicado o reposición no declarada).
6. **Salida:** un informe de saneamiento con semáforo. Los errores **bloqueantes** impiden pasar a la simulación, los demás se pueden aceptar con una justificación que queda registrada.

#### B. Motor de auditoría normativa (Res. 0330 de 2017, modificada por la Res. 0799 de 2021)

Las reglas viven en `reglas_normativas` con artículo y versión. **Ningún valor va en el código.** Valores de partida, **que debe confirmar el ingeniero responsable contra el texto oficial consolidado**:

| Código | Verificación (WNTR) | Valor base | Fuente |
|---|---|---|---|
| `P_MIN_DIN` | presión dinámica mínima en cada nudo de consumo en la hora de máximo consumo (QMH) | **10 mca** si la población de diseño es ≤ 12.500 hab; **15 mca** si es mayor | Res. 0330 art. 61 |
| `P_MAX_EST` | presión estática máxima (demanda 0, nivel máximo de tanques) | **50 mca** para sistemas nuevos u optimizaciones (excepciones del parágrafo) | Res. 0330 art. 62 |
| `D_MIN` | diámetro interno real mínimo en la red de distribución | parámetro por nivel de complejidad o zona (urbano/rural) | Res. 0330 art. 63 (confirmar valor) |
| `V_MAX` / `V_MIN` | velocidad en cada tramo, en QMH y en mínimo consumo | parámetros configurables (velocidad máxima y mínima de autolimpieza) | confirmar artículo vigente y criterio de la ESP |
| `INCENDIO` | presión residual en los hidrantes con el caudal de incendio aplicado al nodo más desfavorable, simultáneo con QMD | caudal y presión residual por nivel de complejidad | Res. 0330 (incendio) y NSR-10 si aplica |
| `TANQUE_VOL` | volumen de regulación frente a la curva de consumo (balance 24 h) | % del QMD según la norma | Res. 0330 |
| `CONTINUIDAD` | ningún tanque se vacía en 72 h de simulación extendida | — | buena práctica |
| `EMPALME_IMPACTO` | Δ de presión en la red existente al conectar el proyecto; ningún nudo existente queda por debajo de `P_MIN_DIN` por culpa del proyecto | Δ > 2 mca = alerta | criterio de interventoría |

**Escenarios que corre automáticamente cada auditoría** (en la cola `simulacion_batch`, sobre una copia temporal):
1. **QMD/QMH:** demanda = población × dotación bruta × K1 (× K2 para QMH) en el horizonte de diseño, contrastada con las demandas declaradas en el `.inp`. Si difieren más del 10 %, se genera el hallazgo "demanda de diseño inconsistente con memoria".
2. **Estático nocturno:** demanda mínima (o 0) con tanques llenos para `P_MAX_EST`.
3. **Incendio:** se aplica en los N nodos más desfavorables, uno por corrida.
4. **EPS de 72 h** para el comportamiento de tanques y válvulas.
5. **Empalme:** red existente sola frente a red existente más proyecto, en los mismos escenarios, con Δ por nudo existente.
6. Sensibilidad simple (C −15 %), para saber si el diseño cumple con margen o justo en el límite.

Hay que explicar al Ministerio que WNTR permite usar el **modo PDD** (`WNTRSimulator` con `demand_model='PDD'`). En redes con presiones bajas, el modo DD clásico de EPANET entrega presiones negativas que no existen en la realidad. El dictamen debe decir qué modo se usó.

#### C. Entregable de interventoría

- **Mapa de hallazgos:** cada tramo y nodo se colorea con su peor severidad (verde conforme / ámbar menor / naranja mayor / rojo bloqueante). Hay un filtro por regla y por escenario y un *timeline* de horas EPS. Al hacer clic se ve la regla, el artículo, el valor contra el límite, la hora y la recomendación.
- **Tablero de cumplimiento:** % de nodos y tramos conformes por regla y la lista de hallazgos exportable (XLSX).
- **Dictamen técnico en PDF**, con plantilla versionada:
  1. Identificación del proyecto, versión del archivo (SHA-256), CRS y normas aplicadas (con versión de reglas).
  2. Resumen ejecutivo: **CONFORME / CONFORME CON OBSERVACIONES / NO CONFORME**.
  3. Saneamiento topológico (tabla).
  4. Supuestos de diseño (población, dotación, K1, K2) contra lo modelado.
  5. Resultados por escenario: mapas estáticos (generados con la misma paleta, en `matplotlib`/`contextily` o capturando MapLibre con Playwright en el servidor), histogramas de presión y velocidad, y la tabla de hallazgos con su artículo.
  6. Impacto sobre la red existente.
  7. Limitaciones e incertidumbre (nivel de confianza del modelo existente según la Misión 2).
  8. Firmas.
- **Firma:** hash SHA-256 del PDF y del `.inp` auditado guardado en `reportes_generados` (inmutable; ya existe). Firma digital **PAdES** con un certificado de entidad certificadora abierta colombiana (Certicámara, GSE o Andes SCD) mediante `pyHanko`. Código QR de verificación con enlace a `/verificar/{hash}`.
- **Trazabilidad:** cada nueva versión del proyecto que entrega el contratista se audita de nuevo y el sistema produce un **diff de hallazgos** (cerrados, nuevos, persistentes). Ese es el flujo real de una interventoría.

---

## MISIÓN 5: Stack tecnológico

### 5.1 Python y WNTR

- **WNTR:** la versión actual es la **1.5.0**; el repositorio fija la 1.2.0. Las versiones 1.3 a 1.5 traen la biblioteca EPANET **2.2** más estable, mejoras en el modelo PDD de `WNTRSimulator`, utilidades GIS (`wntr.gis`: GeoDataFrames, `to_gis`/`from_gis`, *snap* de puntos) que encajan directamente con la Misión 4, y compatibilidad con pandas 2.x y numpy 2.
  - **Gotcha comprobado en esta auditoría:** `pip install wntr` (1.5.0) en Python 3.13 **falla al importar** porque falta `six` (`ModuleNotFoundError: six`). Hay que añadir `six` explícito a `requirements.txt`.
  - Riesgos para el código actual: `wntr.epanet.InpFile().write(path, wn)` sigue funcionando, pero conviene migrar a `wntr.network.write_inpfile(wn, path)`; revisar `wn.options.hydraulic.inpfile_units` al escribir; cambia el formato de `results.node[...]` (sigue siendo DataFrame indexado por segundos). **Lo que hay que corregir de verdad es el bug de unidades de la calibración**, que es independiente de la versión.
- **Python:** pasar de 3.11 a **3.12** ahora es de bajo riesgo y aporta entre 5 y 15 % de rendimiento en CPython y mejores errores. La versión 3.13 funciona con WNTR 1.5 (más `six`), pero `neuralforecast`/`torch` y algunas *wheels* GIS recién se están poniendo al día. **No hace falta pasar a 3.13 antes del piloto.**
- **Dependencias problemáticas actuales:** `python-jose` (sin mantenimiento, con CVEs históricos; migrar a `PyJWT`), `passlib` + `bcrypt==3.2.2` (passlib está abandonado y falla con bcrypt ≥ 4.1; migrar a `bcrypt` directo o a `argon2-cffi`), `python-multipart==0.0.6` (tiene CVE de DoS; subir a ≥ 0.0.18), `pandas==2.1.3` y `sqlalchemy==2.0.23` (antiguos pero estables), y `fastapi>=` sin techo (fijarlo). `torch` llega como dependencia de `neuralforecast` a **todas** las imágenes: la imagen del API y la de WNTR cargan unos 2 GB de PyTorch que no usan.

### 5.2 Cuellos de botella

| Tema | Diagnóstico | Recomendación |
|---|---|---|
| **Celery y WNTR** | El problema no es que sea *thread-unsafe*: es que `EpanetSimulator` escribe archivos temporales con prefijo fijo en el CWD. Con prefork y directorios temporales por tarea se puede escalar a concurrencia N sin riesgo | Una cola interactiva y otra batch, `mkdtemp()` + `file_prefix`, `max_tasks_per_child` bajo (las fugas de la DLL de EPANET son conocidas), `acks_late` |
| **psycopg2 + SQLAlchemy** | Tres módulos de conexión, dos raíces de import y el simulador fuera del pool | Unificar todo en el `engine` de SQLAlchemy 2.0 con **psycopg 3** (`postgresql+psycopg://`). Para la escritura masiva, `COPY` vía `cursor.copy()` |
| **Series temporales** | `resultados_simulacion` crece N_nodos × 24 por día y municipio: con v9 son unos 38 mil filas/día y 14 millones/año por municipio. Con índices B-tree comunes y sin particionar, la tabla se degrada en meses | Particionar por mes (`pg_partman`) o instalar **TimescaleDB** (hypertables, compresión de 10–20×, *continuous aggregates* que reemplazan la agregación casera de telemetría). En el piloto basta con particionar y aplicar retención |
| **Nº de simulaciones** | Para 1.585 nodos, una corrida tarda 0,18 s: **el motor no es el cuello**. El costo está en el ida y vuelta Python↔BD y en el beat | Medir con `py-spy`. La BD es el cuello, no WNTR |
| **IA** | N-HiTS sobre datos sintéticos no tiene valor y además arrastra torch a todas las imágenes | Congelarlo. Retomarlo cuando haya 3 o más meses de macromedición real. Para demanda alcanza con `statsforecast` (ETS/MSTL, sin torch) |
| **Frontend** | Next 16 y React 19 son recientes y están bien. `epanet-js` (WASM) más `export-inp` es una buena idea para los escenarios del lado del cliente | Mantenerlo. Eliminar los *mocks*. Borrar los frontends archivados del repo (o moverlos a una rama) para reducir la confusión |

### 5.3 Matriz de actualizaciones

| Componente | Decisión | Motivo |
|---|---|---|
| `python-multipart` ≥ 0.0.18 | **Actualizar antes del piloto** | CVE; sin cambio de API |
| `python-jose` → `PyJWT` | **Antes del piloto** | Seguridad; el cambio toca unas 20 líneas en `security.py` |
| `passlib` → `bcrypt` 4.x directo | **Antes del piloto** | Las versiones están rotas entre sí; los hashes `$2b$` siguen siendo válidos |
| Fijar versiones (`fastapi`, `uvicorn`, `celery`, `martin`) y lockfile (`uv pip compile`) | **Antes del piloto** | Builds reproducibles |
| Separar `requirements-ml.txt` (torch, neuralforecast, stumpy) | **Antes del piloto** | Las imágenes del API y de WNTR bajan de unos 3 GB a unos 600 MB; arrancan más rápido |
| WNTR 1.2.0 → 1.5.0 (+ `six`) | **Antes del piloto, en la semana 1**, con *golden tests* | Necesario para `wntr.gis` y PDD; riesgo bajo si hay tests de regresión |
| Python 3.11 → 3.12 | **Congelar durante el piloto** (o hacerlo en la semana 1 si los *golden tests* pasan) | Beneficio moderado; no es urgente |
| Python 3.13 | **Post-piloto** | Ecosistema ML/GIS |
| PostgreSQL 15 / PostGIS 3.3 | **Congelar** | Estable |
| Next 16 / React 19 / MapLibre 5 | **Congelar** | Ya están al día |
| psycopg2 → psycopg 3 + unificar acceso | **Refactor post-piloto** (salvo el `COPY` del simulador, que va antes) | Toca muchos archivos |
| TimescaleDB o particionado | **Post-piloto**; en el piloto, solo retención | Escala |
| Alembic para migraciones | **Post-piloto** | Hoy el orden se gestiona a mano en el compose |
| N-HiTS / STUMPY | **Congelar y ocultar** | Sin datos reales no aportan |

### 5.4 Pasos concretos para lo que va antes del piloto

```bash
git checkout -b chore/deps-pre-piloto
# 1. requirements.txt (núcleo)
#   wntr==1.5.0, six>=1.16, PyJWT==2.9.*, bcrypt==4.2.*, python-multipart>=0.0.18,
#   fastapi==0.115.*, uvicorn[standard]==0.32.*, celery[redis]==5.4.*, sqlalchemy==2.0.36,
#   pandas==2.2.*, psycopg2-binary==2.9.10, reportlab==4.2.*, structlog==24.4.*
# 2. requirements-ml.txt: neuralforecast, stumpy, utilsforecast, scikit-learn
#    Dockerfile.ml separado solo para aq_celery_ml
# 3. Golden tests ANTES de cambiar WNTR:
python -m pytest tests/golden -q    # guarda presiones/velocidades de v9 con 1.2.0 (parquet)
#    después de subir a 1.5.0: |Δp| < 0.01 mca en todos los nodos/horas
```
- `security.py`: `from jose import jwt, JWTError` → `import jwt` / `jwt.InvalidTokenError`; `jwt.encode(...)` devuelve `str` en PyJWT 2.
- Hash de contraseñas: `bcrypt.checkpw(pwd.encode(), hash.encode())` y `bcrypt.hashpw(pwd.encode(), bcrypt.gensalt(12))`.
- `docker-compose.yml`: `maplibre/martin:<tag-concreto-probado>` (no `latest`); sacar los `ports:` de Postgres y Redis en el perfil del piloto.
- Tareas WNTR: `with tempfile.TemporaryDirectory() as d: EpanetSimulator(wn).run_sim(file_prefix=os.path.join(d, "sim"))`.

---

## Anexo: lista de correcciones con su ubicación

| # | Archivo:línea | Corrección |
|---|---|---|
| 1 | `src/epanet/simulator.py:340-367,167` | Anclar el día a 00:00 COT, `DO UPDATE`, `COPY` |
| 2 | `src/epanet/simulator.py:123,128,174` | Quitar los `except:` vacíos; registrar los errores como `warning` |
| 3 | `src/tasks/simulation_tasks.py:36` | Lanzar una excepción si `success=False` |
| 4 | `src/api/tasks/calibration.py:362` | `demanda_base_lps = base_value * 1000` |
| 5 | `src/api/tasks/calibration.py:432` | `presiones_sim.columns` y comparar contra **mediciones**, no contra simulación |
| 6 | `src/api/routers/telemetria.py:191` | Hacer el `JOIN` por hora (`date_trunc('hour', …)`) |
| 7 | `src/api/routers/red.py:311` | Usar `codigo` en lugar de `nombre.lower()` |
| 8 | `src/api/tasks/ai_tasks.py:273,294-298` | PK compuesta; umbral absoluto; desactivar en el *beat* |
| 9 | `src/epanet/simulator.py:239,261` | Umbrales desde `reglas_normativas` (art. 61/62) |
| 10 | `src/epanet/importer.py:97` | CRS explícito + `[VERTICES]` + validación topológica |
| 11 | `frontend/.../useTelecontrol.ts:255-300`, `useSimulacion.ts:95-110`, `useAnomalias.ts:141,148` | Eliminar los *fallbacks* aleatorios |
| 12 | `frontend/.../lib/api/client.ts:53` | Reactivar el redirect por 401 |
| 13 | `src/orchestrator/scheduler.py` | Borrar (código muerto) |

**Fuentes normativas consultadas:** [Concepto SSPD 0000069 de 2020 sobre arts. 61-62 Res. 0330](https://normas.cra.gov.co/gestor/docs/concepto_superservicios_0000069_2020.htm) · [Res. 0330 de 2017 (texto)](https://www.icbf.gov.co/cargues/avance/compilacion/docs/resolucion_minviviendact_0330_2017.htm) · [Res. 0799 de 2021 (modificatoria)](https://normas.cra.gov.co/gestor/docs/resolucion_minviviendact_0799_2021.htm). Los valores de velocidad, diámetro mínimo e incendio deben confirmarse contra el texto consolidado vigente antes de configurarlos en `reglas_normativas`.
