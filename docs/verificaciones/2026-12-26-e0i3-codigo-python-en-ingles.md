# E0i3 · Código Python en inglés

Fecha: 26 de diciembre de 2026. Rama `HorizonF6`. Banco de pruebas en la nube: 4 CPU y 15 GB, Python 3.14, PostgreSQL 18, Valkey 9. Datos de prueba.

Los módulos, clases, funciones, variables, comentarios y docstrings de `src/`, `scripts/*.py` y `tests/` pasan al inglés según [`GLOSARIO_CODIGO_INGLES.md`](../arquitectura/GLOSARIO_CODIGO_INGLES.md). También cambian las tareas y las colas de Celery. Las rutas, los parámetros, los JSON, los textos que ve el usuario y la base de datos no cambian. No quedan nombres viejos como alias.

**Al actualizar una instalación hay que vaciar las colas antes:** [`GUIA_ACTUALIZACION.md`](../operacion/GUIA_ACTUALIZACION.md) trae los pasos y la tabla de nombres viejos y nuevos.

## Resultados

| Comprobación | Resultado |
| --- | --- |
| `ruff check`, `ruff format --check`, `mypy` (177 archivos), `guardrails.py`, `pre-commit --all-files` | Sin errores |
| Pruebas del servidor, con un worker real en las colas nuevas | 1.377: 1.376 correctas y 1 omitida, que ya se omitía antes (al empezar eran 1.359 con 2 omitidas) |
| Pruebas de la interfaz (Vitest) | 163 de 163 |
| Pruebas en navegador, sin cambiar la interfaz | 43 de 43 |
| `alembic upgrade head` en una base nueva, bajar a `0014_gestion_usuarios` y volver | Esquema idéntico antes y después |
| `python -m scripts.compare_schemas` (cadena anterior a Alembic contra base nueva) | Idénticos |
| SHA-256 de cada `red_activa.inp` | Iguales |
| Actualización con el Compose de producción, desde la versión anterior y siguiendo la guía | Colas en cero, arranque a la primera, humo correcto |
| Respaldo cifrado y simulacro en un entorno limpio (`prueba_restauracion.sh`) | 4 dictámenes, 2 reportes y 18 objetos verificados; humo correcto |
| `restore.sh` en sitio con un respaldo **anterior** a E0i3 | Verificado; el token anterior responde 401; humo correcto |
| `restore.sh` en sitio con un respaldo de E0i3 | Verificado; humo correcto, incluido el bloqueo 429 |

La restauración completa sobre el Compose de producción, que quedó pendiente en E0i2, se probó aquí de punta a punta.

## Contrato de la API

Se comparó `openapi.json` antes y después. Rutas, parámetros, campos, textos, códigos de respuesta y etiquetas son iguales. Solo cambian nombres internos:

- 112 `operationId` de 130 (FastAPI los forma con el nombre de la función);
- 43 nombres de esquemas, con su `title` y sus referencias;
- 14 títulos automáticos de respuestas (`Response <operationId>`).

La interfaz no usa ninguno de ellos. La lista de esquemas está al final.

## Lo que ni ruff ni mypy detectan

Se renombró con el árbol de sintaxis y los tipos de mypy, no con reemplazos de texto. Aparte se revisaron los nombres escritos dentro de textos: `monkeypatch.setattr("…")`, nombres de tareas, `python -m`, rutas de archivos en pruebas y argumentos de tareas encoladas. Casos que habrían pasado sin aviso:

- **Pruebas que ya no probaban nada.** Dos pruebas buscaban nombres viejos en el código (`sesion_de_tarea` en los routers y constantes `UMBRAL…`). Con los nombres nuevos habrían pasado siempre. Ahora buscan los nombres actuales.
- **Argumentos de tareas.** Los argumentos con nombre de las tareas también cambiaron (`importacion_id` → `import_id`). Quien las encola y quien las recibe cambian en el mismo commit.
- **`.gitleaksignore`.** Guarda rutas y líneas: la entrada del árbol actual cambió y la del historial conserva la ruta vieja.

Pruebas nuevas: cada cola de `TASK_ROUTES` tiene un worker en los dos Compose, ningún Compose consume una cola que no existe, y ningún router contiene `text(`.

## Lo que se dejó como estaba

- **Variables de entorno** (`ALMACEN_*`, `RETENCION_*`, `LOGIN_MAX_FALLOS`, etc.) y **servicios del Compose** (`almacen`, `worker-auditoria`): cambiarlos rompería instalaciones.
- **Valores guardados y claves con las que se calculan huellas:** estados, roles, códigos de reglas, `datos_render`, resultados de auditoría, prefijos del almacén, manifiestos, claves de Redis y el prefijo `TareaAbandonada:`.
- **Campos Pydantic, parámetros de FastAPI y alias `AS nombre`:** son el contrato de `E0i4`.
- **Opciones de los comandos** (`migrar`, `--solo-esquema`, `--red`): las usan los scripts `.sh` y las guías.
- **Tres descripciones de OpenAPI** nombran colas viejas (`simulacion_interactiva`, `simulacion_batch`, `auditoria`). Son texto publicado y no debían cambiar en esta fase; se corrigen en `E0i4`.
- **Dos comentarios del frontend** citan pruebas por su nombre viejo; esta fase no toca `frontend/`.
- `docs/horizonte/` y `docs/archive/` citan los nombres de su fecha.

## Error encontrado, corregido después de esta fase

**Bloqueo mutuo al quitar un punto de un plan de visita.** `DELETE /visitas/planes/{id}/puntos/{pid}` bloquea primero los puntos y después el plan; la simulación del plan, en el worker, lo hace al revés. Si coinciden, PostgreSQL cancela una de las dos y la API responde 500. Apareció una vez en las corridas de prueba y ya existía antes de esta fase. Editar un punto (`PATCH`) tenía el mismo problema.

**Corregido después**, en `HorizonF6b`: toda edición bloquea primero el plan (`_open_plan` en `src/api/services/visits.py`), con prueba (`test_editing_a_point_does_not_deadlock_with_the_simulation`).

## Lo que no se probó

- `test_voided_opinion_is_not_a_reason` se omite, igual que antes, si la base de prueba no tiene un perfil profesional.
- La imagen `worker-ml`: aquí no se puede descargar PyTorch (`download.pytorch.org`). La construye el CI. Las tareas de IA sí se probaron en la suite, con un worker en la cola `ml`.
- La imagen oficial de Martin en el Compose: aquí corrió el mismo programa (1.16.1) en una imagen propia. La oficial la usa el CI.
- La etapa de compilación de la imagen `api` usó `python:3.14-trixie` en lugar de instalar gcc con apt, que aquí está bloqueado. La imagen final es la misma.
- Una actualización con miles de tareas en espera. Se probó con doce peticiones seguidas.

## Esquemas de OpenAPI que cambiaron de nombre

| Antes | Ahora |
| --- | --- |
| `AlertaCreate` | `AlertCreate` |
| `AlertaUpdate` | `AlertUpdate` |
| `AnularIn` | `VoidIn` |
| `AprobarRequest` | `ApproveRequest` |
| `AvalarIn` | `EndorseIn` |
| `Body_crear_proyecto_api_v1_auditoria_proyectos_post` | `Body_create_project_api_v1_auditoria_proyectos_post` |
| `Body_diagnostico_api_v1_auditoria_diagnostico_post` | `Body_diagnosis_api_v1_auditoria_diagnostico_post` |
| `Body_guardar_perfil_api_v1_perfil_profesional_put` | `Body_save_profile_api_v1_perfil_profesional_put` |
| `Body_registrar_datalogger_api_v1_campo_mediciones_datalogger_post` | `Body_record_datalogger_api_v1_campo_mediciones_datalogger_post` |
| `Body_subir_modelo_api_v1_redes_importaciones_post` | `Body_upload_model_api_v1_redes_importaciones_post` |
| `Body_upload_csv_facturacion_api_v1_calibracion_upload_post` | `Body_upload_billing_csv_api_v1_calibracion_upload_post` |
| `CierreIn` | `ClosePlanIn` |
| `CierreRequest` | `ShutdownRequest` |
| `ConfirmarImportacion` | `ConfirmImport` |
| `DesbloqueoRequest` | `UnlockRequest` |
| `EditarRed` | `EditNetwork` |
| `EmpalmesIn` | `ConnectionsIn` |
| `EnlaceIn` | `LinkIn` |
| `EscenarioCreate` | `ScenarioCreate` |
| `ExcepcionIn` | `ExceptionIn` |
| `FirmarIn` | `SignIn` |
| `LecturaSchema` | `ReadingSchema` |
| `MedicionPuntualIn` | `SpotMeasurementIn` |
| `ModificacionCreate` | `ScenarioChangeCreate` |
| `ModificarIn` | `ModifyIn` |
| `OperarValvulaRequest` | `OperateValveRequest` |
| `PrediccionHora` | `HourForecast` |
| `PrediccionNodo` | `NodeForecast` |
| `PuntoControlIn` | `ControlPointIn` |
| `PuntoIn` | `PointIn` |
| `PuntoPatch` | `PointPatch` |
| `RechazoRequest` | `RejectRequest` |
| `RedBase` | `NetworkBase` |
| `RedOut` | `NetworkOut` |
| `ReglaIn` | `RuleIn` |
| `RespuestaPrediccion` | `ForecastResponse` |
| `RevocarAvalIn` | `RevokeEndorsementIn` |
| `SimulacionLanzada` | `SimulationLaunched` |
| `SimulacionOut` | `SimulationOut` |
| `UsuarioIn` | `UserIn` |
| `ValidacionIn` | `ValidationIn` |
| `api__routers__perfil_profesional__ActivacionIn` | `api__routers__professional_profile__ActivationIn` |
| `api__routers__usuarios__ActivacionIn` | `api__routers__users__ActivationIn` |
