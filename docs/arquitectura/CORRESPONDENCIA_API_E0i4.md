# Correspondencia de la API: español → inglés (E0i4)

Qué nombre tenía cada ruta, parámetro, clave JSON, encabezado, mensaje y tesela antes de `E0i4`, y cuál tiene ahora. Sale de comparar el `openapi.json` de `Horizon` antes de la fase con el actual, y de las respuestas reales grabadas en la batería de pruebas. Decisión: [ADR 0018](../adr/0018-codigo-y-esquema-en-ingles.md); términos sueltos: [GLOSARIO_CODIGO_INGLES.md](GLOSARIO_CODIGO_INGLES.md).

## Lo que no cambia

- **Dirección impresa en los documentos firmados:** `/api/v1/auditoria/verificar/{huella}` sigue funcionando siempre y responde con sus claves de antes. Los documentos nuevos imprimen esa misma dirección. `/api/v1/audits/verify/{fingerprint}` es la versión en inglés.
- **Enlaces de visita entregados:** `/visita#t=…` redirige a `/visit` y conserva lo que va después de `#`.
- **Valores:** estados, roles, tipos, códigos de reglas, nombres de escenarios, niveles de confianza (`simulado`, `validado_campo`) y tipos de sensor (`presion`, `caudal`, `cloro`), también cuando son la clave de un conteo.
- **JSON guardado en la base:** conserva sus claves en español. `src/api/core/stored_json.py` es el único lugar que las traduce, al responder.
- **Archivos del usuario:** los encabezados de los CSV y del *data logger* siguen en español.
- Variables de entorno, servicios de Compose, nombres de los `.sh`, opciones de comandos, claves de Redis, prefijos del almacén y manifiesto del respaldo.

## Rutas

| Antes | Ahora | Métodos |
| --- | --- | --- |
| `/api/v1/alertas/` | `/api/v1/alerts/` | GET, POST |
| `/api/v1/alertas/{alerta_id}` | `/api/v1/alerts/{alert_id}` | GET |
| `/api/v1/alertas/{alerta_id}/atender` | `/api/v1/alerts/{alert_id}/acknowledge` | PATCH |
| `/api/v1/auditoria/diagnostico` | `/api/v1/audits/diagnosis` | POST |
| `/api/v1/auditoria/proyectos` | `/api/v1/audits/projects` | GET, POST |
| `/api/v1/auditoria/proyectos/{pid}` | `/api/v1/audits/projects/{pid}` | GET |
| `/api/v1/auditoria/proyectos/{pid}/auditorias/{run_id}` | `/api/v1/audits/projects/{pid}/runs/{run_id}` | GET |
| `/api/v1/auditoria/proyectos/{pid}/auditorias/{run_id}/excepcion` | `/api/v1/audits/projects/{pid}/runs/{run_id}/exception` | POST |
| `/api/v1/auditoria/proyectos/{pid}/dictamen.pdf` | `/api/v1/audits/projects/{pid}/opinion.pdf` | GET |
| `/api/v1/auditoria/proyectos/{pid}/ejecutar` | `/api/v1/audits/projects/{pid}/execute` | POST |
| `/api/v1/auditoria/proyectos/{pid}/empalmes` | `/api/v1/audits/projects/{pid}/connections` | PUT |
| `/api/v1/auditoria/reglas` | `/api/v1/audits/rules` | GET |
| `/api/v1/auditoria/reglas/{codigo}` | `/api/v1/audits/rules/{code}` | PUT |
| `/api/v1/auditoria/verificar/{huella}` | `/api/v1/audits/verify/{fingerprint}` | GET |
| `/api/v1/auth/accesos` | `/api/v1/auth/access-logs` | GET |
| `/api/v1/auth/bloqueos` | `/api/v1/auth/lockouts` | GET |
| `/api/v1/auth/bloqueos/desbloquear` | `/api/v1/auth/lockouts/unlock` | POST |
| `/api/v1/auth/cambiar-password` | `/api/v1/auth/change-password` | POST |
| `/api/v1/auth/login` | sin cambio | POST |
| `/api/v1/auth/logout` | sin cambio | POST |
| `/api/v1/auth/me` | sin cambio | GET |
| `/api/v1/auth/refresh` | sin cambio | POST |
| `/api/v1/auth/sesion` | `/api/v1/auth/session` | GET |
| `/api/v1/auth/teselas` | `/api/v1/auth/tiles` | GET |
| `/api/v1/balance/ianc` | `/api/v1/water-balance/nrw` | GET |
| `/api/v1/calibracion/historial` | `/api/v1/calibrations/history` | GET |
| `/api/v1/calibracion/historial/{calibracion_id}` | `/api/v1/calibrations/history/{calibration_id}` | GET |
| `/api/v1/calibracion/upload` | `/api/v1/calibrations/upload` | POST |
| `/api/v1/calibracion/versiones` | `/api/v1/calibrations/versions` | GET |
| `/api/v1/calibracion/{calibracion_id}/aprobar` | `/api/v1/calibrations/{calibration_id}/approve` | POST |
| `/api/v1/calidad/cloro` | `/api/v1/quality/chlorine` | GET |
| `/api/v1/campo/mediciones` | `/api/v1/field-measurements` | GET |
| `/api/v1/campo/mediciones/datalogger` | `/api/v1/field-measurements/datalogger` | POST |
| `/api/v1/campo/mediciones/puntual` | `/api/v1/field-measurements/spot` | POST |
| `/api/v1/campo/metricas` | `/api/v1/field-measurements/metrics` | GET |
| `/api/v1/contingency` | sin cambio | POST |
| `/api/v1/contingency/elements` | sin cambio | GET |
| `/api/v1/escenarios/` | `/api/v1/scenarios/` | GET, POST |
| `/api/v1/escenarios/cierre` | `/api/v1/scenarios/shutdown` | POST |
| `/api/v1/escenarios/cierre/tuberias` | `/api/v1/scenarios/shutdown/pipes` | GET |
| `/api/v1/escenarios/{escenario_id}` | `/api/v1/scenarios/{scenario_id}` | DELETE, GET |
| `/api/v1/escenarios/{escenario_id}/simular` | `/api/v1/scenarios/{scenario_id}/simulate` | POST |
| `/api/v1/firmas` | `/api/v1/signatures` | GET |
| `/api/v1/firmas/reglas/aval` | `/api/v1/signatures/rules/endorsement` | GET, POST |
| `/api/v1/firmas/reglas/aval/{aval_id}/revocar` | `/api/v1/signatures/rules/endorsement/{endorsement_id}/revoke` | POST |
| `/api/v1/firmas/{doc_id}` | `/api/v1/signatures/{doc_id}` | GET, PATCH |
| `/api/v1/firmas/{doc_id}/anular` | `/api/v1/signatures/{doc_id}/void` | POST |
| `/api/v1/firmas/{doc_id}/firmar` | `/api/v1/signatures/{doc_id}/sign` | POST |
| `/api/v1/firmas/{doc_id}/pdf` | `/api/v1/signatures/{doc_id}/pdf` | GET |
| `/api/v1/flow-zones` | sin cambio | GET, POST |
| `/api/v1/flow-zones/map` | sin cambio | GET |
| `/api/v1/flow-zones/meters` | sin cambio | GET |
| `/api/v1/flow-zones/{zone_id}` | sin cambio | DELETE |
| `/api/v1/flow-zones/{zone_id}/tolerance` | sin cambio | PUT |
| `/api/v1/ia/estado` | `/api/v1/ai/status` | GET |
| `/api/v1/kpis/prediccion_demanda` | `/api/v1/kpis/demand-forecast` | GET |
| `/api/v1/modules/attention` | sin cambio | GET |
| `/api/v1/overview/dashboard` | sin cambio | GET |
| `/api/v1/overview/series` | sin cambio | GET |
| `/api/v1/overview/timeline` | sin cambio | GET |
| `/api/v1/perfil-profesional` | `/api/v1/professional-profile` | GET, PUT |
| `/api/v1/perfil-profesional/todos` | `/api/v1/professional-profile/all` | GET |
| `/api/v1/perfil-profesional/{perfil_id}/activacion` | `/api/v1/professional-profile/{profile_id}/activation` | POST |
| `/api/v1/perfil-profesional/{perfil_id}/certificado` | `/api/v1/professional-profile/{profile_id}/certificate` | GET |
| `/api/v1/perfil-profesional/{perfil_id}/firma` | `/api/v1/professional-profile/{profile_id}/signature` | GET |
| `/api/v1/perfil-profesional/{perfil_id}/validacion` | `/api/v1/professional-profile/{profile_id}/validation` | POST |
| `/api/v1/red/confianza/recalcular` | `/api/v1/network-elements/confidence/recompute` | POST |
| `/api/v1/red/confianza/resumen` | `/api/v1/network-elements/confidence/summary` | GET |
| `/api/v1/red/estadisticas` | `/api/v1/network-elements/statistics` | GET |
| `/api/v1/red/estado-presion` | `/api/v1/network-elements/pressure-status` | GET |
| `/api/v1/red/nodos` | `/api/v1/network-elements/nodes` | GET |
| `/api/v1/red/nodos/{nodo_id}` | `/api/v1/network-elements/nodes/{node_id}` | GET |
| `/api/v1/red/nodos/{nodo_id}/serie` | `/api/v1/network-elements/nodes/{node_id}/series` | GET |
| `/api/v1/red/tuberias` | `/api/v1/network-elements/pipes` | GET |
| `/api/v1/red/umbrales-presion` | `/api/v1/network-elements/pressure-thresholds` | GET |
| `/api/v1/red/{red_id}/export-inp` | `/api/v1/network-elements/{network_id}/export-inp` | GET |
| `/api/v1/redes/` | `/api/v1/networks/` | GET, POST |
| `/api/v1/redes/existentes` | `/api/v1/networks/existing` | GET |
| `/api/v1/redes/importaciones` | `/api/v1/networks/imports` | POST |
| `/api/v1/redes/importaciones/{importacion_id}` | `/api/v1/networks/imports/{import_id}` | GET |
| `/api/v1/redes/importaciones/{importacion_id}/confirmar` | `/api/v1/networks/imports/{import_id}/confirm` | POST |
| `/api/v1/redes/importaciones/{importacion_id}/descartar` | `/api/v1/networks/imports/{import_id}/discard` | POST |
| `/api/v1/redes/sistemas-coordenadas` | `/api/v1/networks/coordinate-systems` | GET |
| `/api/v1/redes/{red_id}` | `/api/v1/networks/{network_id}` | GET, PATCH |
| `/api/v1/redes/{red_id}/sectores` | `/api/v1/networks/{network_id}/sectors` | GET |
| `/api/v1/redes/{red_id}/simulate` | `/api/v1/networks/{network_id}/simulate` | POST |
| `/api/v1/redes/{red_id}/simulations` | `/api/v1/networks/{network_id}/simulations` | GET |
| `/api/v1/reportes/descargar/{reporte_id}` | `/api/v1/reports/download/{report_id}` | GET |
| `/api/v1/reportes/historial` | `/api/v1/reports/history` | GET |
| `/api/v1/reportes/semanal` | `/api/v1/reports/weekly` | POST |
| `/api/v1/scada/control/comandos` | `/api/v1/scada/control/commands` | GET |
| `/api/v1/scada/control/comandos/{comando_id}` | `/api/v1/scada/control/commands/{command_id}` | GET |
| `/api/v1/scada/control/comandos/{comando_id}/aprobar` | `/api/v1/scada/control/commands/{command_id}/approve` | POST |
| `/api/v1/scada/control/comandos/{comando_id}/rechazar` | `/api/v1/scada/control/commands/{command_id}/reject` | POST |
| `/api/v1/scada/control/valvula/{valvula_id}` | `/api/v1/scada/control/valves/{valve_id}` | POST |
| `/api/v1/scada/control/ws/{red_id}` | `/api/v1/scada/control/ws/{network_id}` | WebSocket |
| `/api/v1/simulations/{sim_id}/resultados` | `/api/v1/simulations/{sim_id}/results` | GET |
| `/api/v1/tareas/{task_id}` | `/api/v1/tasks/{task_id}` | GET |
| `/api/v1/telemetria/fusion/{nodo_id}` | `/api/v1/telemetry/fusion/{node_id}` | GET |
| `/api/v1/telemetria/ingesta` | `/api/v1/telemetry/ingestion` | POST |
| `/api/v1/telemetria/sensores` | `/api/v1/telemetry/sensors` | GET |
| `/api/v1/usuarios` | `/api/v1/users` | GET, POST |
| `/api/v1/usuarios/{usuario_id}/activacion` | `/api/v1/users/{user_id}/activation` | POST |
| `/api/v1/usuarios/{usuario_id}/password` | `/api/v1/users/{user_id}/password` | POST |
| `/api/v1/visitas/enlace` | `/api/v1/visits/link` | POST |
| `/api/v1/visitas/planes` | `/api/v1/visits/plans` | GET, POST |
| `/api/v1/visitas/planes/{plan_id}` | `/api/v1/visits/plans/{plan_id}` | GET, PATCH |
| `/api/v1/visitas/planes/{plan_id}/cerrar` | `/api/v1/visits/plans/{plan_id}/close` | POST |
| `/api/v1/visitas/planes/{plan_id}/enlaces` | `/api/v1/visits/plans/{plan_id}/links` | POST |
| `/api/v1/visitas/planes/{plan_id}/enlaces/renovar` | `/api/v1/visits/plans/{plan_id}/links/renew` | POST |
| `/api/v1/visitas/planes/{plan_id}/enlaces/{enlace_id}/revocar` | `/api/v1/visits/plans/{plan_id}/links/{link_id}/revoke` | POST |
| `/api/v1/visitas/planes/{plan_id}/pdf` | `/api/v1/visits/plans/{plan_id}/pdf` | POST |
| `/api/v1/visitas/planes/{plan_id}/puntos` | `/api/v1/visits/plans/{plan_id}/points` | POST |
| `/api/v1/visitas/planes/{plan_id}/puntos/{punto_id}` | `/api/v1/visits/plans/{plan_id}/points/{point_id}` | DELETE, PATCH |
| `/api/v1/visitas/planes/{plan_id}/simular` | `/api/v1/visits/plans/{plan_id}/simulate` | POST |
| `/api/v1/visitas/sugerencias` | `/api/v1/visits/suggestions` | GET |
| `/health` | sin cambio | GET |

## Parámetros de ruta y de consulta

Un parámetro se llama igual en todas las rutas. Solo se listan los que cambian.

| Antes | Ahora | Dónde |
| --- | --- | --- |
| `accion` | `action` | consulta (1) |
| `activa` | `is_active` | consulta (1) |
| `alerta_id` | `alert_id` | ruta (2) |
| `atendida` | `is_acknowledged` | consulta (1) |
| `aval_id` | `endorsement_id` | ruta (1) |
| `calibracion_id` | `calibration_id` | ruta (2) |
| `codigo` | `code` | ruta (1) |
| `comando_id` | `command_id` | ruta (3) |
| `despues_de` | `after` | consulta (2) |
| `enlace_id` | `link_id` | ruta (1) |
| `escenario` | `scenario` | consulta (1) |
| `escenario_id` | `scenario_id` | ruta (2) |
| `estado` | `status` | consulta (3) |
| `geometria` | `geometry` | consulta (1) |
| `horas` | `hours` | consulta (1) |
| `huella` | `fingerprint` | ruta (1) |
| `importacion_id` | `import_id` | ruta (3) |
| `limite` | `limit` | consulta (5) |
| `niveles` | `levels` | consulta (1) |
| `nodo_id` | `node_id` | ruta (3) |
| `nodo_id` | `node_id` | consulta (1) |
| `nodos` | `nodes` | consulta (1) |
| `origen` | `origin` | consulta (1) |
| `perfil_id` | `profile_id` | ruta (4) |
| `punto_id` | `point_id` | ruta (1) |
| `red_codigo` | `network_code` | consulta (8) |
| `red_id` | `network_id` | ruta (5) |
| `red_id` | `network_id` | consulta (23) |
| `reporte_id` | `report_id` | ruta (1) |
| `severidad` | `severity` | consulta (2) |
| `tipo` | `type` | consulta (3) |
| `usuario_id` | `user_id` | ruta (2) |
| `usuario_id` | `user_id` | consulta (1) |
| `valvula_id` | `valve_id` | ruta (1) |

Los campos de los formularios (`multipart/form-data`) siguen la tabla de claves JSON. El campo `target_municipio_id`, que era un alias obsoleto de `red_objetivo_id`, se retiró; también los alias `municipio` y `municipio_id` de `compat.py` (`ADR 0018`).

## Encabezados de respuesta

| Antes | Ahora |
| --- | --- |
| `X-Huella-SHA256` | `X-Fingerprint-SHA256` |
| `X-Enlace-Visita` | `X-Visit-Link` |
| `X-Enlace-Visita-Id` | `X-Visit-Link-Id` |
| `X-Enlace-Visita-Nuevo` | `X-Visit-Link-New` |
| `X-Debe-Cambiar-Password` | `X-Must-Change-Password` |

## Errores RFC 9457

Los campos de la norma (`type`, `title`, `status`, `detail`, `instance`) y los textos no cambian. Cambian las extensiones: `errores` → `errors`, y dentro de cada una `campo` → `field`, `mensaje` → `message`, `tipo` → `type`. Las demás extensiones (`sugerencia` → `suggestion`, `ejemplo` → `example`…) siguen la tabla de claves JSON.

## WebSocket `/api/v1/scada/control/ws/{network_id}`

| Mensaje | Antes | Ahora |
| --- | --- | --- |
| `scada_update` | `red_id` | `network_id` |
| `scada_update` | `comandos_pendientes` | `pending_commands` |
| `scada_update` | `alertas_activas` | `active_alerts` |
| `scada_update` | `ultimo_comando` (`valvula_id`, `estado`, `ejecutado_en`) | `last_command` (`valve_id`, `status`, `recorded_at`; hasta `E0a`, `executed_at`) |
| `scada_error` | `red_id`, `mensaje` | `network_id`, `message` |

El campo `tipo` del mensaje pasa a `type`; sus valores (`scada_update`, `scada_error`) no cambian.

## Teselas

Desde E0b las sirve la API ([ADR 0019](../adr/0019-teselas-por-la-api.md)); los nombres no cambian. La ruta
de autorización previa `/api/v1/auth/tiles` ya no existe.

| Qué | Antes | Ahora |
| --- | --- | --- |
| Fuente | `mvt_red_nodos` | `mvt_network_nodes` |
| Fuente | `mvt_red_tuberias` | `mvt_network_pipes` |
| Capa | `mvt_nodos` | `mvt_nodes` |
| Capa | `mvt_tuberias` | `mvt_pipes` |
| Parámetro | `?red=` | `?network=` |
| Atributo de nodo | `red_id`, `tipo`, `elevacion`, `elemento` | `network_id`, `type`, `elevation`, `element` |
| Atributo de tubería | `red_id`, `tipo`, `diametro_mm`, `riesgo_score`, `ano_instalacion` | `network_id`, `type`, `diameter_mm`, `risk_score`, `installation_year` |
| Atributo de tubería | `tipo_valvula`, `estado_inicial`, `consigna`, `caudal_lps`, `velocidad_ms` | `valve_type`, `initial_status`, `setpoint`, `flow_lps`, `velocity_ms` |

`id`, `sector`, `material`, y los parámetros `org`, `v` y `all` no cambian. Las URL de teselas las arma solo la interfaz: no hay direcciones viejas que atender.

## Páginas de la interfaz

La dirección anterior redirige a la nueva (redirección permanente, conserva la consulta y el fragmento).

| Antes | Ahora |
| --- | --- |
| `/accesos` | `/access-logs` |
| `/anadir-red` | `/add-network` |
| `/auditoria` | `/audits` |
| `/balance` | `/water-balance` |
| `/calibracion` | `/calibrations` |
| `/calidad` | `/quality` |
| `/campo` | `/field` |
| `/escenarios` | `/scenarios` |
| `/firma` | `/signatures` |
| `/mapa` | `/map` |
| `/reportes` | `/reports` |
| `/telecontrol` | `/remote-control` |
| `/telemetria` | `/telemetry` |
| `/usuarios` | `/users` |
| `/visita` | `/visit` |
| `/visitas` | `/visits` |

## Claves JSON

`module` de `GET /modules/attention` nombra la página del módulo, así que sigue a su carpeta: `mapa` → `map`, `telemetria` → `telemetry`, `telecontrol` → `remote-control`, `visitas` → `visits`, `calibracion` → `calibrations`, `balance` → `water-balance`, `calidad` → `quality`, `firma` → `signatures` y `stumpy` sin cambio.

Una clave se traduce igual en todas las respuestas y peticiones. **Guardada** marca las que siguen en español dentro de la base y se traducen al responder. Hay tres casos que dependen de dónde está la clave: el modelo activo de `GET /calibrations/versions` es `active_model` (e `is_active` en cada versión), `reemplazado_por` es `replaced_by` cuando es un documento y `replaced_by_id` cuando es su número, y los conteos cuyas claves son valores no se traducen por dentro.

| Antes | Ahora | Guardada |
| --- | --- | --- |
| `acceso` | `access` |  |
| `accion` | `action` | sí |
| `accion_sugerida` | `suggested_action` | sí |
| `acepta_declaracion` | `accepts_statement` |  |
| `acepto_tratamiento` | `accepts_data_processing` |  |
| `activa` | `is_active` |  |
| `activas` | `active` |  |
| `activo` | `is_active` | sí |
| `activo_desde_calibracion` | `active_since_calibration` |  |
| `activo_sha256` | `active_sha256` |  |
| `actualizado_en` | `updated_at` | sí |
| `actualizado_por` | `updated_by` | sí |
| `adoptado_de` | `adopted_from` | sí |
| `advertencia` | `warning` | sí |
| `advertencias` | `warnings` | sí |
| `afectados` | `affected` | sí |
| `agregados` | `aggregates` | sí |
| `agrupados` | `grouped` |  |
| `aislamiento` | `isolation` | sí |
| `alarma` | `alarm` | sí |
| `alerta` | `alert` |  |
| `alerta_generada` | `raised_alert` |  |
| `alerta_id` | `alert_id` | sí |
| `alerta_ids` | `alert_ids` | sí |
| `alerta_regulatoria` | `regulatory_alert` |  |
| `alerta_sspd` | `technical_alert` | sí (antes `sspd_alert`, retirado en E1c2) |
| `alerta_tecnica` | `technical_alert` | sí (E1c2) |
| `alertas` | `alerts` | sí |
| `alertas_activas` | `active_alerts` |  |
| `alertas_desviacion` | `deviation_alerts` | sí |
| `almacen` | `storage` | sí |
| `altitud_max_m` | `max_altitude_m` | sí |
| `altitud_min_m` | `min_altitude_m` | sí |
| `altitud_msnm` | `altitude_masl` | sí |
| `analizado_en` | `analyzed_at` |  |
| `ancho_banda_mca` | `band_width_mwc` | sí |
| `anio_instalacion` | `installation_year` |  |
| `anulado` | `voided` |  |
| `anulado_en` | `voided_at` |  |
| `anulado_por` | `voided_by` |  |
| `aplicados` | `applied` |  |
| `aprobable` | `can_approve` |  |
| `aprobado_en` | `approved_at` |  |
| `aprobado_por` | `approved_by` |  |
| `aprobado_por_usuario` | `approved_by_user` |  |
| `aprobado_sha256` | `approved_sha256` |  |
| `aprobar` | `approve` | sí |
| `apto` | `is_suitable` | sí |
| `apto_para_auditoria` | `is_ready_for_audit` | sí |
| `archivo` | `file` | sí |
| `archivo_auditado_sha256` | `audited_file_sha256` |  |
| `archivo_candidato` | `candidate_file` | sí |
| `archivo_inp` | `inp_file` |  |
| `archivo_inp_anterior` | `previous_inp_file` |  |
| `archivo_inp_backup` | `backup_inp_file` |  |
| `archivo_inp_candidato` | `candidate_inp_file` |  |
| `archivo_inp_escenario` | `scenario_inp_file` |  |
| `archivo_inp_respaldo_aprobacion` | `approval_backup_inp_file` |  |
| `archivo_nombre` | `file_name` | sí |
| `archivo_ruta` | `file_path` | sí |
| `archivo_sha256` | `file_sha256` | sí |
| `archivos` | `files` | sí |
| `articulo` | `article` | sí |
| `atendida` | `is_acknowledged` |  |
| `atendida_en` | `acknowledged_at` |  |
| `atendida_por` | `acknowledged_by` |  |
| `auditoria_id` | `audit_id` |  |
| `aumento_por_proyecto` | `increase_due_to_project` | sí |
| `aval` | `endorsement` | sí |
| `aval_id` | `endorsement_id` | sí |
| `aval_reglas` | `rule_endorsement` |  |
| `avala` | `endorses` |  |
| `avalado` | `is_endorsed` | sí |
| `avalado_en` | `endorsed_at` |  |
| `aviso` | `notice` |  |
| `aviso_revision` | `review_notice` | sí |
| `bajo_minimo` | `below_minimum` |  |
| `banda` | `band` | sí |
| `banda_max_mca` | `band_max_mwc` |  |
| `banda_min_mca` | `band_min_mwc` |  |
| `banda_task_id` | `band_task_id` |  |
| `banda_vigente` | `current_band` | sí |
| `bandas` | `bands` | sí |
| `base_reutilizada` | `base_reused` | sí |
| `bloqueado` | `is_locked` |  |
| `bloqueantes` | `blockers` | sí |
| `bloqueo_minutos` | `lockout_minutes` |  |
| `bomba` | `pump` | sí |
| `bombas` | `pumps` | sí |
| `borradas` | `deleted` | sí |
| `caida_max_m` | `max_drop_m` | sí |
| `caida_max_mca` | `max_drop_mwc` | sí |
| `caida_maxima_mca` | `maximum_drop_mwc` | sí |
| `caida_min_m` | `min_drop_m` | sí |
| `caida_promedio_afectados_mca` | `mean_drop_affected_mwc` | sí |
| `caida_umbral_mca` | `drop_threshold_mwc` | sí |
| `calculada_en` | `computed_at` |  |
| `calculado_en` | `computed_at` | sí |
| `calibracion_id` | `calibration_id` | sí |
| `calibraciones` | `calibrations` | sí |
| `calibrado` | `is_calibrated` |  |
| `calidad` | `quality` | sí |
| `calidad_dato` | `data_quality` | sí |
| `calidad_entrada` | `initial_quality` |  |
| `calidad_omitida` | `quality_skipped` | sí |
| `cambio_porcentual` | `percent_change` |  |
| `campo` | `field` |  |
| `candidato_existe` | `candidate_exists` |  |
| `candidato_sha256` | `candidate_sha256` |  |
| `candidatos` | `candidates` | sí |
| `caracteres` | `characters` | sí |
| `cargado_en` | `loaded_at` |  |
| `caudal` | `flow` |  |
| `caudal_entrada` | `inflow` |  |
| `caudal_entrada_ls` | `inflow_ls` |  |
| `caudal_facturado_ls` | `billed_flow_ls` |  |
| `caudal_incendio_lps` | `fire_flow_lps` | sí |
| `caudal_lps` | `flow_lps` |  |
| `caudal_paso_max_lps` | `max_through_flow_lps` | sí |
| `caudal_perdido_ls` | `lost_flow_ls` |  |
| `caudal_total_lps` | `total_flow_lps` | sí |
| `centro` | `center` | sí |
| `cercanos` | `nearby` |  |
| `cerrado_en` | `closed_at` |  |
| `cerrado_por` | `closed_by` |  |
| `certificado` | `certificate` | sí |
| `certificado_expedido` | `certificate_issued_on` |  |
| `certificado_ruta` | `certificate_path` |  |
| `certificado_sha256` | `certificate_sha256` |  |
| `certificado_vence` | `certificate_expires_on` | sí |
| `cierre` | `shutdown` | sí |
| `clase` | `class` | sí |
| `clave_objeto` | `object_key` |  |
| `cloro_dosis_entrada` | `chlorine_inlet_dose` |  |
| `cloro_max` | `chlorine_max` |  |
| `cloro_max_admisible` | `chlorine_max_allowed` |  |
| `cloro_mg` | `chlorine_mg` |  |
| `cloro_min` | `chlorine_min` |  |
| `cloro_min_admisible` | `chlorine_min_allowed` |  |
| `cloro_residual` | `residual_chlorine` |  |
| `cloro_residual_mg_l` | `residual_chlorine_mg_l` | sí |
| `cmn_l_con_dia` | `min_night_flow_l_conn_day` |  |
| `cobertura` | `coverage` | sí |
| `codificacion` | `encoding` | sí |
| `codificacion_detalle` | `encoding_detail` | sí |
| `codigo` | `code` | sí |
| `codigo_red` | `network_code` | sí |
| `codigo_sugerido` | `suggested_code` | sí |
| `codigos` | `codes` | sí |
| `cola_y_arranque` | `queue_and_startup` | sí |
| `comando_id` | `command_id` | sí |
| `comandos` | `commands` |  |
| `comandos_pendientes` | `pending_commands` |  |
| `comparada` | `compared` | sí |
| `comparadas` | `compared` |  |
| `comparados` | `compared` | sí |
| `completado_en` | `completed_at` |  |
| `componentes` | `components` | sí |
| `con_demanda` | `with_demand` | sí |
| `conexion_id` | `connection_id` |  |
| `confianza_antes` | `confidence_before` |  |
| `confianza_calculada` | `confidence_computed` | sí |
| `confianza_despues` | `confidence_after` |  |
| `confianza_inicial` | `initial_confidence` |  |
| `confirmacion_texto` | `confirmation_text` | sí |
| `confirmado` | `confirmed` | sí |
| `confirmado_en` | `confirmed_at` |  |
| `confirmados` | `confirmed` |  |
| `confirmar` | `confirm` |  |
| `confirmar_pendientes` | `confirm_pending` |  |
| `confirmar_sin_validacion` | `confirm_without_validation` | sí |
| `conflictos` | `conflicts` | sí |
| `consentimiento_en` | `consented_at` |  |
| `consigna` | `setpoint` |  |
| `constante_decaimiento` | `decay_constant` |  |
| `consumido_ls` | `consumed_ls` | sí |
| `consumo_autorizado_pct` | `authorized_consumption_pct` |  |
| `consumo_m3` | `consumption_m3` | sí |
| `contadores` | `counters` |  |
| `contenido` | `content` |  |
| `conteo` | `count` | sí |
| `conteo_por_clase` | `count_by_class` | sí |
| `contratista` | `contractor` | sí |
| `controles` | `controls` | sí |
| `coordenadas` | `coordinates` | sí |
| `copia_modelo` | `model_copy` | sí |
| `corte_por_tiempo` | `time_cutoff` | sí |
| `creada_en` | `created_at` |  |
| `creadas` | `created` | sí |
| `creado_en` | `created_at` | sí |
| `creado_por` | `created_by` | sí |
| `criterio` | `criterion` | sí |
| `criterio_hora` | `hour_criterion` | sí |
| `criterio_mae_mca` | `mae_criterion_mwc` |  |
| `crs_candidatos` | `candidate_crs` | sí |
| `crs_detectado` | `detected_crs` | sí |
| `crs_origen` | `source_crs` | sí |
| `crs_soportados` | `supported_crs` | sí |
| `crs_trabajo` | `working_crs` | sí |
| `cruces_por_limite` | `crossings_by_limit` | sí |
| `cruza` | `crosses` | sí |
| `cuadrilla_id` | `crew_id` |  |
| `cubierto` | `covered` | sí |
| `cubiertos` | `covered` | sí |
| `cumple` | `is_compliant` | sí |
| `cumple_norma` | `is_compliant` |  |
| `curvas` | `curves` | sí |
| `datos` | `data` | sí |
| `datos_declarados` | `declared_data` | sí |
| `datos_render` | `render_data` |  |
| `debe_cambiar_password` | `must_change_password` |  |
| `declaracion` | `statement` | sí |
| `declaraciones` | `statements` |  |
| `deficit_preexistente` | `preexisting_deficit` | sí |
| `deficit_previo` | `prior_deficit` | sí |
| `delta_max_mca` | `max_delta_mwc` | sí |
| `delta_max_negativo` | `max_negative_delta` |  |
| `delta_mca` | `delta_mwc` | sí |
| `delta_min_mca` | `min_delta_mwc` | sí |
| `delta_peor_mca` | `worst_delta_mwc` | sí |
| `delta_presion_mca` | `pressure_delta_mwc` |  |
| `delta_promedio_mca` | `mean_delta_mwc` |  |
| `demanda` | `demand` | sí |
| `demanda_actual_lps` | `current_demand_lps` |  |
| `demanda_antes` | `demand_before` | sí |
| `demanda_antes_lps` | `demand_before_lps` | sí |
| `demanda_base` | `base_demand` | sí |
| `demanda_base_lps` | `base_demand_lps` | sí |
| `demanda_despues` | `demand_after` | sí |
| `demanda_despues_lps` | `demand_after_lps` | sí |
| `demanda_existente` | `existing_demand` | sí |
| `demanda_existente_en_area_lps` | `existing_demand_in_area_lps` | sí |
| `demanda_lps` | `demand_lps` | sí |
| `demanda_ls` | `demand_ls` | sí |
| `demanda_normalizada` | `normalized_demand` |  |
| `demanda_patron` | `demand_pattern` |  |
| `demanda_predicha` | `forecast_demand` |  |
| `demanda_proyecto_lps` | `project_demand_lps` | sí |
| `demanda_qmh_lps` | `peak_hour_demand_lps` | sí |
| `demanda_reemplazada` | `replaced_demand` | sí |
| `demanda_sin_servicio_ls` | `demand_without_service_ls` | sí |
| `demanda_tendencia` | `demand_trend` |  |
| `densidad_hab_ha` | `density_pop_ha` | sí |
| `departamento` | `department` | sí |
| `desactivado_en` | `deactivated_at` |  |
| `desactivado_por` | `deactivated_by` |  |
| `desbloqueado` | `unlocked` |  |
| `descripcion` | `description` | sí |
| `desde` | `since` | sí |
| `despues_de` | `after` |  |
| `desviacion_patron` | `pattern_deviation` | sí |
| `detalle` | `detail` | sí |
| `deteccion` | `detection` |  |
| `deteccion_disponible` | `detection_available` |  |
| `detectada` | `detected` | sí |
| `detectado` | `detected` | sí |
| `detectados` | `detected` | sí |
| `diagnostico` | `diagnosis` | sí |
| `diametro_hidrante_mm` | `hydrant_diameter_mm` | sí |
| `diametro_mm` | `diameter_mm` | sí |
| `diametro_pulgadas` | `diameter_in` |  |
| `dias` | `days` |  |
| `dias_para_vencer` | `days_to_expiry` |  |
| `direccion` | `direction` | sí |
| `disponible` | `is_available` |  |
| `distancia_hidrantes_m` | `hydrant_spacing_m` | sí |
| `distancia_m` | `distance_m` | sí |
| `distancia_max_m` | `max_distance_m` | sí |
| `distancia_nodo_m` | `node_distance_m` |  |
| `documento` | `document` |  |
| `documento_id` | `document_id` | sí |
| `documentos` | `documents` |  |
| `dotacion_neta` | `net_supply_rate` | sí |
| `duplicadas` | `duplicates` |  |
| `duracion` | `duration` | sí |
| `duracion_h` | `duration_h` | sí |
| `duracion_horas` | `duration_hours` |  |
| `duracion_modelo_h` | `model_duration_h` | sí |
| `duracion_s` | `duration_s` | sí |
| `edad_agua` | `water_age` | sí |
| `edad_agua_horas` | `water_age_hours` |  |
| `edad_agua_max_horas` | `max_water_age_hours` |  |
| `edad_h` | `age_h` |  |
| `edad_max_h` | `max_age_h` | sí |
| `efecto` | `effect` | sí |
| `ejecutada_en` | `executed_at` |  |
| `ejecutado_en` | `executed_at` |  |
| `ejecutado_por` | `executed_by` |  |
| `ejecutado_por_usuario` | `executed_by_user` |  |
| `ejemplo` | `example` |  |
| `ejemplos` | `examples` | sí |
| `elemento` | `element` | sí |
| `elemento_id` | `element_id` | sí |
| `elemento_tipo` | `element_type` | sí |
| `elementos` | `elements` | sí |
| `elementos_cerrados` | `closed_elements` | sí |
| `elementos_solicitados` | `requested_elements` |  |
| `elevacion` | `elevation` |  |
| `elevacion_m` | `elevation_m` | sí |
| `eliminados` | `removed` | sí |
| `embalses` | `reservoirs` | sí |
| `emisores` | `emitters` | sí |
| `emitida_en` | `issued_at` | sí |
| `emitido_en` | `issued_at` |  |
| `empalmes` | `connections` | sí |
| `en_n3` | `at_n3` | sí |
| `enlace_id` | `link_id` | sí |
| `enlace_vence_en` | `link_expires_at` |  |
| `enlaces` | `links` | sí |
| `enlaces_revocados` | `revoked_links` | sí |
| `entrada_ls` | `inflow_ls` | sí |
| `enviar_email` | `send_email` |  |
| `enviar_sms` | `send_sms` |  |
| `equivalentes` | `equivalents` | sí |
| `error_detalle` | `error_detail` |  |
| `error_epanet` | `epanet_error` | sí |
| `error_mensaje` | `error_message` |  |
| `error_porcentual` | `error_pct` |  |
| `errores` | `errors` | sí |
| `es_activo` | `is_active` |  |
| `es_demostracion` | `is_demo` | sí |
| `escala` | `scale` | sí |
| `escenario` | `scenario` | sí |
| `escenario_id` | `scenario_id` | sí |
| `escenario_temporal_id` | `temporary_scenario_id` |  |
| `escenarios` | `scenarios` | sí |
| `escritura` | `write_mode` | sí |
| `estaba_bloqueado` | `was_locked` | sí |
| `estado` | `status` | sí |
| `estado_actual` | `current_status` | sí |
| `estado_confirmacion` | `confirmation_status` | sí |
| `estado_db` | `db_status` |  |
| `estado_firma` | `signature_status` |  |
| `estado_http` | `http_status` | sí |
| `estado_inicial` | `initial_status` |  |
| `estado_presion` | `pressure_status` |  |
| `estado_previo` | `previous_status` | sí |
| `estado_regla` | `rule_status` | sí |
| `estado_solicitado` | `requested_status` | sí |
| `estados_permitidos` | `allowed_statuses` | sí |
| `etapa` | `stage` | sí |
| `etapas_s` | `stages_s` | sí |
| `etiqueta` | `tag` | sí |
| `etiquetas_descartadas` | `discarded_tags` | sí |
| `evaluada` | `evaluated` | sí |
| `evaluados` | `evaluated` |  |
| `eventos` | `events` |  |
| `evidencia` | `evidence` | sí |
| `excepcion` | `exception` | sí |
| `excepcion_posible` | `exception_allowed` | sí |
| `exito` | `succeeded` |  |
| `exponente_emisores` | `emitter_exponent` | sí |
| `extension` | `extent` | sí |
| `factor_aplicado` | `applied_factor` | sí |
| `factor_calculado` | `computed_factor` | sí |
| `factor_promedio` | `mean_factor` |  |
| `factores` | `factors` |  |
| `facturado_ls` | `billed_ls` | sí |
| `fallos` | `failures` | sí |
| `fallos_previos` | `previous_failures` | sí |
| `faltantes` | `missing` | sí |
| `fecha` | `date` | sí |
| `fecha_entrenamiento` | `trained_at` | sí |
| `fecha_hora` | `measured_at` |  |
| `fecha_visita` | `visit_date` |  |
| `filas_csv` | `csv_rows` |  |
| `filas_descartadas` | `discarded_rows` |  |
| `filas_en_defecto` | `default_partition_rows` | sí |
| `fin` | `end` | sí |
| `finalidad` | `purpose` |  |
| `finalidad_version` | `purpose_version` |  |
| `firma` | `signature` | sí |
| `firma_ruta` | `signature_path` | sí |
| `firma_sha256` | `signature_sha256` |  |
| `firma_tipo` | `signature_type` |  |
| `firmado_en` | `signed_at` | sí |
| `firmante` | `signer` | sí |
| `firmante_id` | `signer_id` |  |
| `firmas` | `signatures` |  |
| `formato` | `format` |  |
| `formula_nombre` | `formula_name` | sí |
| `formula_perdidas` | `headloss_formula` | sí |
| `foto_url` | `photo_url` |  |
| `fraccion` | `fraction` | sí |
| `fraccion_area` | `area_fraction` | sí |
| `fraccion_con_proyecto` | `fraction_with_project` | sí |
| `fraccion_llevada` | `fraction_added` | sí |
| `fraccion_max` | `max_fraction` | sí |
| `fraccion_sin_proyecto` | `fraction_without_project` | sí |
| `frase_confirmacion` | `confirmation_phrase` |  |
| `frontera` | `boundary` | sí |
| `frontera_proyecto` | `project_boundary` | sí |
| `fue_limitado` | `was_clamped` | sí |
| `fuente` | `source` |  |
| `fuentes` | `sources` |  |
| `fuentes_alcanzables_sin_valvula` | `sources_reachable_without_valve` | sí |
| `fuentes_calidad` | `quality_sources` | sí |
| `fuentes_en_segmento` | `sources_in_segment` | sí |
| `generado` | `generated` | sí |
| `generado_en` | `generated_at` | sí |
| `geografico` | `is_geographic` |  |
| `geojson_red` | `network_geojson` | sí |
| `geom_captura` | `capture_geom` |  |
| `geometria` | `geometry` | sí |
| `georreferencia` | `georeference` | sí |
| `giro_grados` | `rotation_deg` | sí |
| `habilitado` | `is_enabled` |  |
| `hallazgos` | `findings` | sí |
| `hasta` | `until` | sí |
| `hidrantes` | `hydrants` | sí |
| `hidrantes_simultaneos` | `simultaneous_hydrants` | sí |
| `historial` | `history` |  |
| `historial_7d` | `history_7d` |  |
| `historico` | `history` |  |
| `hora` | `hour` | sí |
| `hora_inicio_s` | `start_hour_s` | sí |
| `hora_local` | `local_hour` |  |
| `hora_peor_h` | `worst_hour_h` | sí |
| `hora_qmh` | `peak_hour` | sí |
| `hora_referencia` | `reference_hour` | sí |
| `hora_simulacion` | `simulation_hour` |  |
| `horas` | `hours` | sí |
| `horas_escritas` | `hours_written` | sí |
| `horas_max` | `max_hours` |  |
| `horas_presion` | `pressure_hours` |  |
| `horas_requeridas` | `required_hours` |  |
| `horas_requeridas_deteccion` | `detection_required_hours` |  |
| `horizonte_horas` | `horizon_hours` |  |
| `huella` | `fingerprint` | sí |
| `huella_contenido` | `content_hash` | sí |
| `huella_firma` | `signature_hash` | sí |
| `huella_original` | `original_fingerprint` | sí |
| `huella_sha256` | `fingerprint_sha256` | sí |
| `ia` | `ai` |  |
| `ia_precision_mape` | `ai_mape` |  |
| `ia_sin_datos` | `ai_without_data` |  |
| `ianc_delta` | `nrw_delta` |  |
| `ianc_pct` | `nrw_pct` | sí |
| `id_visible` | `public_id` | sí |
| `identificadores_largos` | `long_identifiers` | sí |
| `impacto_existentes` | `existing_users_impact` | sí |
| `importacion_id` | `import_id` | sí |
| `incumplimientos` | `violations` | sí |
| `indicadores` | `indicators` | sí |
| `indicadores_snapshot` | `indicators_snapshot` |  |
| `indice` | `index` |  |
| `indicio_modelo` | `model_hint` | sí |
| `informe` | `report` | sí |
| `ingeniero` | `engineer` |  |
| `ingeniero_id` | `engineer_id` |  |
| `iniciado_en` | `started_at` |  |
| `iniciado_por` | `started_by` |  |
| `inicial` | `is_initial` |  |
| `inicio` | `start` | sí |
| `inicio_reporte_s` | `report_start_s` | sí |
| `insertadas` | `inserted` |  |
| `instrumento` | `instrument` |  |
| `instrumento_codigo` | `instrument_code` |  |
| `intentos` | `attempts` |  |
| `interpretacion` | `interpretation` | sí |
| `interpretaciones` | `interpretations` | sí |
| `interventor` | `supervising_engineer` | sí |
| `ip_visibles` | `visible_ips` |  |
| `justificacion` | `justification` | sí |
| `justificacion_cambio` | `change_justification` | sí |
| `latitud` | `latitude` | sí |
| `lectura` | `reading` | sí |
| `lectura_y_aislamiento` | `reading_and_isolation` | sí |
| `lecturas` | `readings` |  |
| `leida_en` | `read_at` |  |
| `limitados` | `clamped` |  |
| `limite` | `limit` | sí |
| `limite_absoluto_mca` | `absolute_limit_mwc` | sí |
| `limite_s` | `time_limit_s` |  |
| `limites_mca` | `limits_mwc` | sí |
| `linea` | `line` | sí |
| `lineas` | `lines` | sí |
| `llevados_por_proyecto` | `moved_by_project` | sí |
| `longitud` | `longitude` | sí |
| `longitud_geometrica_m` | `geometric_length_m` | sí |
| `longitud_m` | `length_m` | sí |
| `lote_id` | `batch_id` |  |
| `mae_antes` | `mae_before` | sí |
| `mae_antes_mca` | `mae_before_mwc` |  |
| `mae_despues` | `mae_after` | sí |
| `mae_despues_mca` | `mae_after_mwc` |  |
| `mae_mca` | `mae_mwc` | sí |
| `malla_de_paso` | `through_mesh` | sí |
| `marca` | `marker` |  |
| `matricula` | `license_number` | sí |
| `matricula_expedida` | `license_issued_on` |  |
| `maxima` | `maximum` | sí |
| `maximo` | `maximum` | sí |
| `maximo_24h` | `maximum_24h` |  |
| `maximo_fallos` | `max_failures` |  |
| `media_a` | `mean_a` | sí |
| `media_b` | `mean_b` | sí |
| `media_patron` | `pattern_mean` | sí |
| `medicion_id` | `measurement_id` |  |
| `mediciones` | `measurements` |  |
| `medida` | `measure` | sí |
| `medida_area` | `area_measure` | sí |
| `medido` | `measured` |  |
| `mejora_mae` | `mae_improvement` |  |
| `mejora_mca` | `improvement_mwc` |  |
| `mensaje` | `message` | sí |
| `mensaje_sin_sensores` | `no_sensors_message` |  |
| `metodo` | `method` | sí |
| `metrica` | `metric` |  |
| `metricas` | `metrics` |  |
| `minima` | `minimum` | sí |
| `minimo` | `minimum` | sí |
| `minimo_24h` | `minimum_24h` |  |
| `minimo_a` | `minimum_a` | sí |
| `minimo_b` | `minimum_b` | sí |
| `mitigacion` | `mitigation` | sí |
| `modelo` | `model` | sí |
| `modelo_activo` | `active_model` | sí |
| `modelo_aprobado_sha256` | `approved_model_sha256` |  |
| `modelo_demanda` | `demand_model` | sí |
| `modelo_entrenado` | `model_trained` |  |
| `modelo_epanet` | `epanet_model` |  |
| `modelo_sha256` | `model_sha256` | sí |
| `modelo_version_anterior_id` | `previous_model_version_id` | sí |
| `modelo_version_id` | `model_version_id` | sí |
| `modelos_adoptados` | `adopted_models` | sí |
| `modificaciones` | `changes` | sí |
| `modificado_en` | `modified_at` |  |
| `modo` | `mode` | sí |
| `modo_hidraulico` | `hydraulic_mode` |  |
| `motivo` | `reason` | sí |
| `motivo_anulacion` | `void_reason` |  |
| `motivo_desactivacion` | `deactivation_reason` |  |
| `motivo_estado` | `status_reason` | sí |
| `motivo_no_avala` | `not_endorsing_reason` |  |
| `motivo_no_firma` | `not_signing_reason` |  |
| `motivo_rechazo` | `rejection_reason` |  |
| `motivo_revocacion` | `revocation_reason` |  |
| `motivo_sin_comparacion` | `not_compared_reason` |  |
| `motivos` | `reasons` | sí |
| `motor` | `engine` | sí |
| `muestras` | `samples` | sí |
| `muestras_fallidas` | `failed_samples` | sí |
| `muestras_pedidas` | `requested_samples` | sí |
| `multiplicador_demanda` | `demand_multiplier` | sí |
| `n_nodos` | `node_count` | sí |
| `n_tuberias` | `pipe_count` | sí |
| `n_vertices` | `vertex_count` | sí |
| `nivel` | `level` | sí |
| `nivel_actual` | `current_level` |  |
| `nivel_confianza` | `confidence_level` |  |
| `nivel_final` | `final_level` | sí |
| `nivel_inicial` | `initial_level` | sí |
| `niveles` | `levels` | sí |
| `no_soportado` | `unsupported` | sí |
| `nodo` | `node` | sí |
| `nodo_critico` | `critical_node` | sí |
| `nodo_descripcion` | `node_description` |  |
| `nodo_entrada` | `inlet_node` |  |
| `nodo_epanet_id` | `epanet_node_id` | sí |
| `nodo_existente` | `existing_node` | sí |
| `nodo_fin` | `end_node` | sí |
| `nodo_fin_id` | `end_node_id` |  |
| `nodo_fin_nombre` | `end_node_name` |  |
| `nodo_id` | `node_id` | sí |
| `nodo_inicio` | `start_node` | sí |
| `nodo_inicio_id` | `start_node_id` |  |
| `nodo_inicio_nombre` | `start_node_name` |  |
| `nodo_proyecto` | `project_node` | sí |
| `nodo_tipo` | `node_type` |  |
| `nodos` | `nodes` | sí |
| `nodos_activos` | `active_nodes` |  |
| `nodos_afectados` | `affected_nodes` | sí |
| `nodos_ajustados` | `adjusted_nodes` | sí |
| `nodos_coinciden` | `nodes_match` |  |
| `nodos_con_banda` | `nodes_with_band` | sí |
| `nodos_con_caida` | `nodes_with_drop` | sí |
| `nodos_con_coordenadas` | `nodes_with_coordinates` | sí |
| `nodos_criticos` | `critical_nodes` | sí |
| `nodos_criticos_rojo` | `critical_nodes_red` |  |
| `nodos_descartados` | `discarded_nodes` | sí |
| `nodos_en_modelo` | `nodes_in_model` | sí |
| `nodos_encontrados` | `nodes_found` |  |
| `nodos_entrenados` | `trained_nodes` | sí |
| `nodos_evaluados` | `evaluated_nodes` | sí |
| `nodos_leve_amarillo` | `mild_nodes_yellow` |  |
| `nodos_medidos` | `measured_nodes` |  |
| `nodos_mejoran_verde` | `improved_nodes_green` |  |
| `nodos_por_sector` | `nodes_by_sector` | sí |
| `nodos_presion_baja` | `low_pressure_nodes` |  |
| `nodos_procesados` | `processed_nodes` | sí |
| `nodos_referencia` | `reference_nodes` | sí |
| `nodos_simulados` | `simulated_nodes` |  |
| `nodos_sin_coordenadas` | `nodes_without_coordinates` | sí |
| `nodos_sin_sector` | `nodes_without_sector` | sí |
| `nodos_sin_servicio` | `nodes_without_service` | sí |
| `nodos_sin_ubicacion` | `nodes_without_location` | sí |
| `nodos_solicitados` | `nodes_requested` |  |
| `nodos_suficientes` | `enough_nodes` |  |
| `nombre` | `name` | sí |
| `nombre_archivo` | `file_name` |  |
| `nombre_completo` | `full_name` |  |
| `nombre_esperado` | `expected_name` |  |
| `nombre_sugerido` | `suggested_name` | sí |
| `nombre_tarea` | `task_name` |  |
| `norma_referencia` | `regulation_reference` | sí |
| `normalizado_utf8` | `normalized_utf8` | sí |
| `nota` | `note` | sí |
| `nota_usuarios` | `users_note` | sí |
| `notas` | `notes` |  |
| `notas_resultado` | `result_notes` |  |
| `nudo` | `junction` | sí |
| `nudos` | `junctions` | sí |
| `nudos_con_varias_demandas` | `junctions_with_multiple_demands` | sí |
| `nuevas_24h` | `new_24h` |  |
| `nuevos_n3` | `new_n3` | sí |
| `num_modificaciones` | `change_count` |  |
| `numero` | `number` |  |
| `observaciones` | `remarks` |  |
| `obsoleto` | `is_obsolete` |  |
| `operario` | `field_operator` |  |
| `operario_id` | `field_worker_id` |  |
| `orden` | `sort_order` |  |
| `organizacion_id` | `organization_id` | sí |
| `organizacion_nombre` | `organization_name` |  |
| `origen` | `origin` | sí |
| `origen_alerta` | `alert_origin` | sí |
| `padre_id` | `parent_id` |  |
| `para` | `purpose` | sí |
| `parametro` | `parameter` | sí |
| `parametros` | `parameters` | sí |
| `pares` | `pairs` | sí |
| `pares_validados` | `validated_pairs` | sí |
| `particiones` | `partitions` | sí |
| `paso_calidad_s` | `quality_step_s` | sí |
| `paso_hidraulico` | `hydraulic_step` | sí |
| `paso_hidraulico_s` | `hydraulic_step_s` | sí |
| `paso_patron_s` | `pattern_step_s` | sí |
| `paso_reporte_s` | `report_step_s` | sí |
| `pasos` | `steps` | sí |
| `patrones` | `patterns` | sí |
| `pct_dentro_advertencia` | `pct_within_warning` |  |
| `pct_dentro_alarma` | `pct_within_alarm` |  |
| `pdf_base_ruta` | `base_pdf_path` |  |
| `pdf_base_sha256` | `base_pdf_sha256` | sí |
| `pdf_firmado_ruta` | `signed_pdf_path` |  |
| `pdf_firmado_sha256` | `signed_pdf_sha256` | sí |
| `pdf_ruta` | `pdf_path` | sí |
| `pendientes` | `pending` | sí |
| `peores` | `worst` | sí |
| `perdidas_aparentes_pct` | `apparent_losses_pct` |  |
| `perdidas_pct` | `losses_pct` | sí |
| `perdidas_reales_pct` | `real_losses_pct` |  |
| `perdido_ls` | `lost_ls` | sí |
| `perfil` | `profile` | sí |
| `perfil_activo` | `profile_active` |  |
| `perfil_estado` | `profile_status` |  |
| `perfil_id` | `profile_id` | sí |
| `perfiles` | `profiles` |  |
| `periodo` | `period` | sí |
| `periodo_ano` | `period_year` | sí |
| `periodo_fin` | `period_end` | sí |
| `periodo_inicio` | `period_start` | sí |
| `periodo_mes` | `period_month` | sí |
| `permisos` | `permissions` |  |
| `plan_visita_id` | `visit_plan_id` |  |
| `planes` | `plans` |  |
| `planes_visita` | `visit_plans` |  |
| `plantilla_id` | `template_id` |  |
| `poblacion` | `population` | sí |
| `poblacion_afectada` | `affected_population` | sí |
| `poblacion_desconocida` | `population_unknown` |  |
| `poblacion_diseno` | `design_population` | sí |
| `poblacion_max` | `max_population` | sí |
| `poblacion_min` | `min_population` | sí |
| `por_estado` | `by_status` | sí |
| `por_punto` | `by_point` | sí |
| `por_tipo` | `by_type` |  |
| `por_vencer` | `expiring` |  |
| `porcentaje` | `percentage` | sí |
| `porcentaje_n3_antes` | `n3_percentage_before` | sí |
| `porcentaje_n3_despues` | `n3_percentage_after` | sí |
| `porcentaje_nodos_medidos` | `measured_nodes_percentage` |  |
| `porcentaje_validado_campo` | `field_validated_percentage` | sí |
| `predicciones` | `forecasts` |  |
| `presion` | `pressure` | sí |
| `presion_a` | `pressure_a` | sí |
| `presion_b` | `pressure_b` | sí |
| `presion_base_mca` | `base_pressure_mwc` |  |
| `presion_base_min_mca` | `min_base_pressure_mwc` | sí |
| `presion_cierre_min_mca` | `min_shutdown_pressure_mwc` | sí |
| `presion_delta_mca` | `pressure_delta_mwc` |  |
| `presion_esperada_mca` | `expected_pressure_mwc` |  |
| `presion_max` | `max_pressure` |  |
| `presion_max_estimada` | `estimated_max_pressure` |  |
| `presion_max_mca` | `max_pressure_mwc` | sí |
| `presion_mca` | `pressure_mwc` | sí |
| `presion_media_antes` | `mean_pressure_before` |  |
| `presion_media_despues` | `mean_pressure_after` |  |
| `presion_media_mca` | `mean_pressure_mwc` |  |
| `presion_min` | `min_pressure` |  |
| `presion_min_estimada` | `estimated_min_pressure` |  |
| `presion_min_mca` | `min_pressure_mwc` | sí |
| `presion_minima` | `minimum_pressure` | sí |
| `presion_minima_mca` | `minimum_pressure_mwc` | sí |
| `presion_modificada_mca` | `modified_pressure_mwc` |  |
| `presion_promedio` | `mean_pressure` |  |
| `presion_referencia` | `reference_pressure` |  |
| `presion_requerida` | `required_pressure` | sí |
| `presion_residual_min_mca` | `min_residual_pressure_mwc` | sí |
| `presion_simulada_mca` | `simulated_pressure_mwc` |  |
| `presiones_negativas` | `negative_pressures` | sí |
| `presiones_qmh_mca` | `peak_hour_pressures_mwc` | sí |
| `primer_mes` | `first_month` | sí |
| `prioridad` | `priority` |  |
| `problemas` | `problems` | sí |
| `profesion` | `profession` | sí |
| `progreso` | `progress` | sí |
| `promedio` | `mean` | sí |
| `pronostico` | `forecast` |  |
| `pronostico_disponible` | `forecast_available` |  |
| `proximo_paso` | `next_step` |  |
| `proyecto` | `project` | sí |
| `proyectos` | `projects` | sí |
| `puede_firmar` | `can_sign` |  |
| `puntaje` | `score` | sí |
| `punto_id` | `point_id` |  |
| `puntos` | `points` | sí |
| `puntos_control` | `control_points` | sí |
| `puntos_omitidos` | `skipped_points` | sí |
| `quimico` | `chemical` | sí |
| `radio_empalme_m` | `connection_radius_m` | sí |
| `radio_m` | `radius_m` | sí |
| `rango` | `range` |  |
| `rango_presion` | `pressure_range` |  |
| `rechazadas` | `rejected` |  |
| `rechazados` | `rejected` | sí |
| `rechazan` | `reject` | sí |
| `recibido_en` | `received_at` |  |
| `recibidos` | `received` | sí |
| `recientes` | `recent` |  |
| `recomendaciones` | `recommendations` |  |
| `recurso` | `resource` |  |
| `red` | `network` | sí |
| `red_antes` | `network_before` | sí |
| `red_codigo` | `network_code` |  |
| `red_despues` | `network_after` | sí |
| `red_existente` | `existing_network` | sí |
| `red_existente_id` | `existing_network_id` |  |
| `red_id` | `network_id` | sí |
| `red_nombre` | `network_name` |  |
| `red_objetivo_id` | `target_network_id` | sí |
| `redes` | `networks` | sí |
| `redes_activas` | `active_networks` |  |
| `redes_procesados` | `networks_processed` | sí |
| `reemplaza` | `replaces` | sí |
| `reemplaza_a` | `replaces_id` |  |
| `reemplaza_red_id` | `replaces_network_id` | sí |
| `reemplazado_por` | `replaced_by_id` |  |
| `reemplazo` | `replacement` | sí |
| `reemplazo_id` | `replacement_id` | sí |
| `referencia` | `reference` | sí |
| `referencia_id` | `reference_id` | sí |
| `registrada_en` | `recorded_at` |  |
| `registros` | `records` | sí |
| `registros_insertados` | `records_inserted` | sí |
| `registros_no_cumplen` | `non_compliant_records` | sí |
| `regla` | `rule` | sí |
| `regla_caida` | `drop_rule` | sí |
| `regla_caida_critica` | `critical_drop_rule` | sí |
| `regla_caida_riesgo` | `risk_drop_rule` | sí |
| `regla_caudal` | `flow_rule` | sí |
| `regla_codigo` | `rule_code` | sí |
| `regla_hidrantes` | `hydrants_rule` | sí |
| `regla_presion_minima` | `minimum_pressure_rule` | sí |
| `reglas` | `rules` | sí |
| `reglas_avaladas` | `endorsed_rules` |  |
| `reglas_evaluadas` | `evaluated_rules` | sí |
| `reglas_no_evaluadas` | `rules_not_evaluated` | sí |
| `reglas_pendientes` | `pending_rules` | sí |
| `reglas_snapshot` | `rules_snapshot` |  |
| `reglas_version` | `rules_version` | sí |
| `reporte_id` | `report_id` | sí |
| `requiere_aprobacion` | `requires_approval` | sí |
| `requiere_crs` | `requires_crs` | sí |
| `requiere_frase` | `requires_phrase` |  |
| `requiere_puntos_control` | `requires_control_points` | sí |
| `residuos_m` | `residuals_m` | sí |
| `respaldo` | `backup` | sí |
| `respaldo_anterior` | `previous_backup` |  |
| `respetado` | `honored` | sí |
| `resultado` | `result` | sí |
| `resultados` | `results` |  |
| `resumen` | `summary` | sí |
| `resumen_cierre` | `closing_summary` |  |
| `resumen_resultados` | `results_summary` |  |
| `revocado_en` | `revoked_at` |  |
| `revocado_por` | `revoked_by` |  |
| `revocados` | `revoked` |  |
| `riesgo_alto` | `is_high_risk` | sí |
| `riesgo_score` | `risk_score` |  |
| `rmse_mca` | `rmse_mwc` |  |
| `rol` | `role` | sí |
| `rol_id` | `role_id` | sí |
| `rol_nombre` | `role_name` | sí |
| `roturas_historicas` | `past_breaks` |  |
| `rugosidad` | `roughness` | sí |
| `run_estado` | `run_status` |  |
| `ruta` | `path` |  |
| `ruta_archivo` | `file_path` | sí |
| `ruta_dataset` | `dataset_path` | sí |
| `ruta_scaler` | `scaler_path` | sí |
| `seccion` | `section` | sí |
| `sectores` | `sectors` | sí |
| `segmento` | `segment` | sí |
| `segundos` | `seconds` | sí |
| `segundos_analisis` | `analysis_seconds` | sí |
| `segundos_base` | `base_seconds` | sí |
| `segundos_cierre` | `shutdown_seconds` | sí |
| `segundos_restantes` | `remaining_seconds` |  |
| `segundos_tarea` | `task_seconds` | sí |
| `semilla` | `seed` | sí |
| `sensores` | `sensors` | sí |
| `sensores_suficientes` | `enough_sensors` |  |
| `separacion_max_m` | `max_spacing_m` | sí |
| `serie` | `series` |  |
| `sesgo_mca` | `bias_mwc` | sí |
| `sesion_revocada` | `session_revoked` | sí |
| `sesiones_revocadas` | `revoked_sessions` | sí |
| `severidad` | `severity` | sí |
| `sha256_anterior` | `previous_sha256` |  |
| `sha256_hash` | `sha256` | sí |
| `siguiente` | `next` |  |
| `simulacion` | `simulation` | sí |
| `simulacion_en` | `simulated_at` |  |
| `simulacion_error` | `simulation_error` |  |
| `simulacion_estado` | `simulation_status` |  |
| `simulacion_hora` | `simulation_hour` |  |
| `simulacion_id` | `simulation_id` | sí |
| `simulacion_modelo_sha256` | `simulation_model_sha256` |  |
| `simulacion_previa` | `prior_simulation` |  |
| `simulacion_prueba` | `test_simulation` | sí |
| `simulacion_supuestos` | `simulation_assumptions` |  |
| `simulacion_task_id` | `simulation_task_id` |  |
| `simulacion_timestamp` | `simulation_timestamp` |  |
| `simulado` | `simulated` |  |
| `simulado_en` | `simulated_at` |  |
| `sin_capacidad` | `without_capacity` | sí |
| `sin_comparar` | `not_compared` | sí |
| `sin_convergencia` | `not_converged` | sí |
| `sin_dato_de_limite` | `without_clamp_data` |  |
| `sin_datos` | `no_data` |  |
| `sin_mapa` | `without_map` |  |
| `sin_regla` | `without_rule` |  |
| `sin_resultado` | `without_result` | sí |
| `sin_servicio_por_diseno` | `without_service_by_design` | sí |
| `sin_servicio_por_presion_nula` | `without_service_zero_pressure` | sí |
| `sin_simulacion` | `without_simulation` |  |
| `sin_telemetria` | `without_telemetry` |  |
| `sin_validacion_confirmado` | `confirmed_without_validation` |  |
| `sobre_maximo` | `above_maximum` |  |
| `stumpy_anomalias_7d` | `stumpy_anomalies_7d` |  |
| `subidos` | `uploaded` | sí |
| `sugerencia` | `suggestion` |  |
| `sugerencias` | `suggestions` |  |
| `sugerir_demostracion` | `suggest_demo` | sí |
| `supuestos` | `assumptions` | sí |
| `supuestos_banda` | `band_assumptions` | sí |
| `tamano_bytes` | `size_bytes` |  |
| `tanques` | `tanks` | sí |
| `tarea_celery_id` | `celery_task_id` |  |
| `tareas` | `tasks` |  |
| `telefono` | `phone` |  |
| `telemetria_con_prueba` | `telemetry_with_test` |  |
| `telemetria_sensores` | `telemetry_sensors` |  |
| `telemetria_solo_prueba` | `telemetry_only_test` |  |
| `tendencia_por_hora` | `hourly_trend` |  |
| `teselas_version` | `tiles_version` |  |
| `texto` | `text` | sí |
| `texto_citado` | `quoted_text` | sí |
| `texto_linea` | `line_text` | sí |
| `texto_literal_cotejado` | `literal_text_checked` | sí |
| `tiempo` | `time` |  |
| `tiempo_segundos` | `elapsed_s` | sí |
| `tiempos` | `times` | sí |
| `tiene_certificado` | `has_certificate` |  |
| `tiene_firma` | `has_signature` |  |
| `tipo` | `type` | sí |
| `tipo_alerta` | `alert_type` | sí |
| `tipo_captura` | `capture_type` |  |
| `tipo_fuente` | `source_type` | sí |
| `tipo_nodo` | `node_type` | sí |
| `tipo_sensor` | `sensor_type` |  |
| `tipo_tarea` | `task_type` | sí |
| `tipo_valvula` | `valve_type` |  |
| `tipo_zona` | `zone_type` | sí |
| `tipos_validos` | `valid_types` |  |
| `titulo` | `title` |  |
| `token_semilla` | `token_seed` |  |
| `token_sha256_prefijo` | `token_sha256_prefix` | sí |
| `tolerancia` | `tolerance` | sí |
| `tolerancias` | `tolerances` | sí |
| `top_criticos` | `top_critical` | sí |
| `top_nodos_cambiados` | `top_changed_nodes` |  |
| `total_motor` | `engine_total` | sí |
| `total_nodos` | `total_nodes` | sí |
| `total_registros` | `total_records` | sí |
| `total_tarea` | `task_total` | sí |
| `total_tuberias` | `total_pipes` |  |
| `tramos_con_vertices` | `pipes_with_vertices` | sí |
| `tramos_excedidos` | `exceeded_stretches` | sí |
| `trazador` | `tracer` |  |
| `tuberia_id` | `pipe_id` | sí |
| `tuberias` | `pipes` | sí |
| `tuberias_con_geometria` | `pipes_with_geometry` | sí |
| `tuberias_segmento` | `segment_pipes` | sí |
| `ubicacion` | `location` | sí |
| `ultima_alerta` | `last_alert` |  |
| `ultima_auditoria` | `last_audit` |  |
| `ultima_carga_inp` | `last_inp_load` |  |
| `ultima_lectura` | `last_reading` |  |
| `ultima_prediccion` | `last_forecast` |  |
| `ultima_presion` | `last_pressure` | sí |
| `ultima_simulacion` | `last_simulation` |  |
| `ultima_validacion` | `last_validation` |  |
| `ultimo_acceso` | `last_access` |  |
| `ultimo_comando` | `last_command` |  |
| `ultimo_login` | `last_login` |  |
| `ultimo_mes` | `last_month` | sí |
| `ultimo_uso_en` | `last_used_at` |  |
| `umbral` | `threshold` | sí |
| `umbral_max` | `max_threshold` |  |
| `umbral_mca` | `threshold_mwc` | sí |
| `umbral_min` | `min_threshold` |  |
| `umbral_utilizado` | `threshold_used` |  |
| `umbrales` | `thresholds` |  |
| `umbrales_caida_m` | `drop_thresholds_m` | sí |
| `umbrales_validacion` | `validation_thresholds` |  |
| `unidad` | `unit` | sí |
| `unidad_original` | `original_unit` |  |
| `unidades` | `units` | sí |
| `unidades_caudal` | `flow_units` | sí |
| `unidades_inp` | `inp_units` | sí |
| `url_verificacion` | `verification_url` | sí |
| `usos` | `use_count` |  |
| `usuario` | `user` | sí |
| `usuario_id` | `user_id` | sí |
| `usuarios` | `users` | sí |
| `usuarios_afectados` | `affected_users` | sí |
| `usuarios_bajo_minimo_antes_del_proyecto` | `users_below_minimum_before_project` | sí |
| `usuarios_bajo_minimo_por_proyecto` | `users_below_minimum_due_to_project` | sí |
| `usuarios_existentes` | `existing_users` | sí |
| `usuarios_listados_de` | `users_listed_from` | sí |
| `validacion` | `validation` |  |
| `validado_en` | `validated_at` |  |
| `validado_en_campo` | `field_validated` | sí |
| `validado_por` | `validated_by` |  |
| `valido` | `is_valid` | sí |
| `valor` | `value` | sí |
| `valor_actual` | `current_value` |  |
| `valor_max` | `max_value` | sí |
| `valor_min` | `min_value` | sí |
| `valor_prom` | `mean_value` |  |
| `valores` | `values` | sí |
| `valvula_id` | `valve_id` | sí |
| `valvulas` | `valves` | sí |
| `valvulas_por_tipo` | `valves_by_type` | sí |
| `variacion_demanda_por_nivel` | `demand_variation_by_level` | sí |
| `variacion_m` | `variation_m` | sí |
| `variacion_neta` | `net_variation` | sí |
| `variacion_pct` | `variation_pct` | sí |
| `variacion_rugosidad_c` | `roughness_variation_c` | sí |
| `velocidad_max_ms` | `max_velocity_ms` | sí |
| `velocidad_ms` | `velocity_ms` |  |
| `vence_en` | `expires_at` | sí |
| `ventana` | `window` | sí |
| `ventana_dias` | `window_days` |  |
| `ventana_fin` | `window_end` |  |
| `ventana_inicio` | `window_start` | sí |
| `veredicto` | `verdict` | sí |
| `veredicto_automatico` | `automatic_verdict` | sí |
| `versiones` | `versions` |  |
| `vigencia` | `validity` |  |
| `vigente` | `is_current` |  |
| `ya_estaban` | `already_present` | sí |
| `zona` | `zone` | sí |
| `zona_cierre` | `shutdown_zone` | sí |
| `zona_horaria` | `time_zone` |  |
| `zonas_lejanas` | `far_zones` | sí |
