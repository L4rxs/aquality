# 11 · Hallazgos: correcciones al roadmap, lo no verificado y preguntas

| Campo | Valor |
|---|---|
| Identificador del documento | `G-DOC-HALLAZGOS` |
| Versión | 0.1 (borrador para revisión) |
| Fecha | 2026-12-13 |
| Base de código | `f9e802d` |
| Área de IDs | `HAL` |

Este archivo resume lo que la investigación encontró y que el usuario o el ingeniero tienen que conocer. **No reabre decisiones del roadmap**: cuando la evidencia muestra que algo está mal, lo anota con su fuente y la guía sigue. El detalle completo de cada hallazgo está en la sección "Hallazgos para 11-HALLAZGOS" del archivo de origen (`G-HAL-07`); los identificadores `H-…` y `G-…` remiten allí.

---

## G-HAL-01 · Lo que contradice o corrige al roadmap

Ordenado por la etapa a la que afecta primero.

| ID | Hallazgo | Roadmap | Fuente | Qué hace la guía |
|---|---|---|---|---|
| `G-E0-24` | El token de GitHub del historial ya no existe en la cuenta del dueño | `R-EST-03.05`, E0.5 | Confirmación del usuario (2026-12-12) | **Corregido en el roadmap** (único cambio permitido): E0.5 cerrado sin trabajo. La limpieza del historial queda opcional |
| `G-E0-40`, `H-E5-07`, `H-E5-13` | Revocar un aval de reglas **no** pide reautenticación, aunque el roadmap lo da por cumplido | `R-AUT-02.03` | [AQUALITY] `src/api/services/aval_reglas.py:130` (avalar sí reautentica, L176); el endpoint está en `src/api/routers/firmas.py:110` | Propuesta en E0, pendiente del usuario (`G-HAL-04`) |
| `G-E0-45` | La API y Martin conectan como `aquality_app`, superusuario con BYPASSRLS; la RLS depende de `set_config('role')` en cada transacción. Martin publica `127.0.0.1:3100` contra ADR 0016 | `R-EST-03.04` (solo menciona a Martin) | [AQUALITY] `docker-compose.prod.yml:450`; `docs/adr/0016-organizaciones-y-rls.md:79` | E0.3 recomienda teselas por la API (opción B); pregunta sobre separar usuario de migraciones y de la app |
| `G-E0-44` | El BI está roto por más motivos de los que dice el roadmap, incluida una **contraseña fija** en `sql/legacy/011` y la contraseña principal en el datasource de Grafana | `R-EST-02.16` | [AQUALITY] `sql/legacy/011_bi_readonly_user.sql:5`; `grafana/provisioning/datasources/bi-postgres.yml:11` | E0.8 rehace las vistas BI en Alembic (`0025`) |
| `G-E0-43` | E0.3 opción B reemplaza a Martin en el camino de las teselas (ADR 0004); las vistas materializadas de BI chocan con un invariante de F13 | Toca ADR del repo | [AQUALITY] `tests/test_f13_organizaciones.py:344-353` | Necesita un ADR nuevo y el visto bueno del usuario |
| `G-E0-42`, `G-REG-09` | Una cadena de hashes dentro de la base no detecta una reescritura completa por el dueño del esquema si no se ancla fuera | Bitácora inmutable y `REG` | [EJECUTADO](evidencia/e0/), [EJECUTADO](evidencia/her-mcp-reg/13_prueba_reg.out.txt) | Anclaje periódico del último hash fuera de la base |
| `H-NUB-01`, `G-E0-21` | `aq_otorgar_rls()` vuelve a conceder `SELECT/INSERT/UPDATE/DELETE` a `aquality_rls` en **cada arranque**: un `REVOKE` en una migración se pierde, y `TRUNCATE` salta los disparadores de inmutabilidad | Inmutabilidad en E0, REG, E3, E5 | [AQUALITY] `src/scripts/migraciones.py:148-160`; `alembic/versions/0016_organizaciones_rls.py:155-175` | Disparadores (incluido `BEFORE TRUNCATE`) y tabla de excepciones `aq_permisos_rls` en todas las tablas inmutables |
| `H-E5-12` | `documentos_firmados` no tiene protección contra `TRUNCATE` | Firma (ya hecha) | [AQUALITY] `alembic/versions/0010_documentos_firmados.py:100-102` | Señalado; ninguna etapa lo cambia todavía |
| `H-E1-01` | La cola `ml` no sirve para la analítica de E1 (solo la consume `worker-ml`, con PyTorch, y recibe `ai_tasks.*`) | Coincide con `R-ARQ-02` (`simulacion_batch`) | [AQUALITY] `src/core/celery_app.py:97`; `docker-compose.prod.yml:366-384` | E1 usa `simulacion_batch` |
| `H-ANA-03` | La "imagen de simulación" no existe: es la imagen `api`; los paquetes de E1 suman ≈276 MB y la imagen tiene unos 14 MB de margen frente al límite de 1 GB del CI | `R-ETA-01` | [AQUALITY] `Dockerfile.prod:L4-L10`; `.github/workflows/ci.yml:475-477`; [EJECUTADO](evidencia/des-ci/07_imagen_api.out.txt) | **Riesgo alto para E1**: subir el límite del CI o separar la imagen; decisión del usuario |
| `H-ANA-02` | LightGBM necesita `libgomp1` del sistema; la imagen `api` hoy no instala paquetes del sistema | `R-CAT-02` | [EJECUTADO](evidencia/ana/06_imagen_slim.out.txt) | Cambio en `Dockerfile.prod` o alternativa con scikit-learn (`G-HAL-04`) |
| `H-E1-03` | El criterio 4 de E1 ("el balance calcula el IPUF") no se cumple completo sin la fórmula oficial | `R-ETA-01` | Sitios de la CRA y la SSPD bloqueados en los spikes | Criterio parcial; `ipuf` queda `NULL` hasta transcribir la fórmula |
| `H-ANA-05` | `R-CON-16` no se reproduce: `CalibracionPanel.tsx` no menciona la rugosidad | `R-CON-16` | [AQUALITY] `frontend/aquality-web/src/features/calibracion/CalibracionPanel.tsx:L108-L111` | La tarea pasa a **añadir** el aviso, no a corregirlo |
| `H-ANA-06` | BattLeDIM se cita como `zenodo.4017659` pero el enlace apunta a `record/4017658` | `R-CAT-03` | Fila BattLeDIM del roadmap | Verificar cuál es la versión y cuál el concepto |
| `H-ANA-08`, `H-ANA-09` | El "CMN" del balance es el mínimo de la demanda **simulada**; la "alerta SSPD" se dispara con el IANC simulado, que según `R-MER-03.06` ya no es indicador regulatorio | `R-MER-03.06` | [AQUALITY] `src/api/tasks/balance_tasks.py:L91`, `L96-L111` | E1 los rotula como indicadores técnicos del modelo |
| `H-ANA-10` | En Net3, con demanda normal, la rugosidad de tuberías pequeñas casi no cambia la presión: la calibración por grupos puede no ser identificable sin pruebas de caudal alto | `R-ETA-01` criterio 3 | [EJECUTADO](evidencia/ana/03_wntr_rugosidad_grupos.out.txt) | Pregunta al ingeniero sobre prueba de hidrante en F17 |
| `H-E1-04` | Borrar una red borra en cascada filas de tablas de solo inserción, aunque el rol no tenga `DELETE` | Evidencia inmutable | [EJECUTADO](evidencia/ana/14_e1_flujo_rls.out.txt) | Decisión: ¿`ON DELETE RESTRICT`? |
| `G-HER-09` | Hace falta una herramienta número 12, `estado_tarea`, para sondear tareas largas | `R-ETA-02` (11 nombres) | [DOC: SDK `mcp` 2.3.0, `mcp_types/_types.py` L615-L680] | Auxiliar, no de dominio |
| Parte 1, hallazgo 1 | `R-ETA-02` dice que `REG` viene "de E0", pero la guía lo construye en E2 (`0030`) | `R-ETA-02` dependencias | [AQUALITY] `docs/horizonte/AQUALITY_ROADMAP.md:827` | Se queda en E2; el SQL es el mismo si el usuario prefiere moverlo a E0 |
| `H-ORQ-01` | En PydanticAI 2.81.0 ya no existe `MCPServerStreamableHTTP`; el reemplazo es `MCPToolset` | `R-CAT-06` | [DOC: wheel 2.81.0, `pydantic_ai/mcp.py:2627-2641`] | E3 usa `MCPToolset` |
| `H-MOD-01` | `ollama pull` intenta salir a Internet aun con `OLLAMA_NO_CLOUD=1`: hacen falta la bandera **y** la red interna | `R-MAT-01.04` | [EJECUTADO](evidencia/orq-mod-nub/01_red_sin_egreso_ollama.out.txt) | Red Docker `internal` obligatoria |
| `H-MOD-04` | vLLM envía estadísticas de uso por defecto | `R-ARQ-02` (MOD) | [DOC: vLLM 0.35.0 `envs.py` L855-866] | `VLLM_NO_USAGE_STATS=1` y `DO_NOT_TRACK=1` |
| Parte 3, hallazgo 1 | `SEU` no puede garantizar `R-PRI-03` sobre texto libre: solo bloquea lo que detecta. La garantía real es estructural (herramientas con agregados, sin tablas de suscriptores) y `NUB` apagado por defecto | `R-ARQ-02` (SEU), `R-PRI-03` | [EJECUTADO](evidencia/seu-eva/03_medicion_seu_prueba_retenida.out.txt) | La activación de `NUB` muestra la tasa medida y un aviso |
| Parte 3, hallazgo 3 | Los modelos españoles de spaCy `es_core_news_*` 3.8.0 son **GPL-3.0**, y Presidio los usa por defecto | `R-CAT-06` | [EJECUTADO](evidencia/seu-eva/01_licencias_modelos_spacy.out.txt) | Descartados; alternativa multilingüe MIT |
| Parte 3, hallazgo 4 | Salidas a Internet ocultas: `tldextract` (Presidio) y `tiktoken` (inspect_ai); inspect carga cualquier `.env` hacia arriba y su log guarda el nombre del modelo | `R-PRI-04`, `R-PRI-06` | [EJECUTADO](evidencia/seu-eva/04_red_tldextract.out.txt) | Neutralizadas con variables de entorno; los logs del banco no se versionan |
| `G-VER-14`, `H-ANA-04` | Los pesos medidos en Python 3.14 difieren del catálogo: `mcp` 2.3.0 son 28 distribuciones y 33–39 MB (no 57 MB y 31); inspect_ai son 81 paquetes (no 40); statsforecast arrastra pyarrow, no numba | `R-CAT-06`, `R-CAT-02` | [EJECUTADO](evidencia/her-mcp-reg/16_sdk_dependencias_y_limites.out.txt), [EJECUTADO](evidencia/ana/07_tamano_delta.out.txt) | Matriz corregida en `02-VERSIONES.md` |
| `G-VER-17` | inspect-ai necesita su propio lock (`aiobotocore` choca con `boto3==1.44.19`); Presidio exige `numpy<2.5` y el lock fija 2.5.5 | `R-CAT-06` | [EJECUTADO](evidencia/versiones/15_inspect_ai.out.txt) | `requirements-eval.lock` solo para CI y local |
| `G-VER-17` | `six` ya está declarado en `requirements-sim.txt:14`: `R-CAT-02` ya está resuelto | `R-CAT-02` | [AQUALITY] `requirements-sim.txt:14` | Nada que hacer |
| `H-ING-03` | pg_partman no es un "plan B desde cero": el repo ya particiona `telemetria_raw` por mes sin extensiones desde F8 | `R-CAT-05`, `R-DEC-04` | [AQUALITY] `src/api/services/particionado.py:24,39` | Insumo para `R-DEC-04` |
| `H-ING-04` | La retención real de la serie cruda es de **7 días**, no 1 mes | `R-ETA-04` | [AQUALITY] `src/api/tasks/telemetry_tasks.py:174-190`; `.env.example:162` | Pregunta al usuario (`G-HAL-04`) |
| `H-ING-05`, `H-E4-09` | La agregación ignora los datos que llegan tarde y las alertas de desviación se repiten cada 5 minutos sin deduplicar | `R-ETA-04` | [AQUALITY] `src/api/tasks/telemetry_tasks.py:73-97` | Corregido en el spike de E4 |
| `H-E4-03` | Hoy `PATCH /alertas/{id}/atender` cierra sin motivo ni persona; el cierre con motivo de E4 **cambia el contrato** de esa ruta | `R-AUT-02.07` ("Parcial") | [AQUALITY] `src/api/services/alertas.py:179-191` | E4 exige `cierre_motivo` de 10 o más caracteres; ninguna pantalla llama hoy esa ruta |
| `H-E4-04` | La convención "las revisiones solo avanzan" no vale después de `0014`: `TestMigracionF27b` baja hasta `0014` | Convención de migraciones | [EJECUTADO](evidencia/ing-ser/23_ida_y_vuelta_e402.out.txt) | Toda migración nueva lleva `downgrade` real (`G-IND-07`) |
| `H-ING-07`, `H-ING-08` | Con TimescaleDB, los chunks no heredan las políticas RLS y la compresión no admite RLS; una base comprimida con TSL no se lee con la licencia `apache` | `R-DEC-04` | [EJECUTADO](evidencia/ing-ser/13_tsdb_extra.out.txt) | Vistas con `security_barrier` en la ruta TimescaleDB |
| `G-DES-12` | La guía de respaldo dice que `caddy_data` no se respalda; sin Internet y con CA interna, perderlo rompe la confianza de todos los equipos | Despliegue sin Internet | [AQUALITY] `docs/operacion/GUIA_BACKUP_RESTORE.md:34`; [EJECUTADO](evidencia/des-ci/21_respaldo_ca_interna.out.txt) | Respaldar `/data/caddy/pki` |
| `G-DES-14` | El mapa base viene de Internet en ejecución (cartocdn y arcgisonline) y el frontend descarga Google Fonts al construirse | `R-PRI-04` (no registrado como brecha) | [AQUALITY] `estiloBase.ts:16`, `:23`; [EJECUTADO](evidencia/des-ci/11_imagen_frontend.out.txt) | Pregunta al usuario |
| Parte 6 | El criterio 4 de `R-ETA-06` no es verificable con gitleaks sobre `docker save` | `R-ETA-06` | [EJECUTADO](evidencia/des-ci/24_gitleaks_contenido_imagenes.out.txt) | Acotarlo al texto del paquete y al código propio de cada imagen |
| `G-MOD-09`, parte 6 | La única cifra oficial de memoria del candidato abierto pequeño (unos 16 GB) no cabe en el ejecutor estándar de un repositorio privado (8 GB): "EVA corre en CI con un modelo pequeño" necesita otro modelo, otro servidor o un ejecutor propio | `R-ARQ-02` (EVA) | [EJECUTADO](evidencia/des-ci/22_docs_estado_commit_y_ejecutores.out.txt) | Modo (b) del banco solo en local hasta tener hardware |
| Parte 6 | `R-DEC-05` tiene dos nombres para la segunda opción: "nube" (L107) y "servidor de Aquality con dominio" (L904) | `R-DEC-05` | [AQUALITY] `docs/horizonte/AQUALITY_ROADMAP.md:107`, `:904` | La guía usa "nube" en E6 y la otra en E0; conviene unificar |
| Esfuerzo | E2 con el banco probablemente supera 5–7 semanas-persona; E1 sale en 5,8 (rango 4–6); F21 no cabe en las 3–5 de E6 | `R-ETA-07` | `G-E1-17`, `G-E2-17`, `G-E6-17` [ESTIMACIÓN] | Informativo |

## G-HAL-02 · Contradicciones entre partes de la guía y cómo quedaron

Las partes se escribieron en paralelo. Al integrarlas se resolvió esto; donde la resolución es una propuesta, queda rotulada.

| Tema | Conflicto | Resolución |
|---|---|---|
| Numeración de migraciones | Cada spike numeró por su cuenta | Tabla única en `G-IND-07` (`0021` a `0036`) |
| Cierre de alertas con motivo | E4 (`0032`) y E5 (`0036`) agregaban columnas de cierre distintas a `alertas` | Manda E4, porque el roadmap le asigna `R-AUT-02.07`. Nota de integración en `G-E5-24` |
| Firma de `consultar_norma` | `G-HER-12` usa `parametro/poblacion/escenario`; el spike de E2 usa `codigo`; E5 necesita normas y artículos (`H-E5-01`) | E2 entrega la forma por parámetro como primera variante de una unión con discriminador; E5 agrega la variante de normas (`G-E5-28`) [ESTIMACIÓN] |
| Cola de la analítica | El brief común sugería `ml` | `simulacion_batch` (`H-E1-01`, coincide con el roadmap) |
| Contexto del worker del asistente | E5 necesita la GUC `app.agente_ejecucion` en `Contexto` y `rls.aplicar` (`H-E5-02`) | Debe agregarla E3 (`G-ORQ-12`); sin ella el worker podría editar un borrador o cerrar una alerta, aunque nunca firmar |
| GUC de la cuenta de servicio | `G-E0-37` no fija `app.cuenta_servicio_id` (`H-E5-03`) | Propuesta: E0 la fija en la misma dependencia `requiere_cuenta_servicio` |
| Id de ejecución | E3 usa id entero y REG usa UUID (`H-E5-06`) | Propuesta: columna `ejecucion_uuid UUID UNIQUE` en `asistente_ejecuciones` |
| `downgrade` de REG | `G-REG-02` propone `NotImplementedError`, que rompe la prueba que baja hasta `0014` (`H-E5-10`) | `0030` necesita `downgrade` real (`G-IND-07`) |
| TimescaleDB y `aq_permisos_rls` | La ruta TimescaleDB necesita listas de permisos vacías; E0 define `CHECK cardinality(permisos) > 0` (`H-ING-01`, `H-E4-01`) | Solo si `R-DEC-04 = TimescaleDB`: relajar el CHECK y añadir excepciones en F13 (`G-SER-21`, `G-SER-23`) |
| Ubicación de `asyncua` | `G-VER-11` lo pone del lado del operador; `G-ING-07` lo empaqueta en el conector de Aquality | Si Aquality entrega el conector, va en `THIRD_PARTY_NOTICES.md` sin modificar (LGPL) (`G-VER-18`) |
| Nombre del lock del banco | `requirements-eva.txt` (`G-EVA-10`) frente a `requirements-eval.txt` (`G-VER-15`) | `requirements-eval.txt` / `requirements-eval.lock` |
| Pruebas de scorers de EVA | `G-EVA-10` las pone en el pytest normal, pero inspect-ai no cabe en el lock de desarrollo | Van en el trabajo propio del banco (`G-CI-07`) |
| Cita de `reautenticar` | `G-ORQ-08` cita `firma.py:287-306`; la función empieza en la L290 (`H-E5-14`) | La línea correcta es [AQUALITY] `src/api/services/firma.py:290` |
| Clave de spike en la evidencia de E0 | `evidencia/e0/scripts/env.sh:3` disparaba `generic-api-key` | Corregida a `cambiar-en-instalacion` antes de subir |
| Alcance de una cuenta de servicio | Ve todas las redes de su organización (`G-E0-47`, `H-ING-06`) | Se mantiene el contrato; restringir por puntos es pregunta al ingeniero |

## G-HAL-03 · Lo que quedó `[NO VERIFICADO]`

Agrupado por causa. El detalle de cada punto, con qué haría falta, está en el archivo de origen.

**Bloqueos de red del entorno de spikes** (no son fallas del diseño; se cierran desde una red sin esas restricciones):

| Qué | Host bloqueado | Afecta a |
|---|---|---|
| Cualquier prueba con un modelo de lenguaje real (llamadas a herramientas, tiempos, memoria, licencia por modelo), banco EVA modo (b), criterios 1–4 de E3 | huggingface.co, ollama.com, registry.ollama.ai | `R-DEC-03`, E3, EVA |
| Fórmula y gradualidad del IPUF | Sitios de la CRA y la SSPD | E1 criterio 4 |
| Licencia y sumas de BattLeDIM y LeakDB | zenodo.org | E1, banco de analítica |
| `libgomp1` en `python:3.14-slim-trixie` e `import mlforecast, lightgbm` en la imagen | deb.debian.org | E1 |
| Imagen de Martin y de llama.cpp; tamaño de Martin y de `worker-ml` | ghcr.io (capas) e índice de PyTorch | E0 (opción A de teselas), E6 |
| Paquete PGDG de pg_partman | apt.postgresql.org | E4 si `R-DEC-04 = pg_partman` |
| Licencias de las acciones de GitHub y fechas de algunas releases | API de GitHub (403) | CI |
| Modelos de stanza para español y su licencia | huggingface.co | SEU |
| Texto oficial de la Ley 1581 de 2012, Res. 0548 de 2022, CRA 1032 y 1038; Res. 0330 queda `pendiente_cotejo` | Sitios oficiales que no respondieron | E5 criterio 4, SEU |

**Necesitan el piloto, el hardware o el operador:**

- Instalación y actualización completas desde el paquete en una VM sin Internet (criterios 1–3 de `R-ETA-06`).
- Roles y prueba negativa de escritura en el servidor OPC UA real del operador; búfer persistente del conector; puente MQTT → HTTPS completo; volumen real y prueba de carga.
- Rendimiento de las teselas por la API con la red del piloto.
- RAM libre del servidor del operador en hora pico (`R-DEC-03`); reserva de GPU en Compose.
- SL objetivo de IEC 62443 (se fija con el operador); los textos de IEC 62443-3-3 y OPC UA Part 4 son de pago, así que el mapeo FR1–FR7 es `[ESTIMACIÓN]`.
- Valores de las reglas analíticas (`k`, `h`, ventana nocturna, límites de C, umbrales de IANC): quedan como reglas `pendiente_revision_ingeniero`.

**Necesitan Node 24 o un entorno completo** (la sesión tenía Node 22 y `pg_dump` 16):

- `make test-frontend`, `e2e/contenedor.sh` y todas las pantallas nuevas de E0 a E6 (el diseño del frontend es `[ESTIMACIÓN]` en todas las etapas).
- `test_restauracion_de_respaldo_anterior_a_f8` con `pg_dump` 18.
- `test_f13…::test_listados_con_la_red_de_b_transversal` falla sin worker de Celery (`/health` da 503): es del entorno, igual antes y después de los cambios.

**Diseño sin ejecutar todavía** (rotulado `[ESTIMACIÓN]` en su archivo):

- E0: opción A de teselas (ticket HMAC); sintaxis de Caddy para `/tiles`; tableros de Grafana con las columnas nuevas.
- E2: convivencia del servidor MCP con los middlewares reales de `api.main`; `rls.contexto` dentro de `to_thread`; tasa con Valkey; firma de `calcular_balance_ipuf`.
- E3: enganche del progreso con `process_tool_call`; captura de red que demuestre cero conexiones salientes; egreso controlado con la nube activa; rama "SEU caído".
- E4: ruta TimescaleDB sin `downgrade` ni F13; pg_partman con `PGTZ=America/Bogota`; `vigilar_ingesta`; rutas `GET /lotes` y `/puntos`.
- E5: modo borrador de ORQ, incorporación al PDF, endpoints y pantallas; verificación pública de un dictamen con memoria incorporada.
- E6: CI propuesto corriendo en GitHub (Actions no corre por el problema de facturación); arranque por digest con `overlay2`; renovación de la hoja de la CA interna a las 12 h; firma del paquete.

## G-HAL-04 · Preguntas para el usuario

Ninguna bloquea escribir código de E0. Las marcadas **antes de E0** o **antes de E1** cambian lo que se programa.

1. **Antes de E0.** ¿Teselas por la API (opción B de E0.3, recomendada), aunque reemplace a Martin en producción y requiera un ADR nuevo?
2. **Antes de E0.** ¿Se agrega la reautenticación a la revocación de avales (`G-E0-40`)?
3. **Antes de E0.** ¿Se mantiene la cadena de hashes (`0022`) en E0 o se deja para REG en E2?
4. **Antes de E0.** ¿Se separa el usuario de migraciones del usuario de la app, para que la app no conecte como superusuario (`G-E0-45`)?
5. **Antes de E0.** ¿La landing firma como "The Blue Company" o como "Aquality S.A.S. (en constitución)" (`G-E0-48`)?
6. **Antes de E1.** ¿Se acepta `libgomp1` en la imagen `api` para LightGBM, o se usa el regresor de scikit-learn y se deja LightGBM fuera? **Cerrada (2026-12-28, `E1a`):** sin LightGBM y sin `libgomp1`; se usa `HistGradientBoostingRegressor`.
7. **Antes de E1.** La imagen `api` queda a unos 14 MB del límite de 1 GB del CI y E1 suma ≈276 MB: ¿se sube el límite del CI o se separa la imagen de simulación? **Cerrada (2026-12-28, `E1a`):** ni una ni otra. El CI medía el tamaño comprimido (216 MB); el real, sin comprimir, pasa de 719 a 973 MB en disco y desde `E1a` es el que se compara con 1 GB.
8. **Antes de E1.** ¿Las tablas de evidencia de solo inserción pasan a `ON DELETE RESTRICT` para que borrar una red no borre su historia (`H-E1-04`)? **Cerrada (2026-12-28, `E1a`):** sí para la tabla nueva `forecast_runs`; las anteriores no cambian.
9. ¿Las preguntas reales del piloto y la red del operador que necesitan pueden vivir en el repositorio, o van fuera según el convenio de datos?
10. ¿Es aceptable una huella SHA-256 del archivo de pesos en el resumen del banco (`R-PRI-06`)?
11. ¿`SEU` y la prueba "ninguna herramienta devuelve datos personales" deben cubrir también al personal y al firmante, no solo a suscriptores?
12. ¿Se acepta la tasa de bloqueos de la guardia estricta de `SEU`, o se activa el NER permisivo desde el inicio?
13. ¿`auditar_proyecto` de solo lectura en E2, o no existe hasta E5?
14. ¿Retención del texto de las preguntas en la tabla de ORQ? ¿`verificar_firma` puede devolver nombre y matrícula del firmante?
15. ¿Qué roles ven el asistente en E3? ¿La nube se decide por organización o también por pregunta? ¿Plazo de una aprobación pendiente (se propone 24 h)?
16. `R-DEC-04` con `G-SER-30` como insumo; meses de retención de la serie cruda (hoy son 7 días; se proponen 13 meses); ¿se retira `limpiar_telemetria_raw`?
17. E5: ¿texto "Reportada como completada por <persona>"? ¿Se retiran los contactos de `cuadrillas`? ¿Roles propuestos para cada acción? ¿Quién coteja las normas y cada cuánto?
18. E6: ¿mapa base sin fondo o fondo local con revisión de la ODbL? ¿Grafana (AGPL) y Uptime Kuma en el paquete? ¿Redistribuir la imagen de Ollama con bibliotecas NVIDIA? ¿Ejecutor propio para el banco? ¿Checks requeridos en `main`? ¿F21 entra en el piloto?
19. ¿Se encarga la revisión legal de TSL, AGPL y GPL antes de la primera venta?
20. **Antes de encender la detección (`E1b`).** ¿La diferencia con el modelo tiene su propio límite, aparte de `CUSUM_H`? Con `h = 5` da alguna falsa alarma en el 46,8 % de los años sin fuga; con `h = 10`, en el 7,0 %, pero ese valor deja al caudal nocturno en 43,8 % de detección a 25 días ([informe](../../verificaciones/2026-12-29-e1b-posibles-fugas.md)). **Cerrada (2026-12-29, revisión del PR #39):** sí, `CUSUM_H_RESIDUO` con valor inicial 10. El ingeniero revisa los dos límites, y las falsas alarmas se miden con datos del operador antes de encender este método.
21. ¿Los tableros de Grafana avisan que los datos son de demostración? `grafana_bi` no puede leer `networks.is_demo`: exige una migración que reescriba `aq_grant_bi()` y cambiar los cinco tableros.

## G-HAL-05 · Preguntas para el ingeniero y el operador

- **Ingeniero del piloto:** umbral de "tubería de riesgo" e IRCA de la Res. 2115 en BI; macromedición por sector y su periodo; ventana nocturna y periodo de referencia del MNF; límites de C por material y si se puede hacer una prueba de hidrante en F17; 30–50 preguntas reales por categoría para el banco; formatos reales de suscriptor, cuenta contrato y medidor; qué texto libre se escribe en notas; tamaño de red y tiempo aceptable para una simulación síncrona; umbral `k` de huecos; restringir cuentas de servicio a sus puntos; deduplicar alertas de desviación; secciones de la memoria técnica de un dictamen; tabla severidad → prioridad.
- **Operador:** conducto C1a (lector en la DMZ) o C1b (la OT publica MQTT en la DMZ); producto del servidor OPC UA y cómo crea un rol de solo lectura; puntos y periodos; SL objetivo; PKI y DNS internos o CA interna de Caddy; destino de respaldos fuera del servidor; Docker 29 con almacén containerd; quién transporta el paquete y por qué canal va la huella; RAM libre en hora pico.

## G-HAL-06 · Decisiones necesarias antes de empezar E0 y E1

| Decisión | ¿Bloquea E0? | ¿Bloquea E1? | Por qué |
|---|---|---|---|
| `R-DEC-01` aprobar el roadmap | No | No | Solo bloquea las etapas de agente (E2 en adelante) |
| `R-DEC-02` operador piloto | **Sí, para cerrar E0** | Sí, para activarlo en el piloto | E0 incluye el convenio de datos y la compuerta `R-COMP-01`, que requiere un operador. El código de E0 y E1 puede empezar antes |
| `R-DEC-05` modo de despliegue | **Sí, en parte** | No | E0 toca Compose, Caddy y CI (`G-E0-10`); con el servidor del operador hace falta TLS sin Internet y respaldo de la PKI (`G-DES-12`) |
| `R-DEC-07` puntos de campo | **Sí, para cerrar E0** | Sí, para la calibración de rugosidad | Lo fija el ingeniero |
| `R-DEC-03` hardware del modelo | No | No | Bloquea E3 |
| `R-DEC-04` series de tiempo | No | No | Bloquea E4 (`0033`) |
| Compuerta `R-COMP-01` | — | **Sí, para activar E1 en el piloto** | El desarrollo de E1 puede ir en paralelo; se activa con `ANALITICA_HABILITADA=true` después de la compuerta |
| Preguntas 1–5 de `G-HAL-04` | Sí, cambian lo que se programa | — | Teselas, reautenticación del aval, cadena de hashes, usuario de la app, firma de la landing |
| Preguntas 6–8 de `G-HAL-04` | — | Sí, cambian lo que se programa | `libgomp1`, tamaño de la imagen, `ON DELETE RESTRICT` |

## G-HAL-07 · Dónde está el detalle

| Archivo | Sección |
|---|---|
| `02-VERSIONES.md` | "Hallazgos para 11-HALLAZGOS" |
| `03-E0-PUESTA-EN-PILOTO.md` | "Hallazgos para 11-HALLAZGOS" (`G-E0-40` a `G-E0-48`) |
| `04-E1-ANALITICA.md` | "Hallazgos para 11-HALLAZGOS" (`H-E1-01` a `H-E1-13`) |
| `05-E2-HERRAMIENTAS-MCP.md` | "Hallazgos para 11-HALLAZGOS" |
| `06-E3-ASISTENTE-LOCAL.md` | "Hallazgos para 11-HALLAZGOS" (`H-E3-01` a `H-E3-05`) |
| `07-E4-TELEMETRIA.md` | "Hallazgos para 11-HALLAZGOS" (`H-E4-01` a `H-E4-11`) |
| `08-E5-FLUJOS-APROBACION.md` | "Hallazgos para 11-HALLAZGOS" (`H-E5-01` a `H-E5-14`) |
| `09-E6-DESPLIEGUE.md` | "Hallazgos para 11-HALLAZGOS" |
| `10-TRANSVERSAL.md` | Una sección "Hallazgos para 11-HALLAZGOS" al final de cada parte (`H-ORQ`, `H-MOD`, `H-NUB`, `H-SEU`, `H-EVA`, `H-ANA`, `H-ING` y los de HER, MCP, REG, DES y CI) |
