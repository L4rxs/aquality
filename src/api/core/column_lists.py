# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""All the columns of a table, under the names the API publishes until ``E0i4`` (ADR 0018).

The database is in English and the JSON still in Spanish, so ``SELECT *`` would change the keys.
``tests/test_0020b_english_schema.py`` checks each list against the real table.
"""

from __future__ import annotations

_COLUMNS: dict[str, str] = {
    "audit_runs": (
        "id, project_id, status AS estado, task_id, hydraulic_mode AS modo_hidraulico, "
        "rules_snapshot AS reglas_snapshot, scenarios AS escenarios, summary AS resumen, verdict AS veredicto, "
        "fingerprint_sha256 AS huella_sha256, pdf_path AS pdf_ruta, pdf_sha256, error, "
        "started_by AS iniciado_por, started_at AS iniciado_en, completed_at AS completado_en, "
        "public_id AS id_visible, model_version_id AS modelo_version_id, organization_id AS organizacion_id, "
        "automatic_verdict AS veredicto_automatico, exception AS excepcion"
    ),
    "audit_projects": (
        "id, name AS nombre, type AS tipo, target_network_id AS red_objetivo_id, "
        "design_population AS poblacion_diseno, contractor AS contratista, supervising_engineer AS interventor, "
        "file_name AS archivo_nombre, file_sha256 AS archivo_sha256, file_path AS archivo_ruta, "
        "source_crs AS crs_origen, detected_crs AS crs_detectado, inp_units AS unidades_inp, "
        "headloss_formula AS formula_perdidas, node_count AS n_nodos, pipe_count AS n_tuberias, "
        "diagnosis AS diagnostico, network_geojson AS geojson_red, connections AS empalmes, "
        "connection_radius_m AS radio_empalme_m, status AS estado, created_by AS creado_por, "
        "created_at AS creado_en, zone AS zona, zone_type AS tipo_zona, "
        "hydrant_spacing_m AS distancia_hidrantes_m, net_supply_rate AS dotacion_neta, k1, k2, "
        "losses_pct AS perdidas_pct, altitude_masl AS altitud_msnm, hydrant_diameter_mm AS diametro_hidrante_mm, "
        "density_pop_ha AS densidad_hab_ha, existing_demand AS demanda_existente, "
        "organization_id AS organizacion_id"
    ),
    "audit_rules": (
        "id, code AS codigo, name AS nombre, regulation_reference AS norma_referencia, article AS articulo, "
        "parameter AS parametro, scenario AS escenario, min_value AS valor_min, max_value AS valor_max, "
        "unit AS unidad, min_population AS poblacion_min, max_population AS poblacion_max, "
        "confirmation_status AS estado_confirmacion, note AS nota, is_active AS activo, version, "
        "updated_by AS actualizado_por, updated_at AS actualizado_en, review_notice AS aviso_revision, "
        "source_type AS tipo_fuente, quoted_text AS texto_citado, literal_text_checked AS texto_literal_cotejado, "
        "justification AS justificacion, zone AS zona, min_altitude_m AS altitud_min_m, "
        "max_altitude_m AS altitud_max_m, tolerances AS tolerancias"
    ),
    "calibrations": (
        "id, network_id AS red_id, period_month AS periodo_mes, period_year AS periodo_ano, "
        "adjusted_nodes AS nodos_ajustados, mae_before AS mae_antes, mae_after AS mae_despues, "
        "mean_factor AS factor_promedio, status AS estado, previous_inp_file AS archivo_inp_anterior, "
        "executed_by AS ejecutado_por, created_at AS creado_en, completed_at AS completado_en, "
        "candidate_inp_file AS archivo_inp_candidato, inp_base_sha256, validated_pairs AS pares_validados, "
        "approved_by AS aprobado_por, approved_at AS aprobado_en, "
        "approval_backup_inp_file AS archivo_inp_respaldo_aprobacion, task_id, warning AS advertencia, "
        "candidate_sha256 AS candidato_sha256, approved_model_sha256 AS modelo_aprobado_sha256, "
        "confirmation_text AS confirmacion_texto, model_version_id AS modelo_version_id"
    ),
    "signed_documents": (
        "id, type AS tipo, reference_id AS referencia_id, title AS titulo, status AS estado, "
        "content_hash AS huella_contenido, render_data AS datos_render, base_pdf_path AS pdf_base_ruta, "
        "base_pdf_sha256 AS pdf_base_sha256, rules_version AS reglas_version, signer_id AS firmante_id, "
        "profile_id AS perfil_id, signer AS firmante, statement AS declaracion, rule_endorsement AS aval_reglas, "
        "signature_type AS firma_tipo, signature_hash AS huella_firma, signed_pdf_path AS pdf_firmado_ruta, "
        "signed_pdf_sha256 AS pdf_firmado_sha256, signed_at AS firmado_en, voided_by AS anulado_por, "
        "voided_at AS anulado_en, void_reason AS motivo_anulacion, replaces_id AS reemplaza_a, "
        "replaced_by_id AS reemplazado_por, created_at AS creado_en, organization_id AS organizacion_id"
    ),
    "professional_profiles": (
        "id, user_id AS usuario_id, full_name AS nombre_completo, profession AS profesion, "
        "license_number AS matricula, license_issued_on AS matricula_expedida, "
        "certificate_path AS certificado_ruta, certificate_sha256 AS certificado_sha256, "
        "certificate_issued_on AS certificado_expedido, certificate_expires_on AS certificado_vence, "
        "signature_path AS firma_ruta, signature_sha256 AS firma_sha256, signature_type AS firma_tipo, "
        "consented_at AS consentimiento_en, purpose_version AS finalidad_version, status AS estado, "
        "validated_by AS validado_por, validated_at AS validado_en, rejection_reason AS motivo_rechazo, "
        "created_at AS creado_en, updated_at AS actualizado_en, is_active AS activo, "
        "deactivated_at AS desactivado_en, deactivated_by AS desactivado_por, "
        "deactivation_reason AS motivo_desactivacion, organization_id AS organizacion_id"
    ),
    "visit_plans": (
        "id, network_id AS red_id, name AS nombre, visit_date AS fecha_visita, notes AS notas, status AS estado, "
        "simulation_status AS simulacion_estado, simulation_task_id AS simulacion_task_id, "
        "simulation_hour AS simulacion_hora, simulation_model_sha256 AS simulacion_modelo_sha256, "
        "simulation_assumptions AS simulacion_supuestos, simulation_error AS simulacion_error, "
        "simulated_at AS simulacion_en, initial_confidence AS confianza_inicial, "
        "closing_summary AS resumen_cierre, created_by AS creado_por, created_at AS creado_en, "
        "updated_at AS actualizado_en, closed_by AS cerrado_por, closed_at AS cerrado_en"
    ),
    "visit_plan_points": (
        "id, plan_id, network_id AS red_id, node_id AS nodo_id, sort_order AS orden, origin AS origen, "
        "reasons AS motivos, access AS acceso, instrument AS instrumento, initial_level AS nivel_inicial, "
        "expected_pressure_mwc AS presion_esperada_mca, band_min_mwc AS banda_min_mca, "
        "band_max_mwc AS banda_max_mca, created_at AS creado_en"
    ),
    "networks": (
        "id, code AS codigo, name AS nombre, department AS departamento, population AS poblacion, bounding_box, "
        "is_active AS activo, created_at AS creado_en, updated_at AS actualizado_en, is_demo AS es_demostracion, "
        "source_crs AS crs_origen, georeference AS georreferencia, tiles_version AS teselas_version, "
        "model_version_id AS modelo_version_id, organization_id AS organizacion_id"
    ),
    "simulation_results": (
        "id, network_id AS red_id, node_id AS nodo_id, simulation_id AS simulacion_id, timestamp, "
        "pressure AS presion, demand AS demanda, quality AS calidad, water_age AS edad_agua, "
        "inflow AS caudal_entrada, level AS nivel"
    ),
    "simulations": (
        "id, network_id AS red_id, timestamp, duration_hours AS duracion_horas, type AS tipo, "
        "inp_file AS archivo_inp, parameters AS parametros, simulated_nodes AS nodos_simulados, status AS estado, "
        "error_message AS error_mensaje, executed_at AS ejecutada_en, created_at"
    ),
}


def columns(table: str, alias: str = "") -> str:
    """``SELECT`` list of ``table``; with ``alias``, each column is qualified."""
    listed = _COLUMNS[table]
    return ", ".join(f"{alias}.{c}" for c in listed.split(", ")) if alias else listed
