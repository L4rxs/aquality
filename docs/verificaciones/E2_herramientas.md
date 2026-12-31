# Verificación E2a — Registro encadenado de agentes (`REG`) y catálogo de herramientas (`HER`)

- **Rama:** `HorizonF17` → `Horizon`
- **Migración:** `0030_agent_ledger` (desde `0029_ipuf_balance`)
- **Alcance:** tablas `agent_ledger` y `agent_ledger_heads`, servicio `agent_ledger.py`, verificador `scripts.verify_agent_ledger`, contrato base `HER`, 11 herramientas de dominio + auxiliar `task_status`, dos tareas Celery de solo lectura (`simulate_network`, `compute_confidence_band`) y 12 esquemas dorados en `tests/golden/tools/*.json`.
- **Fuera de alcance:** servidor MCP (`/mcp/`), `response_model` de endpoints HTTP, pantalla `/tools`, banco de evaluación `EVA`, modelos de lenguaje y exportación diaria automática del ancla externa.

## 1. Decisiones tomadas y por qué

1. **Cierre total de `agent_ledger_heads` para la aplicación (`0030_agent_ledger`):**
   - `aq_rls_permissions` tenía restricciones `CHECK (cardinality(...) > 0)` que impedían registrar una tabla con cero permisos. En `0030_agent_ledger` se relajó esa restricción para admitir arreglos vacíos y se actualizó `aq_grant_rls()` para que, en cada arranque (`prepare_rls`), `agent_ledger_heads` conserve `ARRAY[]::text[]` tanto para `aquality_rls` como para `aquality_system`.
   - Para que el verificador en modo sistema (`aquality_system`) pueda comparar las filas contra las cabezas sin dar `SELECT` directo sobre `agent_ledger_heads`, se creó la función `SECURITY DEFINER` `aq_agent_ledger_heads()` otorgada exclusivamente a `aquality_system`.
   - En `downgrade()` se restaura `aq_grant_rls()` exactamente como la dejó `0025a_app_role` y se restablecen los `CHECK` originales de `aq_rls_permissions`.
2. **Nombre de posición secuencial (`chain_position`):**
   - Se reutilizó `chain_position`, `previous_fingerprint` y `row_fingerprint` (el mismo patrón de `0022_chained_access_log`) para mantener coherencia en todo el esquema.
3. **Acceso a sesiones respetando F10b (`src/api/core/tool_session.py`):**
   - `tests/test_f10b_data_layer.py` exige que `SessionLocal` solo viva en `src/api/core/database.py` y que ningún módulo bajo `src/api/services/` importe `api.core.database`.
   - Se creó `organization_session(...)` en `src/api/core/tool_session.py` (sobre `task_session()` + `rls.context(...)`) para que tanto `agent_ledger.record_event` (conexión independiente confirmada al instante y falla cerrada) como las 12 herramientas cumplan F10b sin debilitar ninguna prueba.
4. **Límite de integridad del encadenado (`G-REG-09`):**
   - Queda documentado en `agent_ledger.py`, `verify_agent_ledger.py` y la sección 15 de `GUIA_ACTUALIZACION.md`: sin un ancla externa guardada fuera del servidor de PostgreSQL (por ejemplo en almacenamiento inmutable con Object Lock o respaldo externo), un superusuario podría reescribir toda la cadena desde la posición 1 y recalcular las huellas sin que la verificación local lo note. `verify_agent_ledger.py` ya incluye `--save-anchor` y `--anchor` para cerrarlo; la exportación diaria automática queda para una fase posterior.
5. **Protección de datos personales (3 capas, español e inglés):**
   - Cubre suscriptores, personal y firmantes. `verify_signature` solo devuelve validez, estado, fechas, versión de reglas y `signer_profession` (sin nombre ni matrícula). `import_report` omite `file_name`. Ninguna herramienta devuelve coordenadas.
6. **Balance IPUF y telemetría de prueba:**
   - `compute_ipuf_balance` solo lee balances vigentes de `ipuf_balances`, nunca devuelve IANC del modelo y mantiene `ipuf = null` con «IPUF: fórmula pendiente de confirmar contra el texto oficial».
   - `telemetry_series` detecta filas sembradas (`samples = -1` en `telemetry_averages`), marca `contains_seeded_telemetry = true`, clasifica la procedencia como `"estimado"` (nunca `"medido"`) y lo aclara en `provenance.note`.

## 2. Defectos encontrados y corregidos durante la verificación

1. **`DomainError.status` vs. `status_code`:** `api.core.errors.DomainError` expone el código HTTP en `.status` (no `.status_code`). La prueba de aislamiento A/B detectó que `import_report` devolvía `execution_error` en lugar de `not_found`; se corrigió en los 4 adaptadores que capturan `DomainError` (`audit_project`, `import_report`, `suggest_field_visits`, `compute_ipuf_balance`).
2. **Columnas reales en `telemetry_averages` y `audit_projects`:** las pruebas contra PostgreSQL 18 real detectaron que las columnas son `sensor_type` (no `type`) en `telemetry_averages` y `target_network_id` (no `network_id`) en `audit_projects`; se corrigieron ambos módulos (`telemetry_series.py`, `audit_project.py`).
3. **Arquitectura F10b (`test_f10b_data_layer.py`):** al correr la suite existente fallaron `test_sessionlocal_only_in_the_database_module` y `test_services_receive_the_session`; se resolvió introduciendo `src/api/core/tool_session.py` sin tocar las pruebas de F10b.
4. **Pruebas existentes que enumeran tablas/revisiones:**
   - `tests/test_e0c2_app_role.py`: añadidas `agent_ledger`, `agent_ledger_heads`, `agent_ledger_chain()` y `aq_agent_ledger_heads()`.
   - `tests/test_f13_organizations.py`: excluida `agent_ledger_heads` (cerrada intencionalmente para `aquality_system`) en `_fingerprint_b`, manteniendo `agent_ledger` verificada.
   - `tests/test_e0a_revisions.py`: añadida `0030_agent_ledger` al encabezado de la lista de revisiones (`revisions[:11]`).

## 3. Resultados medidos en entorno local (PostgreSQL 18 + PostGIS 3.6, Valkey 9.0.8, Celery, SeaweedFS, Azurite)

- **Calidad estática:**
  - `ruff check .`: 0 errores.
  - `ruff format --check .`: 437 archivos formateados.
  - `mypy`: `Success: no issues found in 228 source files`.
  - `python scripts/guardrails.py`: 0 errores.
- **Pruebas nuevas E2a:**
  - `tests/test_e2_tool_contracts.py`, `tests/test_e2_no_personal_data.py`, `tests/test_e2_agent_ledger.py`: **74 passed, 0 failed, 0 skipped**.
  - Incluye simulación real sobre **Net3** (bombas y tanques) vía worker Celery, idempotencia de `analyze_shutdown`, aislamiento A/B en las 12 herramientas, bloqueo en tiempo de ejecución de PII sembrada en textos libres, concurrencia (4 hilos × 12 filas × 2 organizaciones), inmutabilidad como aplicación y dueño, detección de alteración/borrado/hueco/ancla externa y falla cerrada.
- **Pruebas de arquitectura, migraciones, roles, RLS y glosarios:**
  - `tests/test_f10b_data_layer.py` + E2a: **106 passed, 0 failed**.
  - `tests/test_e0c2_app_role.py`, `tests/test_0020b_english_schema.py`, `tests/test_e1_migrations.py`, `tests/test_f13_organizations.py`, `tests/test_english_code_standard.py`, `tests/test_schema_glossary.py`: **242 passed, 0 failed** (tras ajustar `_fingerprint_b` para `agent_ledger_heads`).
  - Bloques `f01`–`f11` y `f24`–`week2`: **438 passed** (tras F10b) + **674 passed, 1 skipped** (`f24`–`week2`).
  - `scripts.verify_agent_ledger`: `OK: cadena íntegra (1 organizaciones, 85 filas).` (código 0).
- **Migración ida y vuelta y comparación de esquemas:**
  - `alembic downgrade 0029_ipuf_balance` con datos en `ipuf_balances` y vuelta a `head`: datos previos idénticos, tablas `0030` eliminadas y recreadas limpiamente.
  - `alembic downgrade 0014_gestion_usuarios` → `alembic upgrade head` + `prepare_rls`: `DOWNGRADE_0014_ROUNDTRIP_OK`.
  - `python -m scripts.compare_schemas --url-admin ...`: `✓ upgrade head es idéntico a la cadena legada estampada y actualizada`.
- **Integridad de modelos activos (`epanet/modelos/*/red_activa.inp`):**
  - Los 5 archivos `red_activa.inp` conservaron exactamente el mismo SHA-256 antes y después de todas las pruebas (`sha256sum -c`: 5/5 `OK`).

## 4. Correcciones de la revisión del PR #42

La revisión llamó a las herramientas con datos que produce el propio Aquality y encontró estos defectos. Cada uno tiene su prueba en `tests/test_e2_tools_real_data.py`:

| Defecto | Corrección |
| --- | --- |
| Un usuario limitado a unas redes (`user_networks`) leía las demás redes de su organización por las herramientas | `organization_session` conserva el usuario o la cuenta de servicio del contexto; las tareas lanzadas también lo llevan |
| El resumen de `analyze_shutdown` leía claves que la tarea no guarda: nodos sin nombre, presiones y caídas vacías | `task_status` lee el resultado real, con la presión mínima aplicada y los nodos que más empeoran |
| Tras cambiar el modelo, los umbrales o los niveles de confianza se reutilizaba el resultado anterior | La clave de las tareas incluye versión y huella del modelo, motor, umbrales y niveles de confianza |
| `task_status` y `audit_project` anunciaban el modelo actual de la red, y `audit_project` las reglas actuales si faltaba el documento | Se informa el modelo que se usó (la tarea de cierre guarda ahora `modelo_sha256`); si no se conoce, queda vacío |
| `import_report` no mostraba avisos ni sistema de coordenadas | Lee `diagnosis`, `unsupported` y `coordinates` del informe real |
| Una de cada 130 huellas SHA-256, aproximadamente, parecía un celular y bloqueaba la salida | Las huellas y los identificadores de tarea se excluyen del filtro |
| No se detectaban cédulas ni NIT con puntos o con «No.» | Se amplió la expresión |
| Los errores inesperados devolvían SQL y parámetros, y algunos tipos de error quedaban registrados como éxito | Mensaje genérico con el número de ejecución; todo error queda en `agent_ledger` |
| Una red sin registros se rotulaba `medido` o `importado` | Nueva clasificación `sin_datos` en la procedencia |
| El verificador daba una falsa alteración con decimales como `1e-07` | Se escriben sin exponente, igual que PostgreSQL |

## 5. Lo que NO se probó en local (delegado al CI de GitHub Actions)

- **Corrida única ininterrumpida de toda la suite en un solo comando (`pytest tests/`):** en la VM local el comando único llegó al 78 % al cumplirse el límite de 600 s por comando (principalmente por `test_f25_corpus.py` con 28 redes); todos los bloques se probaron por separado en local y la corrida única completa (con matriz Valkey y Redis) se verifica en el CI del PR.
- **`gitleaks` y hooks de `pre-commit`:** no está instalado el binario `gitleaks` en la VM; lo ejecutan los jobs `Calidad (pre-commit)` y `security-scan` del CI.
- **Tamaño de la imagen `api` y pruebas de frontend/Playwright E2E:** no se añadieron librerías ni se tocó `frontend/aquality-web/`; el tamaño exacto de la imagen `api` y los jobs de frontend/E2E se confirman en el CI del PR.
- **Exportación diaria automática del ancla externa:** fuera de alcance en E2a (solo documentada).
