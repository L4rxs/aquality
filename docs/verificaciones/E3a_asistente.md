# Verificación E3a — Motor del asistente: sesiones, cola `agents`, orquestador y verificador de cifras

- **Rama:** `HorizonF22` → `Horizon` (PR #47)
- **Migración:** `0031_assistant`
- **ADR:** [0021](../adr/0021-arquitectura-modelo-y-privacidad.md) (manda sobre la guía técnica) y [0022](../adr/0022-servidor-mcp-interno.md)
- **Estado de entrega:** todo **apagado por defecto**. No hay modelo de lenguaje real (E3c) ni pantalla (E3b).
- **Operación:** [`docs/operacion/ASISTENTE.md`](../operacion/ASISTENTE.md)

## 1. Qué hace

1. La persona crea una sesión y envía una pregunta. La API la guarda y responde 202.
2. El worker de la cola `agents` la toma y se la pasa al modelo con una lista cerrada de tres herramientas: `analyze_shutdown`, `query_regulation` y `verify_signature`.
3. El modelo pide herramientas por `/mcp/`, a nombre de esa persona. Si una herramienta lanza un cálculo, el orquestador espera su final con `task_status`, sin gastar turnos del modelo, y le entrega el resultado.
4. El verificador compara cada cifra de la respuesta con lo que devolvieron las herramientas **en esa pregunta**. Si una no tiene respaldo, la respuesta se bloquea: el texto se descarta y no lo entrega nadie.
5. La persona consulta el estado por sondeo.

| Pieza | Archivo |
|---|---|
| Tablas, RLS y guardas | `alembic/versions/0031_assistant.py` |
| Credencial de la persona | `src/api/core/assistant_credential.py`, `src/api/mcp/{auth,rate_limit,server}.py` |
| Herramienta → roles | `src/api/services/tools/access.py` |
| Sesiones, orquestador, verificador, aprobaciones y proveedor | `src/api/services/assistant/` |
| Tareas | `src/api/tasks/agent_tasks.py`, `src/api/tasks/maintenance_tasks.py` |
| API | `src/api/routers/assistant.py`, `src/api/schemas/assistant.py` |

## 2. Decisiones y su motivo

### 2.1 Tablas

- `assistant_settings` (plazo de la organización), `assistant_sessions` (dueño y clave de huellas), `assistant_messages` (una fila por pregunta, con su respuesta) y `assistant_approvals`.
- **Pregunta y respuesta van en la misma fila, y su `id` es el `execution_id` de `agent_ledger`.** Así una pregunta no puede tener dos ejecuciones ni dos respuestas. Con dos filas habría que vigilar esa regla en el código.
- **Las sesiones son personales:** la política `aq_isolation` exige la organización **y** el usuario. Un `admin` de la misma organización tampoco las ve. La única excepción es el modo de sistema, que usa la tarea de borrado.
- **Lo aprobado se compara completo.** El servidor llena los argumentos opcionales que el modelo omite; la comparación los llena en los dos lados. Antes, una herramienta con un argumento opcional habría quedado rechazada aunque la persona la aprobara.
- **Decisión que no cambia y texto que sí se borra.** Un disparador rechaza cualquier `UPDATE` de una decisión tomada, pero no el `DELETE`. La constancia permanente (quién aprobó o rechazó, y cuándo) es un evento de `agent_ledger`, que no se puede borrar y solo tiene huellas. Se borra el texto; no se borra el hecho.

### 2.2 Identidad de la persona

El worker le presenta a `/mcp/` una credencial firmada `aqp_…`:

- Va firmada con HMAC-SHA-256 y una clave derivada de `SECRET_KEY`, distinta de la de las sesiones de usuario. Una cuenta de servicio solo conoce su clave `aqs_…`, así que no puede fabricar una.
- Lleva organización, persona y ejecución. Dura 60 segundos y se emite una por petición HTTP.
- Solo sirve mientras esa pregunta esté `en_curso` y sea de esa persona, comprobado en la base. Si la pregunta termina o se borra, deja de servir.
- No dice el rol. En cada llamada, el servidor lee de la base si la persona sigue activa y cuál es su rol.
- No se guarda en la base, en Celery ni en los registros.

| Alternativa | Por qué no |
|---|---|
| Cabecera con el número de usuario | Cualquier cuenta de servicio podría suplantar a alguien |
| Cuenta de servicio dedicada al asistente | `/mcp/` seguiría sin saber quién pregunta, y su clave habría que guardarla en claro en el worker |
| Reusar la sesión de la persona (JWT) | Abriría toda la API, duraría más que la pregunta y pasaría por Celery |
| Ficha al azar guardada en la base | También es segura, pero obliga a crearla, pasarla y borrarla. La fila de la pregunta ya cumple ese papel: dice si la ejecución sigue viva |

Con `user_id` en `registry.invoke`, el RLS aplica `user_networks` igual que en la aplicación. `agent_ledger` registra a la persona y el mismo `execution_id` en toda la pregunta. Las cuentas de servicio no cambian: una ejecución por llamada, sus alcances y su límite.

### 2.3 Herramienta → roles

Sale de los `require_role` reales. `tests/test_e3_tool_roles.py` compara esta tabla con las rutas: si alguien cambia una, la prueba falla.

| Herramienta | Ruta equivalente | `admin` | `gerencia` | `ingeniero` | `operador` |
|---|---|:-:|:-:|:-:|:-:|
| `analyze_shutdown` | `POST /api/v1/scenarios/shutdown` | sí | no | sí | sí |
| `audit_project` | `GET /api/v1/audits/projects/{pid}` | sí | sí | sí | no |
| `compare_field_data` | `GET /api/v1/field-measurements/metrics` | sí | sí | sí | sí |
| `compute_confidence_band` | `POST /api/v1/network-elements/confidence/recompute` | sí | no | sí | no |
| `compute_ipuf_balance` | `GET /api/v1/analytics/ipuf-balance` | sí | sí | sí | no |
| `import_report` | `GET /api/v1/networks/imports/{import_id}` | sí | no | sí | no |
| `query_regulation` | `GET /api/v1/audits/rules` | sí | sí | sí | no |
| `simulate_network` | `POST /api/v1/networks/{network_id}/simulate` | sí | sí | sí | no |
| `suggest_field_visits` | `GET /api/v1/visits/suggestions` | sí | no | sí | no |
| `task_status` | `GET /api/v1/tasks/{task_id}` | sí | sí | sí | sí |
| `telemetry_series` | `GET /api/v1/telemetry/sensors` | sí | sí | sí | sí |
| `verify_signature` | `GET /api/v1/audits/verify/{fingerprint}` (pública) | sí | sí | sí | sí |

El modelo solo ve tres de ellas, y menos si el rol no alcanza. Una herramienta que no esté en la tabla no la usa nadie.

### 2.4 Orquestador

- Límites por pregunta: 8 peticiones al modelo, 6 herramientas (una a la vez) y 15 minutos.
- Mientras espera un cálculo, consulta cada 1, 2, 3 y después 5 segundos: unas 12 llamadas por minuto, lejos del límite de 60.
- El proveedor sale de la configuración y solo admite `local` con una dirección de la red propia. Sin modelo, responde que no está disponible. El modelo de prueba vive en `tests/`, que no entra en la imagen: no hay ninguna variable que lo active.
- Lo que dicen la pregunta y las herramientas son datos. No pueden ampliar permisos, porque estos salen de la lista cerrada y de la base.
- **Entrega repetida:** `claim` toma la pregunta con un solo `UPDATE … WHERE status = 'en_cola'`. Si el worker murió a mitad, la segunda entrega la cierra como `interrumpida` en vez de responder dos veces.
- **Borrado a mitad:** la respuesta se guarda con la fila bloqueada. Si la sesión ya no existe, no se guarda nada.
- Antes de mostrar la respuesta se comprueba otra vez que la persona conserva su rol y sus redes.

### 2.5 Verificador

Es el mismo del banco E2c, movido a `src/api/services/assistant/verifier.py`; el banco importa ese archivo. No hay un segundo verificador. Una cifra que viene en la pregunta no es respaldo: tiene que salir de una herramienta.

Una segunda revisión lo atacó con 53 respuestas falsas o sin respaldo y **45 pasaban**. Se corrigió: hoy pasa una sola, sin sentido («percentil 95 de mca»). Ahora también bloquea:

| Respuesta falsa | Por qué pasaba |
|---|---|
| «La presión **se eleva** 6,3 mca», «6,3 mca **más alta**», «**+**6,3 mca», cuando en realidad baja | Solo conocía algunos verbos, y siempre antes de la cifra |
| «La presión **cambia** 6,3 mca» | No dice si sube o baja. Una caída se debe contar como caída |
| «La presión baja **a** 6,3 mca» | 6,3 es lo que baja, no la presión que queda. Una prueba la daba por correcta |
| «La presión baja a **doce**», «**quince** viviendas», «se **duplica**» | Un número en letras sin unidad conocida no se leía |
| «14 **atm**», «14 **gpm**», «14 **minutos**», «**$**14» | Una unidad desconocida se leía como conteo, y un conteo de 14 nodos la respaldaba |
| «Lo exige la **Resolución 999 de 2030**» | Las normas y las huellas se saltaban sin comprobarlas |
| «La presión es **45mca**», si el modelo escribió «45mca» como parámetro de la consulta | La herramienta repite ese parámetro, y eso contaba como respaldo |

Las unidades, los verbos y los números sin tilde valen también para el banco. Lo demás solo lo exige el asistente.

### 2.6 Huella de la pregunta

`question_fingerprint` pasa a ser un HMAC con la clave de la sesión, que se borra con el texto. Las filas viejas de `agent_ledger` no cambian y la cadena, con filas de las dos clases, sigue verificando.

### 2.7 Registros

`pydantic-ai` trae la librería `rich`, y con ella los errores de la consola empezaron a mostrar las variables locales, entre ellas la pregunta. Se corrigió en `src/api/core/logging.py`. Lo encontró la prueba de privacidad.

## 3. Imagen `api`

| Medición local | Bytes |
|---|---:|
| Antes de E3a | 952.508.416 |
| Con las dependencias nuevas, sin recortar | 1.085.546.496 |
| **Final** (con archivos temporales del computador de prueba) | **963.596.288** |
| Límite del CI (no cambió) | 1.000.000.000 |

Entraron 26 paquetes y no cambió la versión de ninguno de los que ya estaban. Se quitó lo que no se ejecuta: el cliente S3 de Arrow y su copia repetida, datos de ejemplo de `statsmodels`, festivos en otros idiomas, código C de `fontTools` y símbolos de depuración. El `Dockerfile` comprueba al construir que lo demás sigue cargando.

## 4. Resultados

Local, con Python 3.14, PostgreSQL 18 con PostGIS 3.6, Valkey 9.0.8, Celery real, SeaweedFS, Azurite y el corpus de redes completo:

| Comprobación | Resultado |
|---|---|
| `ruff check .` | sin errores |
| `ruff format --check .` | 499 archivos con formato correcto |
| `mypy` | 0 errores en 249 archivos |
| `python scripts/guardrails.py` | sin hallazgos |
| `gitleaks` 8.30.1, carpeta | sin hallazgos |
| `gitleaks` 8.30.1, commits de la rama | sin hallazgos |
| Suite completa (`pytest tests/`), en tres partes con bases separadas | **2.349 pasan, 3 fallan, 2 omitidas** en la primera corrida; las 3 se corrigieron y pasan |
| Segunda revisión: suite completa, en tres partes con bases separadas | **2.394 pasan, 1 falla, 2 omitidas**. La falla era de la corrección misma (dos claves internas en español); se corrigió y pasa |
| Banco (`tests/ai_evaluation/run_ci.sh`) | **pasa**: 78 pruebas unitarias, 125 muestras, 12 de 12 controles negativos detectados, 0 cifras inventadas |
| `red_activa.inp` de las 5 redes | sin cambios (SHA-256 antes y después) |
| `docker-compose*.yml` | válidos; el worker del asistente solo aparece con `--profile assistant` |

Las tres fallas de la primera corrida y su corrección:

1. `test_the_system_role_only_works_with_the_data`: lista exacta de permisos por tabla. Se agregaron las cuatro tablas nuevas con sus permisos mínimos.
2. `test_lists_with_the_network_of_b_everywhere`: recorre todas las rutas y el asistente apagado responde 503. La prueba ahora lo enciende, y así también comprueba el aislamiento entre organizaciones en las rutas nuevas.
3. `test_requirements_are_sources_and_not_exact`: el proyecto no admite `==` en las listas fuente. La dependencia quedó `>=2.81.0,<2.81.1`, que da la misma versión 2.81.0; los bloqueos no cambiaron.

Las dos omitidas se corrieron aparte y pasan: una pedía `gitleaks` en el equipo y la otra, un perfil profesional que no había en esa base.

No se corrió en local la prueba E2E con navegador: la hace el CI con la pila completa.

### Las pruebas sí detectan la falla

Cada control se desactivó un momento en la copia local y se restauró después:

| Control desactivado | Resultado | Ejemplos de lo que falla |
|---|---|---|
| Verificador: aprueba todo | **57 fallan**, 63 pasan | `test_a_wrong_figure_is_blocked` (42 casos), `test_a_wrong_figure_never_comes_out` (inventada, alterada, otra unidad, en letras, sentido al revés), `test_a_blocked_answer_has_no_text` |
| Límite de redes: la consulta no dice qué persona pregunta | **2 fallan**, 45 pasan | `test_a_person_limited_to_one_network_does_not_see_the_others`, `test_a_limited_person_does_not_get_another_network_through_the_model` |

## 5. Límites conocidos

1. **No se probó con un modelo de lenguaje real.** Todas las pruebas usan respuestas guionizadas. La calidad de las respuestas se mide en E3c.
2. **Cada pregunta es independiente.** El modelo no recibe las preguntas anteriores de la sesión, así que «¿y el de al lado?» no funciona. Se hizo así para que una cifra de otra pregunta no pase por respaldo.
3. **El verificador revisa cifras, no frases.** Una afirmación falsa sin números, como «el cierre es seguro», no se bloquea. «Un nodo» y «ninguno» tampoco se leen como cifras. Y comprueba que el valor y su unidad existan en la salida, no que la frase los atribuya al elemento correcto: «N-7 tiene 12 mca» pasa si los 12 mca son de otro nodo. También puede bloquear una respuesta correcta mal redactada: se prefirió ese error, y `E3c` debe medir con qué frecuencia pasa.
4. Las huellas de entrada y salida de las herramientas en `agent_ledger` no llevan clave, como desde E2a. Los argumentos de las tres herramientas son el número de la red, el identificador de una tubería, el parámetro de una norma o la huella de un documento, no la pregunta. Pero los elige el modelo: E3b debe tenerlo en cuenta en su filtro de privacidad.
5. Quien tenga `SECRET_KEY` podría fabricar la credencial de la persona, como ya podría fabricar una sesión. Solo la tienen los procesos de la plataforma.
6. Los respaldos conservan el texto 30 días más ([`ASISTENTE.md`](../operacion/ASISTENTE.md), sección 5).
7. Ninguna herramienta de producción pide aprobación: el mecanismo se probó con una herramienta que solo existe en las pruebas. E5 será la primera en usarlo.
8. `E2c` sigue `en curso`: falta la revisión del ingeniero con matrícula.
