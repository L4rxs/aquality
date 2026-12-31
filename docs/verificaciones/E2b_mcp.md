# Verificación E2b — Servidor MCP interno (`/mcp/`), contratos de 15 endpoints y pantalla `/tools`

- **Rama:** `HorizonF18` → `Horizon`
- **Migración:** Ninguna (`0030_agent_ledger` ya creada en E2a).
- **ADR:** `docs/adr/0022-servidor-mcp-interno.md` (el número `0021` está reservado para `E3p` en `PLAN_MAESTRO.md`).
- **Alcance:**
  - Dependencia `mcp==2.3.0` (rango `mcp>=2.3.0,<2.3.1` en `requirements-core.txt`, bloqueos regenerados sin mover versiones existentes y `THIRD_PARTY_NOTICES.md` actualizado).
  - Adelgazamiento de la imagen Docker `api` en `Dockerfile.prod` sin subir el límite de 1.000.000.000 bytes.
  - Servidor MCP interno (`src/api/mcp/`: `server.py`, `auth.py`, `rate_limit.py`) sobre `MCPServer` (Streamable HTTP sin estado, respuestas JSON) montado en `/mcp` en `src/api/main.py` cuando `MCP_ENABLED=true`.
  - Endpoints HTTP nuevos: `GET /api/v1/tools`, `GET /api/v1/tools/{name}`, `GET /api/v1/agent-ledger` y `POST /api/v1/agent-ledger/verify`.
  - `response_model` exacto en los 15 endpoints vinculados a herramientas (`src/api/schemas/tool_endpoint_contracts.py`).
  - Pantalla `/tools` en `frontend/aquality-web/` (`ToolsPanel.tsx`, `useTools.ts`, enlace en `modules.ts` con icono, pruebas Vitest y E2E Playwright).
- **Fuera de alcance:** banco de evaluación (`E2c`), modelos de IA, orquestador, cola `agentes`, clientes MCP externos, herramientas con escritura y migraciones de base de datos.

## 1. Decisiones técnicas tomadas y su motivo

1. **Autenticación MCP con `TokenVerifier` sin perder bloqueo por IP ni bitácora (`src/api/mcp/auth.py`):**
   - `TokenVerifier.verify_token(token)` del SDK `mcp==2.3.0` solo recibe el texto del token, sin `Request` ni IP.
   - `McpGuardMiddleware` guarda el objeto `Request` en un `ContextVar` por petición antes de delegar al servidor MCP. `AqualityTokenVerifier` lo lee y ejecuta `service_accounts.authenticate(...)` dentro de `anyio.to_thread.run_sync(...)` (para no bloquear el bucle de eventos con PostgreSQL o Valkey), conservando intactos el bloqueo por IP (`aq:svc:fallos:*`) y el registro de rechazos en `access_logs`.
   - Como `MCPServer.streamable_http_app` envuelve sus rutas con `ServerErrorMiddleware` interno, lanzar `HTTPException(403/429/503)` dentro de `verify_token` se convertía en HTTP 500. Para devolver los códigos exactos (403 sin `herramientas:leer`, 429 con `Retry-After`, 503 si Valkey falla), `verify_token` deposita el `HTTPException` en un `ContextVar` (`_pending_error`) y retorna `None`; `McpGuardMiddleware` intercepta la respuesta 401 de `RequireAuthMiddleware` en el callback ASGI `send` y la sustituye por la respuesta exacta con sus cabeceras.
2. **Ciclo de vida reutilizable de `StreamableHTTPSessionManager` (`McpMountApp` en `src/api/mcp/server.py`):**
   - `StreamableHTTPSessionManager.run()` en `mcp==2.3.0` solo puede invocarse una vez por instancia. `McpMountApp` arranca el gestor dentro del `lifespan` principal de `src/api/main.py` y reconstruye la aplicación interna si el `lifespan` vuelve a abrirse (por ejemplo, entre pruebas de integración con `TestClient`), manteniendo una sola instancia en producción.
3. **Tiempo agotado síncrono (30 s) con constancia honesta en `agent_ledger`:**
   - Si una herramienta síncrona supera `MCP_SYNC_TIMEOUT_S`, el servidor MCP cancela la espera del cliente, registra de inmediato un evento de error (`timeout`) en `agent_ledger` y activa un `threading.Event` (`aborted`) pasado a `ToolRegistry.invoke(...)`.
   - Si el hilo de fondo termina más tarde, `ToolRegistry.invoke` consulta `aborted.is_set()` antes de escribir en el registro: en vez de registrar un «éxito» falso, registra un evento de error con `error_code="timeout_late_completion"` y `completed_after_timeout=True`.
4. **Rechazo de argumentos desconocidos y herramienta desconocida:**
   - El SDK `mcp` puede ignorar claves extra antes de llamar al manejador. El manejador MCP recibe los argumentos crudos y los pasa íntegros a `registry.invoke(...)` para que Pydantic (`extra="forbid"`) los rechace y deje evento en `agent_ledger`.
   - Para herramientas inexistentes, el servidor registra un evento de error (`unknown_tool`) en `agent_ledger` y responde `isError=True` en español antes de retornar. El nombre pedido **no** se guarda (podría traer datos personales y el registro es inmutable): queda `desconocida` y su huella SHA-256 en `detail.requested_name_sha256`.
   - Si falla la escritura en `agent_ledger` (`AgentLedgerWriteError`), el resultado nunca se entrega al cliente (falla cerrada).
5. **Límite de tasa en Valkey (fail-closed 503):**
   - Contador de ventana fija de 60 s por `service_account_id` (`aq:mcp:rate:<id>:<minuto>`) en Valkey para consistencia entre procesos (producción corre dos trabajadores de `api`). Si Valkey no responde, la petición se rechaza con HTTP 503.
6. **Cumplimiento de arquitectura F10b en `POST /api/v1/agent-ledger/verify`:**
   - Se añadió `ledger_system_session()` en `src/api/core/tool_session.py` para que `src/api/services/tools_catalog.py` verifique la cadena con `agent_ledger.verify(db, organization_id=org_id)` sin importar `api.core.database` y filtrando siempre por la organización del administrador autenticado.
7. **Preservación exacta del JSON en los 15 endpoints (`response_model`):**
   - Se capturaron las respuestas reales antes de tipar y se compararon después. En `SimulationResultRowOut` se añadió `@field_serializer("timestamp")` para conservar el sufijo `+00:00` en vez de `Z`, manteniendo igualdad campo a campo y tipo a tipo.
   - Se actualizaron `docs/arquitectura/GLOSARIO_ESQUEMA_INGLES.md` (grupos de ruta `tools` y `agent-ledger`) y `src/api/routers/audit.py` (329 líneas ≤ 330 de F10a).

8. **Correcciones de la revisión del PR:**
   - `GET /api/v1/tasks/{task_id}` devolvía 500 con el contrato tipado si la tarea había terminado en excepción; vuelve a responder 200 con el motivo.
   - `/mcp/` solo admite `POST` (405 en lo demás): un `GET` autenticado dejaba abierto un flujo que nunca enviaba nada.
   - `tools/list` publica el esquema de entrada del registro tal cual, con `additionalProperties: false`; el SDK lo perdía al derivarlo de la firma.
   - Un cliente que se conecta para una sola llamada gasta 3 peticiones del límite por minuto (inicio, aviso y llamada): conviene reutilizar la sesión.

## 2. Tamaño de la imagen Docker `api` (antes y después)

- **Límite del CI:** `< 1.000.000.000` bytes sin comprimir (no se modificó el límite).
- **Antes de E2b (`aquality-api-before`):** `971.091.968` bytes (~971,1 MB).
- **Qué se quitó (`Dockerfile.prod`):** descriptores JSON de servicios de AWS no usados en `botocore/data/*`, conservando únicamente `s3` y `sts` (necesario para roles IAM de AWS).
- **Demostración de que lo quitado no se usa:** búsqueda exhaustiva con `rg "boto3|botocore" src/ scripts/` confirma que `boto3` solo se usa en `src/api/services/storage/s3.py` con `boto3.client("s3", ...)`. Además, `Dockerfile.prod` valida en tiempo de construcción que `boto3.client('s3', ...)` y `MCPServer` cargan correctamente.
- **Después de E2b con `mcp==2.3.0` (`aquality-api-after`):** `952.508.416` bytes (~952,5 MB) — **18,6 MB menos que antes** y **47,5 MB por debajo del límite de 1 GB**.

## 3. Resultados medidos en entorno local

- **Calidad estática y reglas:**
  - `ruff check .`: 0 errores.
  - `ruff format --check .`: 451 archivos con formato correcto.
  - `mypy`: 0 errores en 236 archivos fuente.
  - `python scripts/guardrails.py`: 0 errores.
  - `make compose-config`: ambos archivos (`docker-compose.yml` y `docker-compose.prod.yml`) válidos.
  - `git diff epanet/modelos/`: sin cambios en ningún `red_activa.inp`.
- **Pruebas backend (PostgreSQL 18 + PostGIS 3.6, Valkey 9.0.8, Celery real):**
  - `tests/test_e2_mcp.py`: **8 passed** (401/403/413/421/429/503, bloqueo por IP y `access_logs`, `tools/list` e `isError` registrados, tiempo agotado y finalización tardía, falla cerrada del registro, Caddy + `MCP_ENABLED=false`, endpoints HTTP de herramientas/registro, idempotencia de `analyze_shutdown` + `task_status` con Celery real).
  - `tests/test_e2_tools_rls.py`: **2 passed** (aislamiento A/B secuencial y concurrente mezclado en las 12 herramientas vía MCP).
  - `tests/test_e2_openapi_contracts.py`: **3 passed** (15 endpoints con `response_model` tipado en OpenAPI y verificación en tiempo de ejecución sin pérdida ni cambio de campos).
  - Regresión combinada (`test_e2_*`, `test_f10a_services`, `test_schema_glossary`, `test_f10b_data_layer`, `test_f13_organizations`, `test_f26_platform`): **289 passed, 0 failed**.
  - `python -m scripts.verify_agent_ledger`: `OK: cadena íntegra`.
- **Pruebas frontend (`frontend/aquality-web/`):**
  - `npm run lint`: 0 errores.
  - `npm run test` (Vitest): **52 archivos, 233 passed** (incluye `ToolsPanel.test.tsx`, `ModuleLauncher.test.tsx` y `englishIdentifiers.test.ts`).
  - `npm run build`: **27 rutas compiladas sin errores** (incluye `/tools`).

## 4. Lo que no se probó en local y queda al CI

- **Suite Playwright E2E completa (`frontend/aquality-web/e2e/tools.spec.ts` y `accessibility.spec.ts` con `/tools`):** requiere la pila Compose completa levantada con `E2E_USER` / `E2E_PASSWORD` y contenedor Playwright; se valida en el job E2E del CI.
- **Suite backend completa con almacenes S3/Azure (`SeaweedFS` + `Azurite`), corpus F25 completo y matriz Redis + Valkey:** se ejecuta en el workflow `ci.yml` de GitHub Actions.
