# Aquality: hoja de ruta de evolución

**Registro vivo** de pendientes técnicos y próximas actualizaciones. Cada ítem dice **qué** falta, **por qué** importa y **cómo se sabe que está hecho**. Cuando un ítem se cierre, se marca `[x]` con la fecha y el commit, en lugar de borrarlo.

- **Última actualización:** 23-nov-2026, al iniciar la Semana 3 (rama `feat/semana3-auditoria-redes`).
- **Contexto:** [`docs/auditoria/AUDITORIA_AQUALITY_MINVIVIENDA_2026-11.md`](../auditoria/AUDITORIA_AQUALITY_MINVIVIENDA_2026-11.md).

## Estado de partida

| Entrega | Rama | Resultado verificado |
|---|---|---|
| Semana 1: "Verdad antes que brillo" (R1–R5, cero datos inventados, PyJWT/bcrypt, WNTR 1.5) | `fix/semana1-verdad-hidraulica` | pytest completo en verde |
| Semana 2: blindaje de `red_activa.inp`, E2E reales, confianza N0–N3, mediciones de campo | `feat/semana2-fiabilidad-campo` | 211/211 pytest (con el worker Celery activo), 6/6 E2E de Playwright contra FastAPI, `npm run lint` sin errores, `npm run build` OK |

Las pruebas de ambas semanas se corrieron **fuera de Docker**: Postgres 16 + PostGIS, Redis, Python 3.11 y Celery locales. Por eso existe la sección 1.

---

## 1. Verificaciones pendientes en entorno Docker (post-Semana 1)

### 1.0 Protocolo de verificación en Docker real (obligatorio antes del piloto)

Todo lo entregado en las semanas 1 y 2 se probó **en local**. Estas tres verificaciones confirman que funciona igual en los contenedores. Hay que repetirlas tras cada semana y registrar aquí la fecha, el commit y el resultado.

- [ ] **V1. Reconstruir contenedores y validar dependencias científicas con `numpy >= 2.2.6`.**
  ```bash
  docker compose build && docker compose up -d
  docker compose exec app       python -c "import numpy, wntr; print(numpy.__version__, wntr.__version__)"
  docker compose exec aq_celery_ml python -c "import numpy, torch, neuralforecast, wntr; print(numpy.__version__, torch.__version__, neuralforecast.__version__, wntr.__version__)"
  docker compose exec aq_celery_ml celery -A src.core.celery_app inspect ping
  ```
  *Hecho cuando:* los tres imports funcionan sin `ImportError` ni avisos de ABI de numpy, numpy es ≥ 2.2.6, wntr es 1.5.0 y el worker de IA responde. Si torch o neuralforecast fallan, se aplica la separación de la imagen de IA (sección 3).
- [ ] **V2. Aplicar las migraciones 018, 019 y 020 (y las siguientes) y reimportar las redes.**
  ```bash
  docker compose exec app bash scripts/run-migrations.sh        # 018 → 019 → 020 → 021 …
  docker compose exec postgres psql -U $POSTGRES_USER -d $POSTGRES_DB -c "\d calibraciones"
  # Reimportación (corrige bombas guardadas como 'pipe'); por cada red:
  docker compose exec app python -c "from src.epanet.importer import importar; print(importar('epanet/modelos/cerete/red_activa.inp','cerete'))"
  docker compose exec postgres psql -U $POSTGRES_USER -d $POSTGRES_DB -c "SELECT municipio_id, tipo, COUNT(*) FROM tuberias GROUP BY 1,2 ORDER BY 1,2"
  ```
  *Hecho cuando:* `calibraciones` tiene `archivo_inp_candidato`, existen `confianza_nodo` y `mediciones_campo`, y cada red con bombas muestra filas `tipo='pump'`.
- [ ] **V3. Verificar en navegador, contra el servidor Martin MVT real, la capa "Confianza del modelo (N0–N3)".**
  En `/mapa`, con Martin (`bm_martin`) y el mapa base cargados, abrir Capas → "Confianza del modelo" y comprobar:
  - los círculos se dibujan sobre cada nodo de la red activa;
  - N0 aparece como contorno vacío y N3 con anillo;
  - los N3 con |Δ| > 2 mca llevan ▲ ámbar y los de |Δ| > 5 mca ■ rojo;
  - desmarcar un nivel en la leyenda lo oculta del mapa;
  - al hacer clic en un círculo se abre el panel del nodo con su nivel.

  *Hecho cuando:* hay capturas en escritorio y en móvil adjuntas a este documento o al PR. En el entorno de pruebas el mapa base externo no carga, así que solo se verificaron la leyenda, el filtro y los datos.

- [ ] **IA (N-HiTS) con `numpy >= 2.2.6`.**
  - *Por qué:* `wntr 1.5.0` exige numpy 2.2.6 o superior, lo que obligó a subir `pandas` a 2.2.3. En el entorno de pruebas no se pudo instalar `torch` ni `neuralforecast`, porque `download.pytorch.org` estaba bloqueado.
  - *Riesgo:* el worker `aq_celery_ml` podría no arrancar, o `NeuralForecast.load` podría fallar con objetos serializados bajo numpy 1.
  - *Hecho cuando:*
    1. `docker compose build` termina.
    2. `aq_celery_ml` responde a `celery inspect ping`.
    3. `entrenar_nhits` corre de punta a punta.
    4. `GET /api/v1/kpis/prediccion_demanda?nodos=…` responde con `modelo_entrenado=true`.

    Si torch o neuralforecast no soportan numpy 2, se separa la imagen de IA (sección 3) con su propio pin de numpy.
- [ ] **Migraciones en bases desplegadas, en este orden:**
  - `018_calibracion_estado_solo_facturacion.sql`
  - `019_calibracion_candidato_aprobacion.sql`
  - `020_confianza_y_mediciones_campo.sql`

  Son idempotentes y están en `docker-compose.yml` (solo aplican a volúmenes nuevos) y en `scripts/run-migrations.sh`. *Hecho cuando:* `\d calibraciones` muestra `archivo_inp_candidato`, y existen las tablas `confianza_nodo` y `mediciones_campo`.
- [ ] **Reimportar las redes existentes.**
  - *Por qué:* el importador anterior guardaba bombas y válvulas como `tipo='pipe'` y su UPSERT no actualizaba el tipo. La reimportación corrige el dato.
  - *Hecho cuando:* `SELECT tipo, COUNT(*) FROM tuberias GROUP BY 1` muestra `pump`, y Telecontrol lista las bombas reales.
- [ ] **Primer cálculo de confianza en cada red:** `POST /api/v1/red/confianza/recalcular?municipio_id=…`. Después de eso, el *beat* lo mantiene tras cada simulación.
- [ ] **Costo del Monte Carlo en el *beat* horario.**
  - La banda en v9 (1 592 nodos, 30 muestras) tarda unos 4 s en local.
  - *Hecho cuando:* en Docker, el tiempo de `recalcular_confianza_task` por red se mide en los logs y no retrasa la cola `simulacion_batch`. Si lo hace, se ajusta `MC_MUESTRAS` o se calcula la banda solo una vez al día.
- [ ] **E2E en CI.**
  - Requisitos: un job con Postgres, Redis, la API, un worker en la cola `simulacion_interactiva` y Next en `:3002`.
  - Variables: `E2E_USER` y `E2E_PASSWORD` como secretos; `PW_CHROMIUM_PATH` solo si la versión de Chromium del runner no coincide con `@playwright/test`.
  - *Hecho cuando:* `npx playwright test --trace off` corre en cada PR.
- [ ] **El mapa no carga sin internet.**
  - El mapa base y los tiles de Martin dejan la vista en "Cargando la red…" si no hay salida a internet o si Martin no está levantado. Así ocurrió en el entorno de pruebas.
  - *Riesgo para el piloto:* municipios con conectividad pobre.
  - *Hecho cuando:* se verifica en Docker con Martin levantado y se decide si usar un mapa base de respaldo local.

## 2. Siguientes entregables del piloto MinVivienda (semanas 3 y 4)

### Semana 3: módulo de auditoría e interventoría de redes nuevas
- [ ] **"Añadir Red" pasa a gestionar proyectos aislados:** el proyecto vive en una *sandbox* y no toca la red operativa hasta que se aprueba.
  - Formatos de entrada: `.inp`, GeoJSON y Shapefile.
  - Detección y confirmación del CRS, con soporte para **EPSG:9377 (MAGNA-SIRGAS Origen Nacional)**, 3116, 3115 y 4326.
  - Lectura de `[VERTICES]`.
- [ ] **Saneamiento topológico** con `networkx` y PostGIS:
  - componentes sin fuente y nudos huérfanos;
  - longitudes nulas o inconsistentes con la geometría;
  - cruces de tuberías sin nodo;
  - diámetros y rugosidades fuera de catálogo;
  - cotas contrastadas con un DEM.
- [ ] **Detección de empalmes** con la red existente en PostGIS (buffer de 2–5 m), con confirmación de cada empalme y aviso de superposiciones.
- [ ] **Motor paramétrico de validación normativa** según la Res. 0330 de 2017 y la Res. 0799 de 2021.
  - Las reglas van en tabla (`reglas_normativas`), con artículo y versión. Ningún valor va en el código.
  - Hay que reemplazar los umbrales fijos de 10 y 70 mca de `simulator.check_alertas` (art. 61: 10 o 15 mca según la población de diseño; art. 62: 50 mca de presión estática).
  - **Bloqueante:** un ingeniero civil debe confirmar los parámetros de velocidad, diámetro mínimo (art. 63) e incendio contra el texto consolidado vigente antes de activarlos.
- [ ] **Escenarios automáticos del proyecto:**
  - máxima demanda horaria (QMH), estático nocturno, incendio y periodo extendido de 72 h;
  - impacto sobre la red existente al empalmar;
  - modo PDD en redes con presiones bajas.
- [ ] **Dictamen técnico en PDF:** resultado (conforme / con observaciones / no conforme), hallazgos con su artículo y mapas.
  - Lleva el **hash SHA-256** del PDF y del archivo auditado y un **QR** a `/verificar/{hash}`.
  - Tendrá firma digital PAdES cuando haya un certificado de una entidad certificadora.
  - Cuando el contratista entregue una nueva versión del proyecto, se genera la diferencia de hallazgos.

### Semana 4: alistamiento operativo y guion de demostración
- [ ] **Pulido de flujos:**
  - el enlace **"Reportes"** de la barra superior apunta a `/reportes`, que **no existe** (hallazgo de la Semana 2); hay que conectarlo al historial de PDFs o quitarlo;
  - revisar los módulos que todavía muestran IA sin modelo (STUMPY, N-HiTS).
- [ ] **Etiquetas:** cambiar "Municipio" por **"Red / Proyecto"** en la UI y en los reportes. Esto es solo de presentación; el cambio de modelo de datos está congelado (sección 3).
- [ ] **Ensayo completo del guion de 8 pasos** de la auditoría, tres veces y cronometrado. Uno de los ensayos se hace con el backend caído, para comprobar que la UI no muestra datos inventados.
- [ ] **Campaña de medición en Cereté:** 15–30 lecturas de manómetro repartidas por la red, una calibración con facturación real y la **aprobación manual** del candidato. *Hecho cuando:* el resumen de confianza muestra nodos en N3 y el MAE real se reporta antes y después.
- [ ] **Leyenda de confianza en el mapa:** hoy el color de N3 con |Δ| alto va solo en el círculo. `DESIGN.md` exige doble codificación (forma ■/▲), así que hay que añadir símbolos en MapLibre.

## 3. Refactorizaciones estructurales post-piloto (congeladas a propósito durante el piloto)

> Se congelan porque tocan esquema, consultas y stores en todo el sistema. Hacerlas durante el piloto pondría en riesgo la demostración sin aportar nada visible al Ministerio.

- [ ] **Unificación de dominio (`municipio_id` → `network_id`):** migrar el esquema SQL, las consultas, los endpoints y los stores del frontend para que la entidad central sea `network`. Así un mismo municipio puede tener varias redes o proyectos nuevos.
  - Incluye las tablas de la Semana 2 (`confianza_nodo`, `mediciones_campo`) y los de proyectos de la Semana 3.
  - El *código* de la red debe seguir resolviendo la carpeta del modelo (lección de R5).
- [ ] **Modernización de la capa de datos (psycopg 3 + Alembic):**
  - eliminar los helpers residuales de `psycopg2` directo (`simulator.py`, `importer.py`, `db/database.py`, `core/database.py`);
  - unificar el acceso a PostgreSQL en el *engine* de SQLAlchemy 2.0 con **psycopg 3**, y usar `COPY` para escrituras masivas;
  - adoptar **Alembic** para versionar todas las migraciones DDL, incluidas las tablas de IA `predicciones_demanda` y `detecciones_anomalias`. Hoy el orden de las migraciones se mantiene a mano en `docker-compose.yml` y en `run-migrations.sh`.
- [ ] **Aislamiento de los contenedores de IA y escalabilidad:**
  - separar PyTorch (~2 GB) y `neuralforecast` en una imagen exclusiva del worker de IA (`requirements-ml.txt`), de modo que las imágenes de la API y de WNTR queden livianas;
  - evaluar **TimescaleDB** o particionado mensual para `resultados_simulacion`, `telemetria_promedios` y `mediciones_campo`, con retención y compresión.
- [ ] **Confianza ligada a la versión del modelo:**
  - hoy N2 se otorga por una calibración aprobada, sin comprobar que el modelo activo siga siendo el que se aprobó; una recarga de la red debería invalidarla;
  - crear `modelos_version` (con `sha256`, padre, aprobador y métricas) y enlazar a ella calibraciones, confianza y mediciones.
- [ ] **Campo sin conexión y trazabilidad del instrumento:**
  - PWA con cola offline (IndexedDB) para lecturas sin cobertura;
  - registro de instrumentos con certificado de calibración y fecha de vencimiento, que bloquee los vencidos;
  - foto de la lectura como evidencia de interventoría.
- [ ] **Banda de incertidumbre más informada:** reducir σ según la distancia hidráulica a los nodos medidos (hoy la banda solo depende del nivel del nodo) y calibrar C por grupos (material, diámetro, década) por mínimos cuadrados con validación cruzada, como se describe en la Misión 2 de la auditoría.
