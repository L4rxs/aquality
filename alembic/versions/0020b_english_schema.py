# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""E0i2: tables, columns, views, functions, triggers, policies and object names in English (ADR 0018).

It only renames: no row is copied or rewritten, so signed documents and their SHA-256 stay
the same. Stored values and JSON keys are not translated. The names come from
``docs/arquitectura/GLOSARIO_ESQUEMA_INGLES.md``.

``RENAME`` does not reach names that PostgreSQL keeps as text, so this revision also:

- rewrites the body of every function (tables, columns, session variables);
- recreates the triggers that receive a table and a column as arguments;
- renames the default partitions, whose suffix the maintenance functions look for.

Map tiles keep their layer and attribute names (``mvt_nodos``, ``red_id``…) until ``E0i4``.

Every step stores in ``aq_schema_renames_0020b`` the SQL that undoes it, and ``downgrade()``
runs them backwards: it restores the names each installation really had, also those that
differ because it was created before Alembic. ``aq_nombres_red_f13`` and ``aq_renombres_f13``
belong to ``0016`` and ``0015`` and are not touched.
"""

from __future__ import annotations

import re
from typing import Any

from sqlalchemy import text

from alembic import op

revision = "0020b_english_schema"
down_revision = "0020a_flow_zones"
branch_labels = None
depends_on = None

TABLES = {
    "alertas": "alerts",
    "auditoria_corridas": "audit_runs",
    "auditoria_hallazgos": "audit_findings",
    "auditoria_proyectos": "audit_projects",
    "auditoria_reglas": "audit_rules",
    "avales_reglas": "rule_endorsements",
    "balance_hidrico": "water_balance",
    "bitacora_accesos": "access_logs",
    "calibraciones": "calibrations",
    "caudales_tuberia": "pipe_flows",
    "comandos_scada": "scada_commands",
    "confianza_nodo": "node_confidence",
    "configuracion_alertas": "alert_settings",
    "configuracion_calidad": "quality_settings",
    "cuadrillas": "crews",
    "datos_facturacion": "billing_data",
    "detecciones_anomalias": "anomaly_detections",
    "documentos_firmados": "signed_documents",
    "escenarios": "scenarios",
    "importaciones_red": "network_imports",
    "mediciones_campo": "field_measurements",
    "modelos_version": "model_versions",
    "modificaciones_escenario": "scenario_changes",
    "mvt_nodos": "mvt_nodes",
    "mvt_tuberias": "mvt_pipes",
    "nodos": "nodes",
    "nodos_ajustados": "adjusted_nodes",
    "ordenes": "field_orders",
    "organizaciones": "organizations",
    "patrones_demanda": "demand_patterns",
    "perfiles_profesionales": "professional_profiles",
    "planes_visita": "visit_plans",
    "planes_visita_enlaces": "visit_plan_links",
    "planes_visita_puntos": "visit_plan_points",
    "plantillas_reportes": "report_templates",
    "predicciones_demanda": "demand_forecasts",
    "redes": "networks",
    "reportes_generados": "generated_reports",
    "resultados_calidad": "quality_results",
    "resultados_escenario": "scenario_results",
    "resultados_simulacion": "simulation_results",
    "revocaciones_aval": "endorsement_revocations",
    "sectores_hidraulicos": "hydraulic_sectors",
    "simulaciones": "simulations",
    "tareas_async": "async_tasks",
    "telemetria_promedios": "telemetry_averages",
    "telemetria_raw": "telemetry_raw",
    "tuberias": "pipes",
    "usuarios": "users",
    "usuarios_redes": "user_networks",
    "vista_nodos_criticos": "critical_nodes_view",
    "vista_resumen_red": "network_summary_view",
    "vista_ultimos_resultados": "latest_results_view",
}

# A column has the same translation in every table
COLUMNS = {
    "acceso": "access",
    "accion": "action",
    "accion_sugerida": "suggested_action",
    "activa": "is_active",
    "activo": "is_active",
    "actualizado_en": "updated_at",
    "actualizado_por": "updated_by",
    "advertencia": "warning",
    "alerta_generada": "raised_alert",
    "alerta_id": "alert_id",
    "alerta_regulatoria": "regulatory_alert",
    "altitud_max_m": "max_altitude_m",
    "altitud_min_m": "min_altitude_m",
    "altitud_msnm": "altitude_masl",
    "analizado_en": "analyzed_at",
    "anio_instalacion": "installation_year",
    "anulado_en": "voided_at",
    "anulado_por": "voided_by",
    "aprobado_en": "approved_at",
    "aprobado_por": "approved_by",
    "archivo_inp": "inp_file",
    "archivo_inp_anterior": "previous_inp_file",
    "archivo_inp_candidato": "candidate_inp_file",
    "archivo_inp_escenario": "scenario_inp_file",
    "archivo_inp_respaldo_aprobacion": "approval_backup_inp_file",
    "archivo_nombre": "file_name",
    "archivo_ruta": "file_path",
    "archivo_sha256": "file_sha256",
    "articulo": "article",
    "atendida_en": "acknowledged_at",
    "atendida_por": "acknowledged_by",
    "aval_id": "endorsement_id",
    "aval_reglas": "rule_endorsement",
    "avalado_en": "endorsed_at",
    "aviso_revision": "review_notice",
    "banda_max_mca": "band_max_mwc",
    "banda_min_mca": "band_min_mwc",
    "calibracion_id": "calibration_id",
    "calidad": "quality",
    "calidad_dato": "data_quality",
    "calidad_entrada": "initial_quality",
    "candidato_sha256": "candidate_sha256",
    "cargado_en": "loaded_at",
    "caudal_entrada": "inflow",
    "caudal_entrada_ls": "inflow_ls",
    "caudal_facturado_ls": "billed_flow_ls",
    "caudal_lps": "flow_lps",
    "caudal_perdido_ls": "lost_flow_ls",
    "cerrado_en": "closed_at",
    "cerrado_por": "closed_by",
    "certificado_expedido": "certificate_issued_on",
    "certificado_ruta": "certificate_path",
    "certificado_sha256": "certificate_sha256",
    "certificado_vence": "certificate_expires_on",
    "clave_objeto": "object_key",
    "cloro_dosis_entrada": "chlorine_inlet_dose",
    "cloro_max_admisible": "chlorine_max_allowed",
    "cloro_min_admisible": "chlorine_min_allowed",
    "cloro_residual": "residual_chlorine",
    "cmn_l_con_dia": "min_night_flow_l_conn_day",
    "codigo": "code",
    "completado_en": "completed_at",
    "conexion_id": "connection_id",
    "confianza_inicial": "initial_confidence",
    "confirmacion_texto": "confirmation_text",
    "confirmado_en": "confirmed_at",
    "consentimiento_en": "consented_at",
    "consigna": "setpoint",
    "constante_decaimiento": "decay_constant",
    "consumo_autorizado_pct": "authorized_consumption_pct",
    "consumo_m3": "consumption_m3",
    "contenido": "content",
    "contratista": "contractor",
    "creada_en": "created_at",
    "creado_en": "created_at",
    "creado_por": "created_by",
    "crs_detectado": "detected_crs",
    "crs_origen": "source_crs",
    "cuadrilla_id": "crew_id",
    "cumple_norma": "is_compliant",
    "datos_render": "render_data",
    "debe_cambiar_password": "must_change_password",
    "declaracion": "statement",
    "delta_max_negativo": "max_negative_delta",
    "delta_mca": "delta_mwc",
    "demanda": "demand",
    "demanda_antes": "demand_before",
    "demanda_base": "base_demand",
    "demanda_despues": "demand_after",
    "demanda_existente": "existing_demand",
    "demanda_patron": "demand_pattern",
    "demanda_predicha": "forecast_demand",
    "densidad_hab_ha": "density_pop_ha",
    "departamento": "department",
    "desactivado_en": "deactivated_at",
    "desactivado_por": "deactivated_by",
    "descripcion": "description",
    "detalle": "detail",
    "diagnostico": "diagnosis",
    "diametro_hidrante_mm": "hydrant_diameter_mm",
    "diametro_mm": "diameter_mm",
    "diametro_pulgadas": "diameter_in",
    "distancia_hidrantes_m": "hydrant_spacing_m",
    "distancia_nodo_m": "node_distance_m",
    "dotacion_neta": "net_supply_rate",
    "duracion_horas": "duration_hours",
    "edad_agua": "water_age",
    "edad_agua_horas": "water_age_hours",
    "edad_agua_max_horas": "max_water_age_hours",
    "ejecutada_en": "executed_at",
    "ejecutado_en": "executed_at",
    "ejecutado_por": "executed_by",
    "elemento_id": "element_id",
    "elemento_tipo": "element_type",
    "elevacion": "elevation",
    "empalmes": "connections",
    "enviar_email": "send_email",
    "enviar_sms": "send_sms",
    "error_mensaje": "error_message",
    "error_porcentual": "error_pct",
    "es_demostracion": "is_demo",
    "escenario": "scenario",
    "escenario_id": "scenario_id",
    "escenario_temporal_id": "temporary_scenario_id",
    "escenarios": "scenarios",
    "estado": "status",
    "estado_confirmacion": "confirmation_status",
    "estado_inicial": "initial_status",
    "estado_presion": "pressure_status",
    "estado_solicitado": "requested_status",
    "etiqueta": "tag",
    "excepcion": "exception",
    "exito": "succeeded",
    "factor_aplicado": "applied_factor",
    "factor_calculado": "computed_factor",
    "factor_promedio": "mean_factor",
    "fecha": "logged_at",
    "fecha_hora": "measured_at",
    "fecha_visita": "visit_date",
    "finalidad_version": "purpose_version",
    "firma_ruta": "signature_path",
    "firma_sha256": "signature_sha256",
    "firma_tipo": "signature_type",
    "firmado_en": "signed_at",
    "firmante": "signer",
    "firmante_id": "signer_id",
    "formato": "format",
    "formula_perdidas": "headloss_formula",
    "foto_url": "photo_url",
    "fue_limitado": "was_clamped",
    "fuente": "source",
    "generado_en": "generated_at",
    "geojson_red": "network_geojson",
    "geom_captura": "capture_geom",
    "georreferencia": "georeference",
    "habilitado": "is_enabled",
    "hora": "hour",
    "hora_referencia": "reference_hour",
    "hora_simulacion": "simulation_hour",
    "horizonte_horas": "horizon_hours",
    "huella_contenido": "content_hash",
    "huella_firma": "signature_hash",
    "huella_sha256": "fingerprint_sha256",
    "ianc_pct": "nrw_pct",
    "id_visible": "public_id",
    "indicadores_snapshot": "indicators_snapshot",
    "informe": "report",
    "ingeniero": "engineer",
    "ingeniero_id": "engineer_id",
    "iniciado_en": "started_at",
    "iniciado_por": "started_by",
    "inicial": "is_initial",
    "instrumento": "instrument",
    "instrumento_codigo": "instrument_code",
    "intentos": "attempts",
    "interventor": "supervising_engineer",
    "justificacion": "justification",
    "latitud": "latitude",
    "leida_en": "read_at",
    "limite": "limit_value",
    "limite_s": "time_limit_s",
    "longitud": "longitude",
    "longitud_m": "length_m",
    "lote_id": "batch_id",
    "mae_antes": "mae_before",
    "mae_despues": "mae_after",
    "matricula": "license_number",
    "matricula_expedida": "license_issued_on",
    "medicion_id": "measurement_id",
    "mensaje": "message",
    "metrica": "metric",
    "metricas": "metrics",
    "modelo": "model",
    "modelo_aprobado_sha256": "approved_model_sha256",
    "modelo_version_id": "model_version_id",
    "modo_hidraulico": "hydraulic_mode",
    "motivo": "reason",
    "motivo_anulacion": "void_reason",
    "motivo_desactivacion": "deactivation_reason",
    "motivo_rechazo": "rejection_reason",
    "motivos": "reasons",
    "muestras": "samples",
    "n_nodos": "node_count",
    "n_tuberias": "pipe_count",
    "nivel": "level",
    "nivel_confianza": "confidence_level",
    "nivel_inicial": "initial_level",
    "nodo_entrada": "inlet_node",
    "nodo_epanet_id": "epanet_node_id",
    "nodo_fin": "end_node",
    "nodo_id": "node_id",
    "nodo_inicio": "start_node",
    "nodo_tipo": "node_type",
    "nodos": "nodes",
    "nodos_afectados": "affected_nodes",
    "nodos_ajustados": "adjusted_nodes",
    "nodos_presion_baja": "low_pressure_nodes",
    "nodos_simulados": "simulated_nodes",
    "nombre": "name",
    "nombre_archivo": "file_name",
    "nombre_completo": "full_name",
    "nombre_tarea": "task_name",
    "norma_referencia": "regulation_reference",
    "nota": "note",
    "notas": "notes",
    "notas_resultado": "result_notes",
    "numero": "number",
    "observaciones": "remarks",
    "operario_id": "field_worker_id",
    "orden": "sort_order",
    "organizacion_id": "organization_id",
    "origen": "origin",
    "padre_id": "parent_id",
    "parametro": "parameter",
    "parametros": "parameters",
    "pares_validados": "validated_pairs",
    "pdf_base_ruta": "base_pdf_path",
    "pdf_base_sha256": "base_pdf_sha256",
    "pdf_firmado_ruta": "signed_pdf_path",
    "pdf_firmado_sha256": "signed_pdf_sha256",
    "pdf_ruta": "pdf_path",
    "perdidas_aparentes_pct": "apparent_losses_pct",
    "perdidas_pct": "losses_pct",
    "perdidas_reales_pct": "real_losses_pct",
    "perfil_id": "profile_id",
    "periodo_ano": "period_year",
    "periodo_fin": "period_end",
    "periodo_inicio": "period_start",
    "periodo_mes": "period_month",
    "permisos": "permissions",
    "plan_visita_id": "visit_plan_id",
    "plantilla_id": "template_id",
    "poblacion": "population",
    "poblacion_diseno": "design_population",
    "poblacion_max": "max_population",
    "poblacion_min": "min_population",
    "presion": "pressure",
    "presion_base_mca": "base_pressure_mwc",
    "presion_delta_mca": "pressure_delta_mwc",
    "presion_esperada_mca": "expected_pressure_mwc",
    "presion_max": "max_pressure",
    "presion_max_estimada": "estimated_max_pressure",
    "presion_mca": "pressure_mwc",
    "presion_media_antes": "mean_pressure_before",
    "presion_media_despues": "mean_pressure_after",
    "presion_min": "min_pressure",
    "presion_min_estimada": "estimated_min_pressure",
    "presion_modificada_mca": "modified_pressure_mwc",
    "presion_promedio": "mean_pressure",
    "presion_referencia": "reference_pressure",
    "presion_simulada_mca": "simulated_pressure_mwc",
    "prioridad": "priority",
    "profesion": "profession",
    "progreso": "progress",
    "radio_empalme_m": "connection_radius_m",
    "recibido_en": "received_at",
    "recurso": "resource",
    "red_id": "network_id",
    "red_objetivo_id": "target_network_id",
    "reemplaza_a": "replaces_id",
    "reemplazado_por": "replaced_by_id",
    "referencia_id": "reference_id",
    "regla_codigo": "rule_code",
    "reglas": "rules",
    "reglas_snapshot": "rules_snapshot",
    "reglas_version": "rules_version",
    "resultado": "result",
    "resumen": "summary",
    "resumen_cierre": "closing_summary",
    "revocado_en": "revoked_at",
    "revocado_por": "revoked_by",
    "riesgo_alto": "is_high_risk",
    "riesgo_score": "risk_score",
    "rol_id": "role_id",
    "roturas_historicas": "past_breaks",
    "rugosidad": "roughness",
    "ruta_archivo": "file_path",
    "severidad": "severity",
    "sha256_hash": "sha256",
    "simulacion_en": "simulated_at",
    "simulacion_error": "simulation_error",
    "simulacion_estado": "simulation_status",
    "simulacion_hora": "simulation_hour",
    "simulacion_id": "simulation_id",
    "simulacion_modelo_sha256": "simulation_model_sha256",
    "simulacion_previa": "prior_simulation",
    "simulacion_supuestos": "simulation_assumptions",
    "simulacion_task_id": "simulation_task_id",
    "simulacion_timestamp": "simulation_timestamp",
    "simulado_en": "simulated_at",
    "supuestos_banda": "band_assumptions",
    "tamano_bytes": "size_bytes",
    "tarea_celery_id": "celery_task_id",
    "telefono": "phone",
    "teselas_version": "tiles_version",
    "texto_citado": "quoted_text",
    "texto_literal_cotejado": "literal_text_checked",
    "tipo": "type",
    "tipo_alerta": "alert_type",
    "tipo_captura": "capture_type",
    "tipo_fuente": "source_type",
    "tipo_sensor": "sensor_type",
    "tipo_tarea": "task_type",
    "tipo_valvula": "valve_type",
    "tipo_zona": "zone_type",
    "titulo": "title",
    "token_semilla": "token_seed",
    "tolerancias": "tolerances",
    "total_nodos": "total_nodes",
    "total_tuberias": "total_pipes",
    "trazador": "tracer",
    "tuberia_id": "pipe_id",
    "ultima_simulacion": "last_simulation",
    "ultima_validacion": "last_validation",
    "ultimo_acceso": "last_access",
    "ultimo_login": "last_login",
    "ultimo_uso_en": "last_used_at",
    "umbral": "threshold",
    "umbral_max": "max_threshold",
    "umbral_min": "min_threshold",
    "umbral_utilizado": "threshold_used",
    "unidad": "unit",
    "unidades_inp": "inp_units",
    "usos": "use_count",
    "usuario_id": "user_id",
    "validado_en": "validated_at",
    "validado_por": "validated_by",
    "valor": "value",
    "valor_actual": "current_value",
    "valor_max": "max_value",
    "valor_min": "min_value",
    "valor_prom": "mean_value",
    "valvula_id": "valve_id",
    "velocidad_ms": "velocity_ms",
    "vence_en": "expires_at",
    "ventana_fin": "window_end",
    "ventana_inicio": "window_start",
    "veredicto": "verdict",
    "veredicto_automatico": "automatic_verdict",
    "zona": "zone",
}

# Only for the names of indexes, constraints, triggers and policies, which abbreviate
OBJECT_WORDS = {
    "avales_reglas_inmutable": "rule_endorsements_immutable",
    "documentos_firmados_inmutable": "signed_documents_immutable",
    "modelos_version_inmutable": "model_versions_immutable",
    "revocaciones_aval_inmutable": "endorsement_revocations_immutable",
    "aq_completar_organizacion": "aq_fill_organization",
    "aq_aislamiento": "aq_isolation",
    "reportes_inmutables": "generated_reports_immutable",
    "municipio_id": "network_id",
    "municipios": "networks",
    "med_campo": "field_measurements",
    "telem_raw": "telemetry_raw",
    "telem_prom": "telemetry_averages",
    "res_esc": "scenario_results",
    "modif_escenario": "scenario_changes",
    "pred_demanda": "demand_forecasts",
    "det_anomalias": "anomaly_detections",
    "auditoria_corridas_huella": "audit_runs_fingerprint",
    "normativa_articulo": "regulation_article",
    "criterio_justificado": "criterion_justified",
    "certificado_fechas": "certificate_dates",
    "no_autovalidado": "not_self_validated",
    "no_autodesactivado": "not_self_deactivated",
    "anulado_motivo": "voided_reason",
    "firmado_completo": "signed_complete",
    "pdefecto": "pdefault",
    "pdefect": "pdefault",
    "balance": "water_balance",
    "resultados": "simulation_results",
    "facturacion": "billing_data",
    "sectores": "hydraulic_sectors",
    "telemetria": "telemetry_averages",
    "perfiles": "professional_profiles",
    "perfil": "professional_profiles",
    "confianza": "node_confidence",
    "doc": "signed_documents",
    "conexion": "connection",
    "periodo": "period",
    "ventana": "window",
    "validado": "validated",
    "usuario": "user",
    "nodo": "node",
    "mun": "network",
    "cal": "calibration",
    "lote": "batch",
    "logger": "logger",
    "ref": "reference",
    "organizacion": "organization",
    "valvula": "valve",
    "accion": "action",
    "huella": "hash",
    "reporte": "generated_reports",
    "ano": "year",
}

PARTITIONED = ("resultados_simulacion", "telemetria_raw", "mediciones_campo")

_TILE_FILTER = """(
           CASE WHEN query->>'red' IS NOT NULL THEN {a}.network_id = (query->>'red')::integer
                ELSE {a}.network_id IN (SELECT r.id FROM networks r WHERE r.organization_id = (query->>'org')::integer)
           END)"""

# Old signature → (new name, definition). Those with arguments are dropped and created again:
# PostgreSQL does not rename an argument. ``network_min_pressure`` keeps the name of its own
# because two views depend on it.
FUNCTIONS = {
    "aq_org_actual()": (
        "aq_current_org",
        """
CREATE OR REPLACE FUNCTION public.aq_current_org() RETURNS integer LANGUAGE sql STABLE PARALLEL SAFE AS $$
    SELECT NULLIF(current_setting('app.org_id', true), '')::integer
$$""",
    ),
    "aq_usuario_actual()": (
        "aq_current_user",
        """
CREATE OR REPLACE FUNCTION public.aq_current_user() RETURNS integer LANGUAGE sql STABLE PARALLEL SAFE AS $$
    SELECT NULLIF(current_setting('app.user_id', true), '')::integer
$$""",
    ),
    "aq_org_unica()": (
        "aq_single_org",
        """
CREATE OR REPLACE FUNCTION public.aq_single_org() RETURNS integer LANGUAGE sql STABLE SECURITY DEFINER
    SET search_path = public, pg_temp AS $$
    SELECT CASE WHEN count(*) = 1 THEN min(id) END FROM organizations
$$""",
    ),
    "aq_redes_visibles()": (
        "aq_visible_networks",
        """
CREATE OR REPLACE FUNCTION public.aq_visible_networks() RETURNS integer[] LANGUAGE sql STABLE SECURITY DEFINER
    SET search_path = public, pg_temp AS $$
    SELECT COALESCE(array_agg(n.id ORDER BY n.id), '{}')
      FROM networks n
     WHERE n.organization_id = aq_current_org()
       AND (NOT EXISTS (SELECT 1 FROM user_networks un WHERE un.user_id = aq_current_user())
            OR n.id IN (SELECT un.network_id FROM user_networks un WHERE un.user_id = aq_current_user()))
$$""",
    ),
    "aq_usuario_limitado()": (
        "aq_restricted_user",
        """
CREATE OR REPLACE FUNCTION public.aq_restricted_user() RETURNS boolean LANGUAGE sql STABLE SECURITY DEFINER
    SET search_path = public, pg_temp AS $$
    SELECT EXISTS (SELECT 1 FROM user_networks WHERE user_id = aq_current_user())
$$""",
    ),
    "aq_codigos_red_ocupados(text)": (
        "aq_taken_network_codes",
        """
CREATE FUNCTION public.aq_taken_network_codes(prefix text) RETURNS SETOF text LANGUAGE sql STABLE SECURITY DEFINER
    SET search_path = public, pg_temp AS $$
    SELECT code FROM networks WHERE left(code, length(prefix)) = prefix
$$""",
    ),
    "aq_completar_organizacion()": (
        "aq_fill_organization",
        """
CREATE OR REPLACE FUNCTION public.aq_fill_organization() RETURNS trigger LANGUAGE plpgsql SECURITY DEFINER
    SET search_path = public, pg_temp AS $$
DECLARE
    v integer;
BEGIN
    IF NEW.organization_id IS NOT NULL THEN
        RETURN NEW;
    END IF;
    v := aq_current_org();
    -- TG_ARGV: column of NEW, parent table and 'org' (the parent has organization_id) or
    -- 'network' (the parent belongs to a network)
    IF v IS NULL AND TG_NARGS = 3 THEN
        IF TG_ARGV[2] = 'network' THEN
            EXECUTE format('SELECT n.organization_id FROM %I p JOIN networks n ON n.id = p.network_id '
                           'WHERE p.id = ($1).%I', TG_ARGV[1], TG_ARGV[0]) INTO v USING NEW;
        ELSE
            EXECUTE format('SELECT organization_id FROM %I WHERE id = ($1).%I', TG_ARGV[1], TG_ARGV[0])
               INTO v USING NEW;
        END IF;
    END IF;
    NEW.organization_id := COALESCE(v, aq_single_org());
    RETURN NEW;
END $$""",
    ),
    "aq_otorgar_rls()": (
        "aq_grant_rls",
        """
CREATE OR REPLACE FUNCTION public.aq_grant_rls() RETURNS void LANGUAGE plpgsql AS $$
DECLARE
    r record;
BEGIN
    EXECUTE 'GRANT USAGE ON SCHEMA public TO aquality_rls';
    FOR r IN SELECT c.relname, c.relkind, c.relispartition FROM pg_class c
              WHERE c.relnamespace = 'public'::regnamespace AND c.relkind IN ('r', 'p', 'v', 'S')
                AND c.relname NOT IN ('alembic_version', 'spatial_ref_sys')
                AND left(c.relname, 3) <> 'aq_'  -- records of the migrations
                AND NOT EXISTS (SELECT 1 FROM pg_depend d WHERE d.classid = 'pg_class'::regclass
                                   AND d.objid = c.oid AND d.deptype = 'e') LOOP
        IF r.relispartition THEN
            -- Only through the parent, which has the policies; RLS without policies as a backstop
            EXECUTE format('REVOKE ALL ON public.%I FROM aquality_rls', r.relname);
            EXECUTE format('ALTER TABLE public.%I ENABLE ROW LEVEL SECURITY', r.relname);
        ELSIF r.relkind = 'S' THEN
            EXECUTE format('GRANT USAGE, SELECT, UPDATE ON SEQUENCE public.%I TO aquality_rls', r.relname);
        ELSIF r.relkind = 'v' THEN
            EXECUTE format('GRANT SELECT ON public.%I TO aquality_rls', r.relname);
        ELSE
            EXECUTE format('GRANT SELECT, INSERT, UPDATE, DELETE ON public.%I TO aquality_rls', r.relname);
        END IF;
    END LOOP;
    EXECUTE 'GRANT SELECT ON public.spatial_ref_sys TO aquality_rls';
    -- Temporary tables of the COPY loads (api.core.copia)
    EXECUTE format('GRANT TEMPORARY ON DATABASE %I TO aquality_rls', current_database());
END $$""",
    ),
    "aq_particion_columna(regclass)": (
        "aq_partition_column",
        """
CREATE FUNCTION public.aq_partition_column(p_table regclass) RETURNS text LANGUAGE sql STABLE AS $$
    SELECT a.attname::text
      FROM pg_partitioned_table pt
      JOIN pg_attribute a ON a.attrelid = pt.partrelid AND a.attnum = pt.partattrs[0]
     WHERE pt.partrelid = p_table
$$""",
    ),
    "aq_asegurar_particion_mes(text, date)": (
        "aq_ensure_month_partition",
        """
CREATE FUNCTION public.aq_ensure_month_partition(p_table text, p_month date) RETURNS boolean LANGUAGE plpgsql AS $$
DECLARE
    v_month date := date_trunc('month', p_month)::date;
    v_name text := p_table || '_p' || to_char(date_trunc('month', p_month), 'YYYYMM');
    v_default text := p_table || '_pdefault';
    v_from timestamptz := v_month::timestamp AT TIME ZONE 'UTC';
    v_to timestamptz := (v_month + interval '1 month')::timestamp AT TIME ZONE 'UTC';
    v_col text;
BEGIN
    IF to_regclass(format('public.%I', v_name)) IS NOT NULL THEN
        RETURN false;
    END IF;
    v_col := public.aq_partition_column(format('public.%I', p_table)::regclass);
    IF v_col IS NULL THEN
        RAISE EXCEPTION 'La tabla % no está particionada', p_table;
    END IF;
    -- A loose table and ATTACH: it locks the parent less than CREATE TABLE … PARTITION OF and
    -- lets the rows of that month leave the default partition first.
    EXECUTE format(
        'CREATE TABLE public.%I (LIKE public.%I INCLUDING DEFAULTS INCLUDING CONSTRAINTS '
        'INCLUDING STORAGE INCLUDING COMPRESSION)', v_name, p_table);
    IF to_regclass(format('public.%I', v_default)) IS NOT NULL THEN
        EXECUTE format(
            'WITH moved AS (DELETE FROM public.%I WHERE %I >= $1 AND %I < $2 RETURNING *) '
            'INSERT INTO public.%I SELECT * FROM moved', v_default, v_col, v_col, v_name)
            USING v_from, v_to;
    END IF;
    EXECUTE format('ALTER TABLE public.%I ATTACH PARTITION public.%I FOR VALUES FROM (%L) TO (%L)',
                   p_table, v_name, v_from, v_to);
    RETURN true;
END $$""",
    ),
    "aq_retener_particiones(text, integer)": (
        "aq_retain_partitions",
        """
CREATE FUNCTION public.aq_retain_partitions(p_table text, p_months integer) RETURNS integer LANGUAGE plpgsql AS $$
DECLARE
    v_cutoff date;
    v_col text;
    v_n integer := 0;
    r record;
BEGIN
    IF p_months IS NULL OR p_months < 1 THEN
        RAISE EXCEPTION 'La retención debe ser de al menos 1 mes (recibido %)', p_months;
    END IF;
    v_col := public.aq_partition_column(format('public.%I', p_table)::regclass);
    IF v_col IS NULL THEN
        RAISE EXCEPTION 'La tabla % no está particionada', p_table;
    END IF;
    -- The current month and the p_months full months before it are kept
    v_cutoff := (date_trunc('month', now() AT TIME ZONE 'UTC') - make_interval(months => p_months))::date;
    FOR r IN
        SELECT c.relname
          FROM pg_inherits i
          JOIN pg_class c ON c.oid = i.inhrelid
         WHERE i.inhparent = format('public.%I', p_table)::regclass
           AND c.relname ~ ('^' || p_table || '_p[0-9]{6}$')
           AND to_date(right(c.relname, 6), 'YYYYMM') < v_cutoff
         ORDER BY c.relname
    LOOP
        EXECUTE format('DROP TABLE public.%I', r.relname);
        v_n := v_n + 1;
    END LOOP;
    IF to_regclass(format('public.%I', p_table || '_pdefault')) IS NOT NULL THEN
        EXECUTE format('DELETE FROM public.%I WHERE %I < $1', p_table || '_pdefault', v_col)
            USING v_cutoff::timestamp AT TIME ZONE 'UTC';
    END IF;
    RETURN v_n;
END $$""",
    ),
    "presion_minima_red(integer)": (
        "network_min_pressure",
        """
CREATE OR REPLACE FUNCTION public.network_min_pressure(p_red_id integer) RETURNS numeric LANGUAGE sql STABLE AS $$
    SELECT r.min_value
      FROM networks n
      JOIN audit_rules r
        ON r.is_active AND r.parameter = 'presion' AND r.scenario = 'qmh' AND r.min_value IS NOT NULL
       AND (r.min_population IS NULL OR n.population >= r.min_population)
       AND (r.max_population IS NULL OR n.population <= r.max_population)
     WHERE n.id = p_red_id AND n.population IS NOT NULL
     ORDER BY r.min_value DESC
     LIMIT 1
$$""",
    ),
    "presion_maxima_estatica()": (
        "max_static_pressure",
        """
CREATE OR REPLACE FUNCTION public.max_static_pressure() RETURNS numeric LANGUAGE sql STABLE AS $$
    SELECT max_value FROM audit_rules WHERE code = 'P_MAX_EST' AND is_active
$$""",
    ),
    "avales_reglas_inmutable()": ("rule_endorsements_immutable", None),
    "revocaciones_aval_inmutable()": ("endorsement_revocations_immutable", None),
    "documentos_firmados_inmutable()": (
        "signed_documents_immutable",
        """
CREATE OR REPLACE FUNCTION public.signed_documents_immutable() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE
    voiding CONSTANT text[] := ARRAY['status', 'voided_by', 'voided_at', 'void_reason', 'replaced_by_id'];
BEGIN
    IF TG_OP = 'DELETE' THEN
        IF OLD.status <> 'pendiente_firma' THEN
            RAISE EXCEPTION 'documento_firmado_inmutable: un documento firmado o anulado no se borra'
                USING ERRCODE = 'check_violation';
        END IF;
        RETURN OLD;
    END IF;
    IF OLD.status = 'pendiente_firma' THEN
        RETURN NEW;
    END IF;
    IF OLD.status = 'firmado' AND NEW.status = 'anulado' AND to_jsonb(NEW) - voiding = to_jsonb(OLD) - voiding THEN
        RETURN NEW;
    END IF;
    RAISE EXCEPTION 'documento_firmado_inmutable: el documento % está %; solo se puede anular y reemplazar',
        OLD.id, OLD.status USING ERRCODE = 'check_violation';
END $$""",
    ),
    "modelos_version_inmutable()": (
        "model_versions_immutable",
        """
CREATE OR REPLACE FUNCTION public.model_versions_immutable() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF NEW.sha256 IS DISTINCT FROM OLD.sha256 OR NEW.network_id IS DISTINCT FROM OLD.network_id
       OR NEW.number IS DISTINCT FROM OLD.number
       OR NEW.origin IS DISTINCT FROM OLD.origin OR NEW.object_key IS DISTINCT FROM OLD.object_key
       OR NEW.created_at IS DISTINCT FROM OLD.created_at OR NEW.metrics IS DISTINCT FROM OLD.metrics
       OR NEW.size_bytes IS DISTINCT FROM OLD.size_bytes THEN
        RAISE EXCEPTION 'modelo_version_inmutable: una versión del modelo no se modifica'
            USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END $$""",
    ),
    "trg_prevent_mod_bloqueado()": (
        "trg_prevent_locked_change",
        """
CREATE OR REPLACE FUNCTION public.trg_prevent_locked_change() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF TG_OP = 'UPDATE' THEN
        IF OLD.status = 'bloqueado' AND NEW.status = 'bloqueado' THEN
            RAISE EXCEPTION 'Un reporte bloqueado es inmutable y no puede ser modificado';
        END IF;
    ELSIF TG_OP = 'DELETE' THEN
        IF OLD.status = 'bloqueado' THEN
            RAISE EXCEPTION 'Un reporte bloqueado es inmutable y no puede ser eliminado';
        END IF;
    END IF;
    RETURN COALESCE(NEW, OLD);
END $$""",
    ),
    "update_updated_at()": (
        "update_updated_at",
        """
CREATE OR REPLACE FUNCTION public.update_updated_at() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    NEW.updated_at = NOW();
    RETURN NEW;
END $$""",
    ),
    "mvt_red_nodos(integer, integer, integer, json)": (
        "mvt_network_nodes",
        f"""
CREATE OR REPLACE FUNCTION public.mvt_network_nodes(z integer, x integer, y integer, query json)
 RETURNS bytea LANGUAGE sql STABLE PARALLEL SAFE AS $$
    SELECT ST_AsMVT(t, 'mvt_nodos', 4096, 'geom')
      FROM (
        SELECT n.id, n.network_id AS red_id, n.type AS tipo, n.elevation AS elevacion, n.sector,
               CASE
                 WHEN upper(n.tag) ~ '(HIDRANTE|HYDRANT)' THEN 'hidrante'
                 WHEN upper(n.tag) ~ '(MACROMEDIDOR|MEDIDOR|METER)' THEN 'medidor'
                 WHEN upper(n.tag) ~ '(SENSOR|LOGGER)' THEN 'sensor'
               END AS elemento,
               ST_AsMVTGeom(ST_Transform(n.geom, 3857), ST_TileEnvelope(z, x, y), 4096, 64, true) AS geom
          FROM nodes n
         WHERE n.is_active = true
           AND n.geom IS NOT NULL
           AND {_TILE_FILTER.format(a="n")}
           AND n.geom && ST_Transform(ST_TileEnvelope(z, x, y, margin => 64.0 / 4096), 4326)
           AND (z >= 13 OR lower(n.type) IN ('tank', 'reservoir'))
      ) t
$$""",
    ),
    "mvt_red_tuberias(integer, integer, integer, json)": (
        "mvt_network_pipes",
        f"""
CREATE OR REPLACE FUNCTION public.mvt_network_pipes(z integer, x integer, y integer, query json)
 RETURNS bytea LANGUAGE sql STABLE PARALLEL SAFE AS $$
    SELECT ST_AsMVT(t, 'mvt_tuberias', 4096, 'geom')
      FROM (
        SELECT p.id, p.network_id AS red_id, p.type AS tipo, p.diameter_mm AS diametro_mm, p.material,
               p.past_breaks AS riesgo_score,
               p.installation_year AS anio_instalacion, p.valve_type AS tipo_valvula,
               p.initial_status AS estado_inicial, p.setpoint AS consigna,
               round(c.flow_lps::numeric, 2) AS caudal_lps,
               round(c.velocity_ms::numeric, 2) AS velocidad_ms,
               ST_AsMVTGeom(ST_Transform(p.geom, 3857), ST_TileEnvelope(z, x, y), 4096, 64, true) AS geom
          FROM pipes p
          LEFT JOIN pipe_flows c ON c.network_id = p.network_id AND c.pipe_id = p.id
         WHERE p.is_active = true
           AND p.geom IS NOT NULL
           AND {_TILE_FILTER.format(a="p")}
           AND p.geom && ST_Transform(ST_TileEnvelope(z, x, y, margin => 64.0 / 4096), 4326)
           AND (z >= 13 OR p.type = 'pump' OR query->>'todas' = '1'
                OR COALESCE(p.diameter_mm, 0) >= CASE WHEN z >= 11 THEN 150 ELSE 300 END)
      ) t
$$""",
    ),
}

_REGISTRY = """
CREATE TABLE aq_schema_renames_0020b (
    sort_order SERIAL PRIMARY KEY,
    undo TEXT NOT NULL
);
COMMENT ON TABLE aq_schema_renames_0020b IS
    'E0i2: cómo deshacer cada renombre de la revisión 0020b, del último al primero';
"""

_OWN = "NOT EXISTS (SELECT 1 FROM pg_depend d WHERE d.objid = {oid} AND d.deptype = 'e')"  # not from an extension
_KEEP = "('aq_nombres_red_f13', 'aq_renombres_f13', 'aq_schema_renames_0020b', 'alembic_version')"

_PHRASES = {**COLUMNS, **TABLES, **OBJECT_WORDS}
_LONGEST = max(p.count("_") + 1 for p in _PHRASES)


def english(name: str) -> str:
    """Name of an index, constraint, partition… with each known phrase translated, the longest first."""
    words, out, i = name.split("_"), [], 0
    while i < len(words):
        for size in range(min(_LONGEST, len(words) - i), 0, -1):
            phrase = "_".join(words[i : i + size])
            if phrase in _PHRASES:
                out.append(_PHRASES[phrase])
                i += size
                break
        else:
            out.append(words[i])
            i += 1
    # PostgreSQL cuts names at 63 bytes
    return "_".join(out)[:63]


def _q(name: str) -> str:
    return '"' + name.replace('"', '""') + '"'


def _rows(sql: str) -> list[tuple]:
    return [tuple(r) for r in op.get_bind().execute(text(sql.replace(":", "\\:")))]


def _do(sql: str, undo: str) -> None:
    # The driver runs both as they are: `%` and `:` belong to the SQL
    connection: Any = op.get_bind().connection.driver_connection
    connection.execute(sql)
    connection.execute("INSERT INTO aq_schema_renames_0020b (undo) VALUES (%s)", (undo,))


def _rename(prefix: str, old: str, new: str) -> None:
    """``prefix`` is the statement up to RENAME, with ``{}`` where the object's own name goes, if it does."""
    if old != new:
        _do(f"{prefix.format(_q(old))} TO {_q(new)}", f"{prefix.format(_q(new))} TO {_q(old)}")


def _rename_tables_and_columns() -> None:
    kinds = {"v": "VIEW", "r": "TABLE", "p": "TABLE"}
    for table, kind in _rows(f"""
        SELECT c.relname, c.relkind::text FROM pg_class c
         WHERE c.relnamespace = 'public'::regnamespace AND c.relkind IN ('r', 'p', 'v')
           AND c.relname NOT IN {_KEEP} AND {_OWN.format(oid="c.oid")}
         ORDER BY c.relispartition, c.relname
    """):
        new = TABLES.get(table) or english(table)
        _rename(f"ALTER {kinds[kind]} public.{{}} RENAME", table, new)
    # Partitions inherit the renames of their parent
    for table, kind, column in _rows(f"""
        SELECT c.relname, c.relkind::text, a.attname FROM pg_class c
          JOIN pg_attribute a ON a.attrelid = c.oid AND a.attnum > 0 AND NOT a.attisdropped
         WHERE c.relnamespace = 'public'::regnamespace AND c.relkind IN ('r', 'p', 'v') AND NOT c.relispartition
           AND c.relname NOT IN {_KEEP} AND {_OWN.format(oid="c.oid")}
         ORDER BY c.relname, a.attnum
    """):
        if column in COLUMNS:
            new = COLUMNS[column]
            prefix = f"ALTER {kinds[kind]} public.{_q(table)} RENAME COLUMN"
            _do(f"{prefix} {_q(column)} TO {_q(new)}", f"{prefix} {_q(new)} TO {_q(column)}")


def _rename_constraints() -> None:
    # Parents first: PostgreSQL renames CHECK and NOT NULL in their partitions too. The other
    # constraints of a partition have a name of their own.
    for partitions in (False, True):
        for table, name in _rows(f"""
            SELECT c.relname, k.conname FROM pg_constraint k JOIN pg_class c ON c.oid = k.conrelid
             WHERE k.connamespace = 'public'::regnamespace AND c.relispartition = {partitions}
               AND c.relname NOT IN {_KEEP} AND {_OWN.format(oid="c.oid")}
             ORDER BY c.relname, k.conname
        """):
            new = english(name)
            if new != name:
                prefix = f"ALTER TABLE public.{_q(table)} RENAME CONSTRAINT"
                _do(f"{prefix} {_q(name)} TO {_q(new)}", f"{prefix} {_q(new)} TO {_q(name)}")


def _rename_other_objects() -> None:
    for name, kind in _rows(f"""
        SELECT c.relname, CASE c.relkind WHEN 'S' THEN 'SEQUENCE' ELSE 'INDEX' END FROM pg_class c
          LEFT JOIN pg_index i ON i.indexrelid = c.oid
          LEFT JOIN pg_class t ON t.oid = i.indrelid
         WHERE c.relnamespace = 'public'::regnamespace AND c.relkind IN ('i', 'I', 'S') AND {_OWN.format(oid="c.oid")}
           AND COALESCE(t.relname, '') NOT IN {_KEEP} AND c.relname NOT LIKE 'aq\\_%'
         ORDER BY c.relname
    """):
        _rename(f"ALTER {kind} public.{{}} RENAME", name, english(name))
    for table, name in _rows("""
        SELECT c.relname, p.polname FROM pg_policy p JOIN pg_class c ON c.oid = p.polrelid
         WHERE c.relnamespace = 'public'::regnamespace ORDER BY 1, 2
    """):
        _rename(f"ALTER POLICY {{}} ON public.{_q(table)} RENAME", name, english(name))


def _translate_functions() -> None:
    for signature, (name, definition) in FUNCTIONS.items():
        rows = _rows(f"""
            SELECT pg_get_functiondef(p.oid), obj_description(p.oid, 'pg_proc'), pg_get_function_identity_arguments(p.oid)
              FROM pg_proc p WHERE p.oid = to_regprocedure('public.{signature}')
        """)
        ((old_definition, comment, _),) = rows
        old_name, arguments = signature.split("(", 1)
        new_signature = f"public.{name}({arguments}"
        replaces = definition is None or "CREATE OR REPLACE" in definition
        if replaces:
            rename = f"ALTER FUNCTION public.{signature} RENAME TO {name};\n" if name != old_name else ""
            back = f"ALTER FUNCTION {new_signature} RENAME TO {old_name};\n" if name != old_name else ""
            _do(rename + (definition or ""), back + old_definition)
        else:
            literal = "'" + (comment or "").replace("'", "''") + "'"
            _do(
                f"DROP FUNCTION public.{signature};\n{definition};\nCOMMENT ON FUNCTION {new_signature} IS {literal}",
                f"DROP FUNCTION {new_signature};\n{old_definition};\n"
                f"COMMENT ON FUNCTION public.{signature} IS {literal}",
            )


def _translate_triggers() -> None:
    kinds = {"org": "org", "red": "network"}
    for table, name, definition, function, arguments in _rows("""
        SELECT c.relname, t.tgname, pg_get_triggerdef(t.oid), p.proname,
               string_to_array(rtrim(encode(t.tgargs, 'escape'), '\\000'), '\\000')
          FROM pg_trigger t JOIN pg_class c ON c.oid = t.tgrelid JOIN pg_proc p ON p.oid = t.tgfoid
         WHERE NOT t.tgisinternal AND t.tgparentid = 0 AND c.relnamespace = 'public'::regnamespace
         ORDER BY 1, 2
    """):
        new = english(name)
        if function != "aq_fill_organization" or not any(arguments or []):
            _rename(f"ALTER TRIGGER {{}} ON public.{_q(table)} RENAME", name, new)
            continue
        column, parent, kind = arguments
        translated = (COLUMNS.get(column, column), TABLES.get(parent, parent), kinds[kind])
        drop = f"DROP TRIGGER {{}} ON public.{_q(table)};\n"
        _do(
            drop.format(_q(name)) + f"CREATE TRIGGER {_q(new)} BEFORE INSERT ON public.{_q(table)} FOR EACH ROW "
            "EXECUTE FUNCTION aq_fill_organization(" + ", ".join(f"'{a}'" for a in translated) + ")",
            drop.format(_q(new)) + definition,
        )


def upgrade() -> None:
    op.execute(_REGISTRY)
    # A function may name another one that this revision has not translated yet
    op.execute("SET LOCAL check_function_bodies = off")
    _rename_tables_and_columns()
    _rename_constraints()
    _rename_other_objects()
    _translate_functions()
    _translate_triggers()


def downgrade() -> None:
    op.execute("SET LOCAL check_function_bodies = off")
    op.execute("""
        DO $$
        DECLARE r record;
        BEGIN
            FOR r IN SELECT undo FROM aq_schema_renames_0020b ORDER BY sort_order DESC LOOP
                EXECUTE r.undo;
            END LOOP;
        END $$;
        DROP TABLE aq_schema_renames_0020b;
    """)
    # Months created while the names were in English
    for name in [n for (n,) in _rows("SELECT relname FROM pg_class WHERE relispartition ORDER BY 1")]:
        for table in PARTITIONED:
            if re.match(rf"{TABLES[table]}_p\d{{6}}", name):
                old = table + name.removeprefix(TABLES[table])
                op.execute(f"ALTER TABLE public.{_q(name)} RENAME TO {_q(old[:63])}")
