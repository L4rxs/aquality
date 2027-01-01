# Nombres de la base de datos y de la API: español → inglés

Contrato único para `E0i2` (base), `E0i3` (Python y API) y `E0i4` (interfaz). **La base ya usa los nombres en inglés** desde la revisión `0020b_english_schema`. Python los usa desde `E0i3`, y las rutas y las claves de los JSON desde `E0i4`; los nombres completos de la API, antes y ahora, están en [CORRESPONDENCIA_API_E0i4.md](CORRESPONDENCIA_API_E0i4.md). Los JSON ya guardados conservan sus claves en español y se traducen al responder (`src/api/core/stored_json.py`). Los términos sueltos están en [GLOSARIO_CODIGO_INGLES.md](GLOSARIO_CODIGO_INGLES.md); la decisión, en [ADR 0018](../adr/0018-codigo-y-esquema-en-ingles.md).

`tests/test_schema_glossary.py` compara estas tablas con la base: falla si una tabla, columna o función no aparece, si sobra una, o si dos nombres se traducen igual. Una migración que agregue nombres los agrega también aquí, con «sin cambio».

## Reglas

- Una columna se traduce igual en todas las tablas.
- `mca` (metros de columna de agua) pasa a `mwc`. `ianc` pasa a `nrw` (agua no contabilizada).
- **Los valores guardados no se traducen** (`'pendiente'`, `'APROBADO'`, los roles `gerencia` o `ingeniero`, los códigos de reglas): forman parte de documentos firmados y de lo que ve el usuario. Lo mismo vale para las claves dentro de los JSON ya firmados.
- Índices, restricciones, secuencias, disparadores y políticas siguen el nombre de su tabla y sus columnas.
- `aq_nombres_red_f13` y `aq_renombres_f13` son registros de las migraciones `0016` y `0015`, y su `downgrade` los lee: no se tocan. Las columnas `red` y `nombre` de la primera, y `orden`, `clase`, `tabla`, `viejo` y `nuevo` de la segunda, tampoco cambian. `aq_schema_renames_0020b` guarda cómo deshacer cada renombre de `E0i2`.
- `network_min_pressure(p_red_id)` conserva el nombre de su argumento: dos vistas dependen de la función y PostgreSQL no deja cambiarlo sin borrarlas.
- `ordenes` pasa a `field_orders`, no a `work_orders`: ese nombre está reservado para las órdenes de trabajo de `E5`.

## Tablas y vistas

| Hoy | En inglés |
| --- | --- |
| `agent_ledger` | sin cambio |
| `agent_ledger_heads` | sin cambio |
| `alertas` | `alerts` |
| `aq_access_log_head` | sin cambio |
| `aq_nombres_red_f13` | sin cambio |
| `aq_renombres_f13` | sin cambio |
| `aq_rls_permissions` | sin cambio |
| `aq_schema_renames_0020b` | sin cambio |
| `assistant_approvals` | sin cambio |
| `assistant_messages` | sin cambio |
| `assistant_sessions` | sin cambio |
| `assistant_settings` | sin cambio |
| `auditoria_corridas` | `audit_runs` |
| `auditoria_hallazgos` | `audit_findings` |
| `auditoria_proyectos` | `audit_projects` |
| `auditoria_reglas` | `audit_rules` |
| `avales_reglas` | `rule_endorsements` |
| `balance_hidrico` | `water_balance` |
| `bitacora_accesos` | `access_logs` |
| `calibraciones` | `calibrations` |
| `caudales_tuberia` | `pipe_flows` |
| `comandos_scada` | `scada_commands` |
| `confianza_nodo` | `node_confidence` |
| `configuracion_alertas` | `alert_settings` |
| `configuracion_calidad` | `quality_settings` |
| `cuadrillas` | `crews` |
| `cuentas_servicio` | `service_accounts` |
| `datos_facturacion` | `billing_data` |
| `detecciones_anomalias` | `anomaly_detections` |
| `documentos_firmados` | `signed_documents` |
| `escenarios` | `scenarios` |
| `flow_zone_meters` | sin cambio |
| `flow_zones` | sin cambio |
| `forecast_runs` | sin cambio |
| `importaciones_red` | `network_imports` |
| `ipuf_balances` | sin cambio |
| `mediciones_campo` | `field_measurements` |
| `modelos_version` | `model_versions` |
| `modificaciones_escenario` | `scenario_changes` |
| `mv_alertas_por_tipo_semana` | `mv_alerts_weekly` |
| `mv_calidad_agua_resumen` | `mv_water_quality_weekly` |
| `mv_consumo_facturado_mensual` | `mv_billed_consumption_monthly` |
| `mv_ianc_por_sector_diario` | `mv_network_nrw_daily` |
| `mv_kpis_diarios_por_red` | `mv_network_pressure_daily` |
| `mv_riesgo_tuberias` | `mv_network_pipes` |
| `mvt_nodos` | `mvt_nodes` |
| `mvt_tuberias` | `mvt_pipes` |
| `night_flows` | sin cambio |
| `calibration_roughness_groups` | sin cambio |
| `nodos` | `nodes` |
| `nodos_ajustados` | `adjusted_nodes` |
| `ordenes` | `field_orders` |
| `organizaciones` | `organizations` |
| `patrones_demanda` | `demand_patterns` |
| `perfiles_profesionales` | `professional_profiles` |
| `planes_visita` | `visit_plans` |
| `planes_visita_enlaces` | `visit_plan_links` |
| `planes_visita_puntos` | `visit_plan_points` |
| `plantillas_reportes` | `report_templates` |
| `predicciones_demanda` | `demand_forecasts` |
| `redes` | `networks` |
| `reportes_generados` | `generated_reports` |
| `resultados_calidad` | `quality_results` |
| `resultados_escenario` | `scenario_results` |
| `resultados_simulacion` | `simulation_results` |
| `revocaciones_aval` | `endorsement_revocations` |
| `roles` | sin cambio |
| `sectores_hidraulicos` | `hydraulic_sectors` |
| `simulaciones` | `simulations` |
| `tareas_async` | `async_tasks` |
| `telemetria_promedios` | `telemetry_averages` |
| `telemetria_raw` | `telemetry_raw` |
| `tuberias` | `pipes` |
| `usuarios` | `users` |
| `usuarios_redes` | `user_networks` |
| `vista_nodos_criticos` | `critical_nodes_view` |
| `vista_resumen_red` | `network_summary_view` |
| `vista_ultimos_resultados` | `latest_results_view` |

## Columnas

| Hoy | En inglés |
| --- | --- |
| `acceso` | `access` |
| `accion` | `action` |
| `accion_sugerida` | `suggested_action` |
| `activa` | `is_active` |
| `activo` | `is_active` |
| `actualizado_en` | `updated_at` |
| `actualizado_por` | `updated_by` |
| `advertencia` | `warning` |
| `alerta_generada` | `raised_alert` |
| `alerta_id` | `alert_id` |
| `alerta_regulatoria` | `regulatory_alert` |
| `altitud_max_m` | `max_altitude_m` |
| `altitud_min_m` | `min_altitude_m` |
| `altitud_msnm` | `altitude_masl` |
| `analizado_en` | `analyzed_at` |
| `anio_instalacion` | `installation_year` |
| `anulado_en` | `voided_at` |
| `anulado_por` | `voided_by` |
| `aprobado_en` | `approved_at` |
| `aprobado_por` | `approved_by` |
| `archivo_inp` | `inp_file` |
| `archivo_inp_anterior` | `previous_inp_file` |
| `archivo_inp_candidato` | `candidate_inp_file` |
| `archivo_inp_escenario` | `scenario_inp_file` |
| `archivo_inp_respaldo_aprobacion` | `approval_backup_inp_file` |
| `archivo_nombre` | `file_name` |
| `archivo_ruta` | `file_path` |
| `archivo_sha256` | `file_sha256` |
| `articulo` | `article` |
| `atendida_en` | `acknowledged_at` |
| `atendida_por` | `acknowledged_by` |
| `aval_id` | `endorsement_id` |
| `aval_reglas` | `rule_endorsement` |
| `avalado_en` | `endorsed_at` |
| `aviso_revision` | `review_notice` |
| `banda_max_mca` | `band_max_mwc` |
| `banda_min_mca` | `band_min_mwc` |
| `calibracion_id` | `calibration_id` |
| `calidad` | `quality` |
| `calidad_dato` | `data_quality` |
| `calidad_entrada` | `initial_quality` |
| `candidato_sha256` | `candidate_sha256` |
| `cargado_en` | `loaded_at` |
| `caudal_entrada` | `inflow` |
| `caudal_entrada_ls` | `inflow_ls` |
| `caudal_facturado_ls` | `billed_flow_ls` |
| `caudal_lps` | `flow_lps` |
| `caudal_perdido_ls` | `lost_flow_ls` |
| `cerrado_en` | `closed_at` |
| `cerrado_por` | `closed_by` |
| `certificado_expedido` | `certificate_issued_on` |
| `certificado_ruta` | `certificate_path` |
| `certificado_sha256` | `certificate_sha256` |
| `certificado_vence` | `certificate_expires_on` |
| `clave_objeto` | `object_key` |
| `cloro_dosis_entrada` | `chlorine_inlet_dose` |
| `cloro_max_admisible` | `chlorine_max_allowed` |
| `cloro_min_admisible` | `chlorine_min_allowed` |
| `cloro_residual` | `residual_chlorine` |
| `cmn_l_con_dia` | `min_night_flow_l_conn_day` |
| `codigo` | `code` |
| `completado_en` | `completed_at` |
| `conexion_id` | `connection_id` |
| `confianza_inicial` | `initial_confidence` |
| `confirmacion_texto` | `confirmation_text` |
| `confirmado_en` | `confirmed_at` |
| `consentimiento_en` | `consented_at` |
| `consigna` | `setpoint` |
| `constante_decaimiento` | `decay_constant` |
| `consumo_autorizado_pct` | `authorized_consumption_pct` |
| `consumo_m3` | `consumption_m3` |
| `contenido` | `content` |
| `contratista` | `contractor` |
| `creada_en` | `created_at` |
| `creado_en` | `created_at` |
| `creado_por` | `created_by` |
| `crs_detectado` | `detected_crs` |
| `crs_origen` | `source_crs` |
| `cuadrilla_id` | `crew_id` |
| `cumple_norma` | `is_compliant` |
| `datos_render` | `render_data` |
| `debe_cambiar_password` | `must_change_password` |
| `declaracion` | `statement` |
| `delta_max_negativo` | `max_negative_delta` |
| `delta_mca` | `delta_mwc` |
| `demanda` | `demand` |
| `demanda_antes` | `demand_before` |
| `demanda_base` | `base_demand` |
| `demanda_despues` | `demand_after` |
| `demanda_existente` | `existing_demand` |
| `demanda_patron` | `demand_pattern` |
| `demanda_predicha` | `forecast_demand` |
| `densidad_hab_ha` | `density_pop_ha` |
| `departamento` | `department` |
| `desactivado_en` | `deactivated_at` |
| `desactivado_por` | `deactivated_by` |
| `descripcion` | `description` |
| `detalle` | `detail` |
| `diagnostico` | `diagnosis` |
| `diametro_hidrante_mm` | `hydrant_diameter_mm` |
| `diametro_mm` | `diameter_mm` |
| `diametro_pulgadas` | `diameter_in` |
| `distancia_hidrantes_m` | `hydrant_spacing_m` |
| `distancia_nodo_m` | `node_distance_m` |
| `dotacion_neta` | `net_supply_rate` |
| `duracion_horas` | `duration_hours` |
| `edad_agua` | `water_age` |
| `edad_agua_horas` | `water_age_hours` |
| `edad_agua_max_horas` | `max_water_age_hours` |
| `ejecutada_en` | `executed_at` |
| `ejecutado_en` | `executed_at` |
| `ejecutado_por` | `executed_by` |
| `elemento_id` | `element_id` |
| `elemento_tipo` | `element_type` |
| `elevacion` | `elevation` |
| `empalmes` | `connections` |
| `enviar_email` | `send_email` |
| `enviar_sms` | `send_sms` |
| `error_mensaje` | `error_message` |
| `error_porcentual` | `error_pct` |
| `es_demostracion` | `is_demo` |
| `escenario` | `scenario` |
| `escenario_id` | `scenario_id` |
| `escenario_temporal_id` | `temporary_scenario_id` |
| `escenarios` | `scenarios` |
| `estado` | `status` |
| `estado_confirmacion` | `confirmation_status` |
| `estado_inicial` | `initial_status` |
| `estado_presion` | `pressure_status` |
| `estado_solicitado` | `requested_status` |
| `etiqueta` | `tag` |
| `excepcion` | `exception` |
| `exito` | `succeeded` |
| `factor_aplicado` | `applied_factor` |
| `factor_calculado` | `computed_factor` |
| `factor_promedio` | `mean_factor` |
| `fecha` | `logged_at` |
| `fecha_hora` | `measured_at` |
| `fecha_visita` | `visit_date` |
| `finalidad_version` | `purpose_version` |
| `firma_ruta` | `signature_path` |
| `firma_sha256` | `signature_sha256` |
| `firma_tipo` | `signature_type` |
| `firmado_en` | `signed_at` |
| `firmante` | `signer` |
| `firmante_id` | `signer_id` |
| `formato` | `format` |
| `formula_perdidas` | `headloss_formula` |
| `foto_url` | `photo_url` |
| `fue_limitado` | `was_clamped` |
| `fuente` | `source` |
| `generado_en` | `generated_at` |
| `geojson_red` | `network_geojson` |
| `geom_captura` | `capture_geom` |
| `georreferencia` | `georeference` |
| `habilitado` | `is_enabled` |
| `hora` | `hour` |
| `hora_referencia` | `reference_hour` |
| `hora_simulacion` | `simulation_hour` |
| `horizonte_horas` | `horizon_hours` |
| `huella_contenido` | `content_hash` |
| `huella_firma` | `signature_hash` |
| `huella_sha256` | `fingerprint_sha256` |
| `ianc_pct` | `nrw_pct` |
| `id_visible` | `public_id` |
| `indicadores_snapshot` | `indicators_snapshot` |
| `informe` | `report` |
| `ingeniero` | `engineer` |
| `ingeniero_id` | `engineer_id` |
| `iniciado_en` | `started_at` |
| `iniciado_por` | `started_by` |
| `inicial` | `is_initial` |
| `instrumento` | `instrument` |
| `instrumento_codigo` | `instrument_code` |
| `intentos` | `attempts` |
| `interventor` | `supervising_engineer` |
| `justificacion` | `justification` |
| `latitud` | `latitude` |
| `leida_en` | `read_at` |
| `limite` | `limit_value` |
| `limite_s` | `time_limit_s` |
| `longitud` | `longitude` |
| `longitud_m` | `length_m` |
| `lote_id` | `batch_id` |
| `mae_antes` | `mae_before` |
| `mae_despues` | `mae_after` |
| `matricula` | `license_number` |
| `matricula_expedida` | `license_issued_on` |
| `medicion_id` | `measurement_id` |
| `mensaje` | `message` |
| `metrica` | `metric` |
| `metricas` | `metrics` |
| `modelo` | `model` |
| `modelo_aprobado_sha256` | `approved_model_sha256` |
| `modelo_version_id` | `model_version_id` |
| `modo_hidraulico` | `hydraulic_mode` |
| `motivo` | `reason` |
| `motivo_anulacion` | `void_reason` |
| `motivo_desactivacion` | `deactivation_reason` |
| `motivo_rechazo` | `rejection_reason` |
| `motivos` | `reasons` |
| `muestras` | `samples` |
| `n_nodos` | `node_count` |
| `n_tuberias` | `pipe_count` |
| `nivel` | `level` |
| `nivel_confianza` | `confidence_level` |
| `nivel_inicial` | `initial_level` |
| `nodo_entrada` | `inlet_node` |
| `nodo_epanet_id` | `epanet_node_id` |
| `nodo_fin` | `end_node` |
| `nodo_id` | `node_id` |
| `nodo_inicio` | `start_node` |
| `nodo_tipo` | `node_type` |
| `nodos` | `nodes` |
| `nodos_afectados` | `affected_nodes` |
| `nodos_ajustados` | `adjusted_nodes` |
| `nodos_presion_baja` | `low_pressure_nodes` |
| `nodos_simulados` | `simulated_nodes` |
| `nombre` | `name` |
| `nombre_archivo` | `file_name` |
| `nombre_completo` | `full_name` |
| `nombre_tarea` | `task_name` |
| `norma_referencia` | `regulation_reference` |
| `nota` | `note` |
| `notas` | `notes` |
| `notas_resultado` | `result_notes` |
| `numero` | `number` |
| `observaciones` | `remarks` |
| `operario_id` | `field_worker_id` |
| `orden` | `sort_order` |
| `organizacion_id` | `organization_id` |
| `origen` | `origin` |
| `padre_id` | `parent_id` |
| `parametro` | `parameter` |
| `parametros` | `parameters` |
| `pares_validados` | `validated_pairs` |
| `pdf_base_ruta` | `base_pdf_path` |
| `pdf_base_sha256` | `base_pdf_sha256` |
| `pdf_firmado_ruta` | `signed_pdf_path` |
| `pdf_firmado_sha256` | `signed_pdf_sha256` |
| `pdf_ruta` | `pdf_path` |
| `perdidas_aparentes_pct` | `apparent_losses_pct` |
| `perdidas_pct` | `losses_pct` |
| `perdidas_reales_pct` | `real_losses_pct` |
| `perfil_id` | `profile_id` |
| `periodo_ano` | `period_year` |
| `periodo_fin` | `period_end` |
| `periodo_inicio` | `period_start` |
| `periodo_mes` | `period_month` |
| `permisos` | `permissions` |
| `plan_visita_id` | `visit_plan_id` |
| `plantilla_id` | `template_id` |
| `poblacion` | `population` |
| `poblacion_diseno` | `design_population` |
| `poblacion_max` | `max_population` |
| `poblacion_min` | `min_population` |
| `presion` | `pressure` |
| `presion_base_mca` | `base_pressure_mwc` |
| `presion_delta_mca` | `pressure_delta_mwc` |
| `presion_esperada_mca` | `expected_pressure_mwc` |
| `presion_max` | `max_pressure` |
| `presion_max_estimada` | `estimated_max_pressure` |
| `presion_mca` | `pressure_mwc` |
| `presion_media_antes` | `mean_pressure_before` |
| `presion_media_despues` | `mean_pressure_after` |
| `presion_min` | `min_pressure` |
| `presion_min_estimada` | `estimated_min_pressure` |
| `presion_modificada_mca` | `modified_pressure_mwc` |
| `presion_promedio` | `mean_pressure` |
| `presion_referencia` | `reference_pressure` |
| `presion_simulada_mca` | `simulated_pressure_mwc` |
| `prioridad` | `priority` |
| `profesion` | `profession` |
| `progreso` | `progress` |
| `radio_empalme_m` | `connection_radius_m` |
| `recibido_en` | `received_at` |
| `recurso` | `resource` |
| `red_id` | `network_id` |
| `red_objetivo_id` | `target_network_id` |
| `reemplaza_a` | `replaces_id` |
| `reemplazado_por` | `replaced_by_id` |
| `referencia_id` | `reference_id` |
| `regla_codigo` | `rule_code` |
| `reglas` | `rules` |
| `reglas_snapshot` | `rules_snapshot` |
| `reglas_version` | `rules_version` |
| `resultado` | `result` |
| `resumen` | `summary` |
| `resumen_cierre` | `closing_summary` |
| `revocado_en` | `revoked_at` |
| `revocado_por` | `revoked_by` |
| `riesgo_alto` | `is_high_risk` |
| `riesgo_score` | `risk_score` |
| `rol_id` | `role_id` |
| `roturas_historicas` | `past_breaks` |
| `rugosidad` | `roughness` |
| `ruta_archivo` | `file_path` |
| `severidad` | `severity` |
| `sha256_hash` | `sha256` |
| `simulacion_en` | `simulated_at` |
| `simulacion_error` | `simulation_error` |
| `simulacion_estado` | `simulation_status` |
| `simulacion_hora` | `simulation_hour` |
| `simulacion_id` | `simulation_id` |
| `simulacion_modelo_sha256` | `simulation_model_sha256` |
| `simulacion_previa` | `prior_simulation` |
| `simulacion_supuestos` | `simulation_assumptions` |
| `simulacion_task_id` | `simulation_task_id` |
| `simulacion_timestamp` | `simulation_timestamp` |
| `simulado_en` | `simulated_at` |
| `supuestos_banda` | `band_assumptions` |
| `tamano_bytes` | `size_bytes` |
| `tarea_celery_id` | `celery_task_id` |
| `telefono` | `phone` |
| `teselas_version` | `tiles_version` |
| `texto_citado` | `quoted_text` |
| `texto_literal_cotejado` | `literal_text_checked` |
| `tipo` | `type` |
| `tipo_alerta` | `alert_type` |
| `tipo_captura` | `capture_type` |
| `tipo_fuente` | `source_type` |
| `tipo_sensor` | `sensor_type` |
| `tipo_tarea` | `task_type` |
| `tipo_valvula` | `valve_type` |
| `tipo_zona` | `zone_type` |
| `titulo` | `title` |
| `token_semilla` | `token_seed` |
| `tolerancias` | `tolerances` |
| `total_nodos` | `total_nodes` |
| `total_tuberias` | `total_pipes` |
| `trazador` | `tracer` |
| `tuberia_id` | `pipe_id` |
| `ultima_simulacion` | `last_simulation` |
| `ultima_validacion` | `last_validation` |
| `ultimo_acceso` | `last_access` |
| `ultimo_login` | `last_login` |
| `ultimo_uso_en` | `last_used_at` |
| `umbral` | `threshold` |
| `umbral_max` | `max_threshold` |
| `umbral_min` | `min_threshold` |
| `umbral_utilizado` | `threshold_used` |
| `unidad` | `unit` |
| `unidades_inp` | `inp_units` |
| `usos` | `use_count` |
| `usuario_id` | `user_id` |
| `validado_en` | `validated_at` |
| `validado_por` | `validated_by` |
| `valor` | `value` |
| `valor_actual` | `current_value` |
| `valor_max` | `max_value` |
| `valor_min` | `min_value` |
| `valor_prom` | `mean_value` |
| `valvula_id` | `valve_id` |
| `velocidad_ms` | `velocity_ms` |
| `vence_en` | `expires_at` |
| `ventana_fin` | `window_end` |
| `ventana_inicio` | `window_start` |
| `veredicto` | `verdict` |
| `veredicto_automatico` | `automatic_verdict` |
| `zona` | `zone` |

### Columnas que no cambian

`acknowledged_alerts`, `anomaly_score`, `answer`, `approval`, `arguments`, `assigned_at`, `average_inflow_ls`, `average_lost_flow_ls`, `average_nrw_pct`, `average_pressure_mwc`, `average_residual_chlorine_mg_l`, `base_calibration_id`, `baseline_mae`, `baseline_model`, `beats_baseline`, `billed_connections`, `billed_m3`, `billed_subscribers`, `bounding_box`, `chain_position`, `completed_at`, `computed_at`, `context_sha256`, `created_at`, `created_by`, `data_from`, `data_source`, `data_until`, `day`, `decade`, `decided_at`, `decision`, `direction`, `email`, `error`, `evaluated_results`, `evaluation`, `event_type`, `evidence`, `execution_id`, `factor`, `fingerprint_key`, `formula_version`, `geom`, `hashed_password`, `holdout_mae`, `holdout_pairs`, `id`, `idempotency_key`, `inflow_m3`, `inflow_source`, `inp_base_sha256`, `input_sha256`, `ip`, `ipuf`, `is_anomaly`, `is_at_limit`, `is_error`, `is_head`, `is_identifiable`, `k1`, `k2`, `last_fingerprint`, `last_position`, `lat`, `lon`, `low_pressure_junctions`, `mae`, `material`, `max_diameter_mm`, `max_factor`, `maximum_pressure_mwc`, `measured_hours`, `message_id`, `method`, `metrics`, `min_diameter_mm`, `min_factor`, `min_flow`, `min_flow_at`, `minimum_pressure_mwc`, `model_profile`, `month`, `multipliers`, `name`, `network_code`, `night`, `nit`, `node_id`, `non_compliant_pct`, `non_compliant_results`, `nrw_source`, `observation_count`, `observed_max`, `observed_min`, `output_sha256`, `pdf_sha256`, `permissions`, `pipe_count`, `pipe_id`, `pipes_with_breaks`, `plan_id`, `previous_fingerprint`, `project_id`, `question`, `question_sha256`, `random_seed`, `reading_interval_min`, `recorded_at`, `recorded_breaks`, `required_hours`, `required_pressure_mwc`, `resume_state`, `retention_days`, `revocation_reason`, `row_fingerprint`, `run_id`, `scopes`, `sector`, `sector_id`, `sensitivity_mwc`, `service_account_id`, `session_id`, `sha256`, `simulated_junctions`, `sources`, `supervisor`, `system_permissions`, `table_name`, `task_id`, `timestamp`, `token_prefix`, `token_sha256`, `tolerance_pct`, `tolerance_set_at`, `tolerance_set_by`, `tool_call_id`, `tool_name`, `tool_version`, `total_alerts`, `total_consumption_m3`, `total_length_km`, `undo`, `updated_at`, `used_at`, `username`, `validation_windows`, `verified_figures`, `version`, `version_num`, `versions`, `week`, `window_end_hour`, `window_start_hour`, `zone_id`

## Funciones

| Hoy | En inglés |
| --- | --- |
| `access_logs_chain` | sin cambio |
| `access_logs_immutable` | sin cambio |
| `agent_ledger_chain` | sin cambio |
| `agent_ledger_heads_immutable` | sin cambio |
| `agent_ledger_immutable` | sin cambio |
| `aq_access_log_fingerprint` | sin cambio |
| `aq_agent_ledger_canon` | sin cambio |
| `aq_agent_ledger_fingerprint` | sin cambio |
| `aq_agent_ledger_heads` | sin cambio |
| `aq_analyze_network_model` | sin cambio |
| `aq_asegurar_particion_mes` | `aq_ensure_month_partition` |
| `aq_codigos_red_ocupados` | `aq_taken_network_codes` |
| `aq_completar_organizacion` | `aq_fill_organization` |
| `aq_default_partition_rows` | sin cambio |
| `aq_grant_bi` | sin cambio |
| `aq_org_actual` | `aq_current_org` |
| `aq_org_unica` | `aq_single_org` |
| `aq_otorgar_rls` | `aq_grant_rls` |
| `aq_particion_columna` | `aq_partition_column` |
| `aq_redes_visibles` | `aq_visible_networks` |
| `aq_retener_particiones` | `aq_retain_partitions` |
| `aq_usuario_actual` | `aq_current_user` |
| `aq_usuario_limitado` | `aq_restricted_user` |
| `aq_verify_access_logs` | sin cambio |
| `assistant_approvals_guard` | sin cambio |
| `avales_reglas_inmutable` | `rule_endorsements_immutable` |
| `documentos_firmados_inmutable` | `signed_documents_immutable` |
| `modelos_version_inmutable` | `model_versions_immutable` |
| `mvt_red_nodos` | `mvt_network_nodes` |
| `mvt_red_tuberias` | `mvt_network_pipes` |
| `presion_maxima_estatica` | `max_static_pressure` |
| `presion_minima_red` | `network_min_pressure` |
| `revocaciones_aval_inmutable` | `endorsement_revocations_immutable` |
| `service_accounts_guard` | sin cambio |
| `trg_prevent_mod_bloqueado` | `trg_prevent_locked_change` |
| `update_updated_at` | sin cambio |

## Variables de sesión, rol y particiones

| Hoy | En inglés |
| --- | --- |
| `app.cuenta_servicio_id` | `app.service_account_id` |
| `app.organizacion_id` | `app.org_id` |
| `app.usuario_id` | `app.user_id` |
| `_pdefecto` | `_pdefault` |
| `_pAAAAMM` | sin cambio |
| `aquality_rls`, `aquality_app`, `grafana_bi` | sin cambio |

## Rutas de la API (`/api/v1/…`)

| Hoy | En inglés |
| --- | --- |
| `alertas` | `alerts` |
| `analytics` | sin cambio |
| `asistente` | `assistant` |
| `auditoria` | `audits` |
| `auth` | sin cambio |
| `balance` | `water-balance` |
| `calibracion` | `calibrations` |
| `calidad` | `quality` |
| `campo` | `field-measurements` |
| `contingency` | sin cambio |
| `cuentas-servicio` | `service-accounts` |
| `escenarios` | `scenarios` |
| `firmas` | `signatures` |
| `flow-zones` | sin cambio |
| `herramientas` | `tools` |
| `ia` | `ai` |
| `kpis` | sin cambio |
| `modules` | sin cambio |
| `overview` | sin cambio |
| `perfil-profesional` | `professional-profile` |
| `red` | `network-elements` |
| `redes` | `networks` |
| `registro-agente` | `agent-ledger` |
| `reportes` | `reports` |
| `scada` | sin cambio |
| `simulations` | sin cambio |
| `tareas` | `tasks` |
| `telemetria` | `telemetry` |
| `tiles` | sin cambio |
| `usuarios` | `users` |
| `visitas` | `visits` |

## Nombres de las fases que faltan

La guía técnica (`docs/horizonte/guia-tecnica/`) y el plan los citan en español. Al construirlos se usan estos:

| En la guía | En el código |
| --- | --- |
| `registro_agente` | `agent_ledger` |
| `borradores_agente` | `agent_drafts` |
| `asistente_*`, `agente_sesiones`, `agente_mensajes`, `agente_aprobaciones` | `assistant_sessions`, `assistant_messages`, `assistant_approvals`, `assistant_settings` |
| cola `agentes` | cola `agents` |
| `normas_*` | `regulations_*` |
| `ordenes_trabajo` | `work_orders` |
| `app.reautenticacion` | `app.reauthenticated` |
| `app.agente_ejecucion` | `app.agent_execution` |
| `0021_bitacora_inmutable`, `0022_bitacora_encadenada`, `0023_orden_registrada` | `0021_immutable_access_log`, `0022_chained_access_log`, `0023_recorded_order` |
| `aq_permisos_rls` (`tabla`, `permisos`, `motivo`) | `aq_rls_permissions` (`table_name`, `permissions`, `reason`) |
| `cadena_pos`, `hash_anterior`, `hash_fila` | `chain_position`, `previous_fingerprint`, `row_fingerprint` |
| `aq_hash_bitacora`, `aq_verificar_bitacora` | `aq_access_log_fingerprint`, `aq_verify_access_logs` |
| `registrada_en` | `recorded_at` |
| `0026_e1_pronostico` | `0026_forecast_runs` |
| `pronostico_corridas` (`fuente_datos`, `supera_base`, `versiones`, `semilla`) | `forecast_runs` (`data_source`, `beats_baseline`, `versions`, `random_seed`) |
| `predicciones_demanda.corrida_id` | `demand_forecasts.run_id` |
| `analitica/pronostico.py`, `analitica_tasks.py` (`programar_analitica`, `pronosticar_red`) | `analytics/forecast.py`, `analytics_tasks.py` (`schedule_forecasts`, `forecast_network`) |
| `/analitica/pronostico`, `/pronostico/corridas`, `/pronostico/ejecutar` | `/analytics/forecast`, `/forecast/runs`, `/forecast/execute` |
| `ANALITICA_HABILITADA` | `ANALYTICS_ENABLED` |
| `0027_e1_deteccion_mnf` | `0027_leak_detection` |
| `caudal_minimo_nocturno` (`serie_id`, `noche`) | `night_flows` (`node_id`, `night`) |
| `detecciones_anomalias` (`metodo`, `parametros`, `evidencia`) | `anomaly_detections` (`method`, `parameters`, `evidence`) |
| `analitica/deteccion.py`, `analitica/reglas.py`, `detectar_red` | `analytics/detection.py`, `analytics/rules.py`, `detect_network` |
| `/analitica/caudal-nocturno`, `/analitica/detecciones` | `/analytics/night-flow`, `/analytics/detections` |
| `0028_e1_rugosidad` | `0028_roughness_calibration` |
| `0029_e1_balance_ipuf` | `0029_ipuf_balance` |
| `balance_ipuf` (`fuente_entrada`, `cargado_por`, `reemplaza_id`) | `ipuf_balances` (`inflow_source`, `created_by`, `replaces_id`) |
| `analitica/balance_ipuf.py`, `/analitica/balance-ipuf` | `analytics/ipuf_balance.py`, `/analytics/ipuf-balance` |
| `calibraciones` (`tipo`, `calibracion_base_id`, `mae_reservados`, `pares_reservados`) | `calibrations` (`type`, `base_calibration_id`, `holdout_mae`, `holdout_pairs`) |
| `calibracion_grupos_rugosidad` (`n_tuberias`, `identificable`, `sensibilidad_m`) | `calibration_roughness_groups` (`pipe_count`, `is_identifiable`, `sensitivity_mwc`) |
| `analitica/rugosidad.py`, `run_rugosidad_pipeline` | `analytics/roughness.py` y `analytics/roughness_runs.py`, `run_roughness_pipeline` |
| `/calibracion/{id}/rugosidad`, `/calibracion/{id}/grupos` | `/calibrations/{id}/roughness`, `/calibrations/{id}/groups` |
| `/teselas`, `/analitica`, `/herramientas`, `/asistente` | `tiles`, `analytics`, `tools`, `assistant` |
| `/borradores`, `/normas`, `/ordenes-trabajo` | `drafts`, `regulations`, `work-orders` |

Herramientas del asistente: `simulate_network`, `analyze_shutdown`, `compute_confidence_band`, `audit_project`, `query_regulation`, `import_report`, `compare_field_data`, `telemetry_series`, `suggest_field_visits`, `verify_signature`, `compute_ipuf_balance` y `task_status`.
