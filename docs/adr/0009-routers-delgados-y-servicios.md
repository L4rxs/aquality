# 0009 — Routers delgados y lógica de negocio en `services/`

**Contexto.** En la revisión de F10a cinco routers mezclaban HTTP con reglas de negocio y
SQL (`scenarios.py` 902 líneas, `calibration.py` 793, `scada_control.py` 651, `red.py` 521,
`auth.py` 516) y otros cuatro pasaban de 300 líneas (`visitas`, `auditoria`, `overview`,
`alertas`). Así las reglas no se podían probar sin HTTP ni reutilizar desde las tareas.

**Decisión.**
- `src/api/routers/` solo reciben, validan (FastAPI/Pydantic) y responden; ninguno pasa
  de unas 300 líneas ni ejecuta SQL. Las cookies, las cabeceras y la forma de la respuesta
  se quedan en el router.
- La lógica vive en `src/api/services/` (`escenarios`, `calibracion`, `telecontrol`,
  `red_hidraulica`, `autenticacion`, `alertas`, `panel_general`, `visitas_flujo`,
  `auditoria/proyectos`), con SQLAlchemy Core `text()`, tipos estrictos en mypy y tests
  propios (`tests/test_f10a_servicios.py`). Los esquemas Pydantic pasan a `src/api/schemas/`.
- Los servicios no importan FastAPI. Una regla incumplida lanza
  `api.core.errores.ErrorDeDominio(status, detalle, headers=…, **extra)`, y
  `api.core.problemas` la responde en RFC 9457 igual que el `HTTPException` de antes
  (mismo código, `detail`, `error_code` y demás extensiones, mismas cabeceras).
  `visitas.PlanError` es un `ErrorDeDominio`.
- Los routers anotan su tipo de retorno con `response_model=None` explícito cuando
  devuelven un `dict`, para que FastAPI siga serializando igual que antes.

**Consecuencias.** Sin cambios de contrato: se comprobó llamando 89 endpoints y casos de
error con el código anterior y el nuevo sobre la misma base. Cada fase que toque un router
deja su lógica en el servicio correspondiente (regla del *boy scout*, sección 1.5).
La sesión de base de datos y los `SessionLocal()` manuales se unificaron en F10b ([ADR 0010](0010-capa-de-datos-psycopg3.md)).
