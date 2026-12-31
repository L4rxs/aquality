# 0022 — Servidor MCP interno montado en la API (`/mcp/`)

**Estado.** Aceptada (HorizonF18, `E2b`). *(El número `0021` está reservado en `PLAN_MAESTRO.md` para `E3p`, arquitectura de modelo y privacidad.)*

## Contexto

La fase `E2a` dejó registradas 12 herramientas deterministas de solo lectura en `api.services.tools.registry` y la bitácora inmutable y encadenada `agent_ledger`. Para que el banco de evaluación (`E2c`) y el futuro orquestador (`E3a`) puedan invocarlas por el protocolo estándar **Model Context Protocol (MCP, especificación `2026-07-28`)** sin abrir nuevos conductos ni debilitar el aislamiento multiempresa (RLS), debemos elegir cómo desplegar, autenticar, aislar y limitar el servidor MCP.

## Decisión

1. **Montaje dentro de la API FastAPI (`/mcp/`), no proceso aparte.**
   - Se construye un `MCPServer` (`mcp==2.3.0`) en modo **Streamable HTTP sin estado y con respuestas JSON** (`stateless_http=True`, `json_response=True`) y se monta en `/mcp` dentro de `src/api/main.py` cuando `MCP_ENABLED=true`.
   - `McpMountApp` arranca `session_manager.run()` dentro del `lifespan` de la aplicación principal (Starlette no ejecuta el `lifespan` de aplicaciones montadas) y permite reinicializar el gestor en pruebas que abren varios ciclos `TestClient(app)`.
   - Reutiliza el mismo motor SQLAlchemy Core (`psycopg 3`), el mismo pool de conexiones, las reglas de RLS y el registro estructurado (`structlog`).
   - **No se publica fuera de la red interna:** `Caddyfile` solo reenvía `/api/*`, `/health`, `/docs`, `/redoc`, `/openapi.json` y `/tiles/*` a la API; `/mcp/` nunca sale por Caddy. Además `TransportSecuritySettings` rechaza cabeceras `Host` no declaradas en `MCP_ALLOWED_HOSTS` con HTTP `421`.

2. **Fuente única de verdad (`registry.invoke`).**
   - El servidor MCP se genera automáticamente desde `api.services.tools.registry` sin duplicar esquemas ni lógica.
   - `tools/list` publica los mismos `inputSchema` y `outputSchema` que `registry`, más `_meta` (`aquality/version`, `aquality/level`, `aquality/scope`, `aquality/mode`, `aquality/requires_approval`) y `annotations` de solo lectura.
   - Un middleware del SDK intercepta herramientas desconocidas, argumentos extra (que el SDK ignoraría en silencio) y entradas inválidas para que siempre pasen por `registry.invoke(...)` o queden registradas en `agent_ledger` como `event_type='error'`. De una herramienta desconocida solo se guarda la huella del nombre pedido, porque el registro es inmutable y el texto lo escribe el cliente.

3. **Autenticación con cuentas de servicio (`aqs_…`) conservando bloqueo por IP y bitácora de accesos.**
   - `TokenVerifier.verify_token(token)` del SDK solo recibe la cadena del token, sin el objeto `Request` ni la IP del cliente.
   - Para reutilizar `api.core.service_accounts.authenticate(...)` sin perder el bloqueo por 20 fallos por IP en 15 minutos ni el registro en `access_logs`, el envoltorio ASGI `McpGuardMiddleware` fija `Request(scope)` en un `ContextVar` por petición y traduce las excepciones HTTP (`403`, `429` con `Retry-After`, `503`) emitidas en el hilo trabajador.
   - Las sesiones de usuario (cookie o JWT normal) siempre reciben `401`.
   - `herramientas:leer` es obligatorio para entrar (`403` si falta); `herramientas:calcular` se valida por herramienta en `registry.invoke(...)` (`isError` + evento en `agent_ledger`).
   - La organización proviene únicamente de la cuenta de servicio, nunca de argumentos ni cabeceras.

4. **Aislamiento RLS en hilo trabajador, tasa en Valkey y control de tiempo agotado.**
   - Cada llamada corre en un hilo (`anyio.to_thread.run_sync`) donde `registry.invoke(...)` fija `rls.context(rls.for_organization(org_id, service_account_id=...))` dentro del propio hilo. Ninguna herramienta síncrona ejecuta WNTR/EPANET en la API; los cálculos hidráulicos se encolan en Celery.
   - El límite de tasa por cuenta (`MCP_CALLS_PER_MINUTE`, 60/min) usa un contador atómico Lua en Valkey (`aq:mcp:rate:<id>`), compatible con `uvicorn --workers 2`. Si Valkey no responde, falla cerrado con `503`.
   - El cuerpo de petición está limitado a `256 KiB` (`413`) y solo se admite `POST` (`405` en lo demás).
   - **Tiempo agotado (`MCP_SYNC_TIMEOUT_S`, 30 s):** al vencer `anyio.fail_after`, se activa una bandera `threading.Event` (`aborted`), se registra de inmediato un evento `error` (`error_code='timeout'`, `client_notified_error=true`) en `agent_ledger` y se devuelve `isError` al cliente. Si el hilo abandonado termina después, `registry.invoke(...)` detecta `aborted.is_set()` y registra `error_code='timeout_late_completion'` (`is_error=true`, `completed_after_timeout=true`) en vez de un falso éxito.
   - **Falla cerrada en bitácora:** si `agent_ledger.record_event` falla (`AgentLedgerWriteError`), nunca se entrega el resultado al cliente.

5. **Peso de la imagen `api` bajo 1 GB sin comprimir.**
   - Agregar `mcp==2.3.0` suma dependencias transitivas; para mantener el límite de `< 1 000 000 000` bytes en CI sin subirlo, `Dockerfile.prod` retira de `botocore/data/` los descriptores de servicios AWS que el producto no usa, conservando `s3` (único servicio usado en `src/api/services/storage/s3.py`) y `sts` (roles IAM en AWS).

## Alternativas descartadas

- **Proceso/contenedor separado para MCP:** duplica el pool de conexiones a PostgreSQL y la configuración operativa sin necesidad en E2. Solo se reconsideraría si mediciones futuras muestran contención de CPU sobre la API HTTP.
- **Transporte `stdio`:** incompatible con llamadas desde workers Celery (`EVA`/`ORQ`) y con autenticación por cabecera `Authorization: Bearer`.
- **Contador de tasa en memoria:** no coordina entre los 2 procesos `uvicorn` de producción.

## Consecuencias

- Un solo punto de mantenimiento para herramientas HTTP y MCP (`registry`).
- Si en el futuro un operador pide acceso MCP externo, requerirá su propio análisis de conducto IEC 62443 y una nueva decisión; en E2 el servidor es estrictamente interno.
- La API de middleware del SDK `mcp` 2.x es provisional; por eso la versión queda fijada en `mcp==2.3.0` en los archivos `.lock` y protegida por pruebas en `tests/test_e2_mcp.py`.
