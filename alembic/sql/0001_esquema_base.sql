-- Aquality — revisión base de Alembic (0001_esquema_base), F9.
-- Generado por scripts/generar_base_alembic.py desde la cadena legada (sql/legacy/,
-- schema.sql hasta 027_planes_visita.sql). No editar a mano: toda migración nueva
-- es una revisión nueva en alembic/versions/.

--
-- PostgreSQL database dump
--

SET statement_timeout = 0;
SET lock_timeout = 0;
SET idle_in_transaction_session_timeout = 0;
SET client_encoding = 'UTF8';
SET standard_conforming_strings = on;
SELECT pg_catalog.set_config('search_path', '', false);
SET check_function_bodies = false;
SET xmloption = content;
SET client_min_messages = warning;
SET row_security = off;

--
-- Name: topology; Type: SCHEMA; Schema: -; Owner: -
--

CREATE SCHEMA IF NOT EXISTS topology;

--
-- Name: SCHEMA topology; Type: COMMENT; Schema: -; Owner: -
--

COMMENT ON SCHEMA topology IS 'PostGIS Topology schema';

--
-- Name: postgis; Type: EXTENSION; Schema: -; Owner: -
--

CREATE EXTENSION IF NOT EXISTS postgis WITH SCHEMA public;

--
-- Name: EXTENSION postgis; Type: COMMENT; Schema: -; Owner: -
--

COMMENT ON EXTENSION postgis IS 'PostGIS geometry and geography spatial types and functions';

--
-- Name: postgis_topology; Type: EXTENSION; Schema: -; Owner: -
--

CREATE EXTENSION IF NOT EXISTS postgis_topology WITH SCHEMA topology;

--
-- Name: EXTENSION postgis_topology; Type: COMMENT; Schema: -; Owner: -
--

COMMENT ON EXTENSION postgis_topology IS 'PostGIS topology spatial types and functions';

--
-- Name: presion_maxima_estatica(); Type: FUNCTION; Schema: public; Owner: -
--

CREATE FUNCTION public.presion_maxima_estatica() RETURNS numeric
    LANGUAGE sql STABLE
    AS $$
    SELECT valor_max FROM audit_rules WHERE codigo = 'P_MAX_EST' AND activo
$$;

--
-- Name: presion_minima_red(integer); Type: FUNCTION; Schema: public; Owner: -
--

CREATE FUNCTION public.presion_minima_red(p_red_id integer) RETURNS numeric
    LANGUAGE sql STABLE
    AS $$
    SELECT r.valor_min
      FROM municipios m
      JOIN audit_rules r
        ON r.activo AND r.parametro = 'presion' AND r.escenario = 'qmh' AND r.valor_min IS NOT NULL
       AND (r.poblacion_min IS NULL OR m.poblacion >= r.poblacion_min)
       AND (r.poblacion_max IS NULL OR m.poblacion <= r.poblacion_max)
     WHERE m.id = p_red_id AND m.poblacion IS NOT NULL
     ORDER BY r.valor_min DESC
     LIMIT 1
$$;

--
-- Name: trg_prevent_mod_bloqueado(); Type: FUNCTION; Schema: public; Owner: -
--

CREATE FUNCTION public.trg_prevent_mod_bloqueado() RETURNS trigger
    LANGUAGE plpgsql
    AS $$
BEGIN
    IF TG_OP = 'UPDATE' THEN
        IF OLD.estado = 'bloqueado' AND NEW.estado = 'bloqueado' THEN
            RAISE EXCEPTION 'Un reporte bloqueado es inmutable y no puede ser modificado';
        END IF;
    ELSIF TG_OP = 'DELETE' THEN
        IF OLD.estado = 'bloqueado' THEN
            RAISE EXCEPTION 'Un reporte bloqueado es inmutable y no puede ser eliminado';
        END IF;
    END IF;
    
    RETURN COALESCE(NEW, OLD);
END;
$$;

--
-- Name: update_updated_at(); Type: FUNCTION; Schema: public; Owner: -
--

CREATE FUNCTION public.update_updated_at() RETURNS trigger
    LANGUAGE plpgsql
    AS $$
BEGIN
    NEW.actualizado_en = NOW();
    RETURN NEW;
END;
$$;

SET default_tablespace = '';

SET default_table_access_method = heap;

--
-- Name: alertas; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.alertas (
    id integer NOT NULL,
    municipio_id integer,
    nodo_id character varying(50),
    tipo character varying(50) NOT NULL,
    severidad character varying(20) NOT NULL,
    umbral_utilizado numeric(10,4),
    valor_actual numeric(10,4),
    descripcion text,
    accion_sugerida text,
    created_at timestamp with time zone DEFAULT now(),
    leida_en timestamp with time zone,
    atendida_en timestamp with time zone,
    atendida_por character varying(100),
    activa boolean DEFAULT true,
    origen character varying(30) DEFAULT 'manual'::character varying NOT NULL,
    detalle jsonb,
    creado_por integer,
    CONSTRAINT alertas_origen_check CHECK ((origen IN ('simulacion', 'telemetria', 'ia_telemetria', 'ia_sobre_simulacion', 'manual'))),
    CONSTRAINT alertas_severidad_check CHECK ((severidad IN ('info', 'warning', 'critical', 'alta'))),
    CONSTRAINT alertas_tipo_check CHECK ((tipo IN ('presion_baja', 'presion_alta', 'calidad', 'edad_agua', 'demanda_anomala', 'rotura_probable', 'desviacion_telemetria', 'patron_atipico')))
);

--
-- Name: COLUMN alertas.origen; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.alertas.origen IS 'simulacion: resultado del modelo (check_alertas); telemetria: sensor contra modelo; ia_telemetria: IA sobre telemetría real; ia_sobre_simulacion: histórico de la IA corrida sobre resultados del modelo (retirado en F5); manual.';

--
-- Name: COLUMN alertas.detalle; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.alertas.detalle IS 'Evidencia de la alerta: regla de audit_rules, periodo, nodos afectados, peores nodos, puntaje de la IA.';

--
-- Name: alertas_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.alertas_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;

--
-- Name: alertas_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.alertas_id_seq OWNED BY public.alertas.id;

--
-- Name: audit_findings; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.audit_findings (
    id bigint NOT NULL,
    run_id integer NOT NULL,
    project_id integer NOT NULL,
    escenario character varying(20) NOT NULL,
    regla_codigo character varying(40),
    articulo character varying(60),
    severidad character varying(20) NOT NULL,
    elemento_tipo character varying(20) NOT NULL,
    elemento_id character varying(80) NOT NULL,
    valor numeric(14,4),
    limite numeric(14,4),
    unidad character varying(20),
    hora numeric(8,2),
    mensaje text NOT NULL,
    lon double precision,
    lat double precision,
    CONSTRAINT audit_findings_severidad_check CHECK ((severidad IN ('incumple', 'advertencia', 'informativo')))
);

--
-- Name: audit_findings_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.audit_findings_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;

--
-- Name: audit_findings_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.audit_findings_id_seq OWNED BY public.audit_findings.id;

--
-- Name: audit_projects; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.audit_projects (
    id integer NOT NULL,
    nombre character varying(200) NOT NULL,
    tipo character varying(20) NOT NULL,
    target_municipio_id integer,
    poblacion_diseno integer,
    contratista character varying(200),
    interventor character varying(200),
    archivo_nombre character varying(255) NOT NULL,
    archivo_sha256 character varying(64) NOT NULL,
    archivo_ruta text NOT NULL,
    crs_origen character varying(20) NOT NULL,
    crs_detectado boolean NOT NULL,
    unidades_inp character varying(10),
    formula_perdidas character varying(10),
    n_nodos integer,
    n_tuberias integer,
    diagnostico jsonb NOT NULL,
    geojson_red jsonb NOT NULL,
    empalmes jsonb DEFAULT '[]'::jsonb NOT NULL,
    radio_empalme_m numeric(8,2),
    estado character varying(20) DEFAULT 'cargado'::character varying NOT NULL,
    creado_por integer,
    creado_en timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT audit_projects_check CHECK ((((tipo)::text = 'diseno_nuevo'::text) OR (target_municipio_id IS NOT NULL))),
    CONSTRAINT audit_projects_estado_check CHECK ((estado IN ('cargado', 'auditando', 'auditado', 'error'))),
    CONSTRAINT audit_projects_poblacion_diseno_check CHECK (((poblacion_diseno IS NULL) OR (poblacion_diseno > 0))),
    CONSTRAINT audit_projects_tipo_check CHECK ((tipo IN ('diseno_nuevo', 'ampliacion')))
);

--
-- Name: TABLE audit_projects; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON TABLE public.audit_projects IS 'Proyectos de red nueva o ampliación sometidos a auditoría normativa. Aislados de la red operativa.';

--
-- Name: COLUMN audit_projects.geojson_red; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.audit_projects.geojson_red IS 'Nodos y tuberías del proyecto en EPSG:4326 (reproyectados desde crs_origen), con los vértices reales de cada tramo.';

--
-- Name: audit_projects_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.audit_projects_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;

--
-- Name: audit_projects_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.audit_projects_id_seq OWNED BY public.audit_projects.id;

--
-- Name: audit_rules; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.audit_rules (
    id integer NOT NULL,
    codigo character varying(40) NOT NULL,
    nombre character varying(200) NOT NULL,
    norma_referencia character varying(200) NOT NULL,
    articulo character varying(60),
    parametro character varying(60) NOT NULL,
    escenario character varying(20) NOT NULL,
    valor_min numeric(12,4),
    valor_max numeric(12,4),
    unidad character varying(20) NOT NULL,
    poblacion_min integer,
    poblacion_max integer,
    estado_confirmacion character varying(30) NOT NULL,
    nota text,
    activo boolean DEFAULT true NOT NULL,
    version integer DEFAULT 1 NOT NULL,
    actualizado_por integer,
    actualizado_en timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT audit_rules_escenario_check CHECK ((escenario IN ('estatico', 'qmh', 'eps72', 'incendio', 'empalme', 'diseno', 'operacion'))),
    CONSTRAINT audit_rules_estado_confirmacion_check CHECK ((estado_confirmacion IN ('confirmado', 'pendiente_revision_ingeniero')))
);

--
-- Name: TABLE audit_rules; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON TABLE public.audit_rules IS 'Criterios normativos editables. Una regla sin valor no se evalúa; una regla pendiente_revision_ingeniero no puede producir un rechazo.';

--
-- Name: audit_rules_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.audit_rules_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;

--
-- Name: audit_rules_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.audit_rules_id_seq OWNED BY public.audit_rules.id;

--
-- Name: audit_runs; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.audit_runs (
    id integer NOT NULL,
    project_id integer NOT NULL,
    estado character varying(20) DEFAULT 'pendiente'::character varying NOT NULL,
    task_id character varying(60),
    modo_hidraulico character varying(80),
    reglas_snapshot jsonb,
    escenarios jsonb,
    resumen jsonb,
    veredicto character varying(30),
    huella_sha256 character varying(64),
    pdf_ruta text,
    pdf_sha256 character varying(64),
    error text,
    iniciado_por integer,
    iniciado_en timestamp with time zone DEFAULT now() NOT NULL,
    completado_en timestamp with time zone,
    CONSTRAINT audit_runs_estado_check CHECK ((estado IN ('pendiente', 'ejecutando', 'completado', 'error'))),
    CONSTRAINT audit_runs_veredicto_check CHECK (((veredicto IS NULL) OR (veredicto IN ('APROBADO', 'APROBADO_CON_OBSERVACIONES', 'RECHAZADO'))))
);

--
-- Name: COLUMN audit_runs.huella_sha256; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.audit_runs.huella_sha256 IS 'SHA-256 del contenido canónico del dictamen (reglas, escenarios, hallazgos, veredicto). Se imprime en el PDF y su QR.';

--
-- Name: COLUMN audit_runs.pdf_sha256; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.audit_runs.pdf_sha256 IS 'SHA-256 del archivo PDF generado (no puede ir dentro del propio PDF).';

--
-- Name: audit_runs_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.audit_runs_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;

--
-- Name: audit_runs_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.audit_runs_id_seq OWNED BY public.audit_runs.id;

--
-- Name: balance_hidrico; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.balance_hidrico (
    id bigint NOT NULL,
    sector_id integer,
    "timestamp" timestamp with time zone NOT NULL,
    caudal_entrada_ls numeric(10,4),
    caudal_facturado_ls numeric(10,4),
    caudal_perdido_ls numeric(10,4),
    ianc_pct numeric(6,2),
    alerta_regulatoria boolean DEFAULT false,
    municipio_id integer,
    perdidas_reales_pct numeric(6,2),
    perdidas_aparentes_pct numeric(6,2),
    consumo_autorizado_pct numeric(6,2),
    cmn_l_con_dia numeric(10,2)
);

--
-- Name: balance_hidrico_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.balance_hidrico_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;

--
-- Name: balance_hidrico_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.balance_hidrico_id_seq OWNED BY public.balance_hidrico.id;

--
-- Name: bitacora_accesos; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.bitacora_accesos (
    id bigint NOT NULL,
    fecha timestamp with time zone DEFAULT now() NOT NULL,
    usuario_id integer,
    username character varying(150),
    ip character varying(64),
    accion character varying(60) NOT NULL,
    exito boolean DEFAULT true NOT NULL,
    recurso character varying(200),
    detalle jsonb
);

--
-- Name: TABLE bitacora_accesos; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON TABLE public.bitacora_accesos IS 'F2: inicios de sesión y acciones sensibles (calibración, reglas, telecontrol) con usuario, IP y fecha';

--
-- Name: bitacora_accesos_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.bitacora_accesos_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;

--
-- Name: bitacora_accesos_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.bitacora_accesos_id_seq OWNED BY public.bitacora_accesos.id;

--
-- Name: calibraciones; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.calibraciones (
    id integer NOT NULL,
    municipio_id integer,
    periodo_mes integer NOT NULL,
    periodo_ano integer NOT NULL,
    nodos_ajustados integer DEFAULT 0,
    mae_antes numeric(10,4),
    mae_despues numeric(10,4),
    factor_promedio numeric(10,4),
    estado character varying(40) DEFAULT 'borrador'::character varying,
    archivo_inp_anterior text,
    ejecutado_por integer,
    creado_en timestamp without time zone DEFAULT now(),
    completado_en timestamp without time zone,
    archivo_inp_candidato text,
    inp_base_sha256 character varying(64),
    pares_validados integer,
    aprobado_por integer,
    aprobado_en timestamp without time zone,
    archivo_inp_respaldo_aprobacion text,
    task_id character varying(60),
    advertencia text,
    candidato_sha256 character varying(64),
    modelo_aprobado_sha256 character varying(64),
    confirmacion_texto text,
    CONSTRAINT calibraciones_estado_check CHECK ((estado IN ('borrador', 'ejecutando', 'exitoso', 'pechoso', 'error', 'calibrado_solo_facturacion', 'pendiente_aprobacion', 'aprobado')))
);

--
-- Name: TABLE calibraciones; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON TABLE public.calibraciones IS 'Registro maestro de cada ejecución del pipeline de calibración automática. MAE y estado de calidad.';

--
-- Name: COLUMN calibraciones.mae_antes; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.calibraciones.mae_antes IS 'Error Absoluto Medio de presiones ANTES de calibrar (mca). Referencia de presiones históricas últimos 7 días.';

--
-- Name: COLUMN calibraciones.mae_despues; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.calibraciones.mae_despues IS 'Error Absoluto Medio de presiones DESPUÉS de calibrar (mca). Umbral de aceptación: < 5 mca.';

--
-- Name: COLUMN calibraciones.estado; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.calibraciones.estado IS 'borrador=creado, ejecutando=en proceso, exitoso=validado contra mediciones (MAE<5mca), calibrado_solo_facturacion=demandas ajustadas sin mediciones de campo (NO validado), pechoso=MAE>=5mca o peor que el modelo previo (revertido), error=falla técnica.';

--
-- Name: COLUMN calibraciones.archivo_inp_candidato; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.calibraciones.archivo_inp_candidato IS 'Modelo calibrado candidato (no activo hasta su aprobación).';

--
-- Name: COLUMN calibraciones.inp_base_sha256; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.calibraciones.inp_base_sha256 IS 'SHA-256 del red_activa.inp sobre el que se construyó el candidato. Si el modelo activo cambió, la aprobación se rechaza (candidato obsoleto).';

--
-- Name: COLUMN calibraciones.archivo_inp_respaldo_aprobacion; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.calibraciones.archivo_inp_respaldo_aprobacion IS 'Respaldo del red_activa.inp que fue reemplazado al aprobar.';

--
-- Name: COLUMN calibraciones.advertencia; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.calibraciones.advertencia IS 'F6: advertencia del pipeline (sin mediciones, MAE alto, error de simulación) tal como se mostró al usuario.';

--
-- Name: COLUMN calibraciones.candidato_sha256; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.calibraciones.candidato_sha256 IS 'F6: SHA-256 del candidato al generarlo.';

--
-- Name: COLUMN calibraciones.modelo_aprobado_sha256; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.calibraciones.modelo_aprobado_sha256 IS 'F6: SHA-256 de red_activa.inp justo después de aprobar (historial de versiones del modelo).';

--
-- Name: COLUMN calibraciones.confirmacion_texto; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.calibraciones.confirmacion_texto IS 'F6: frase escrita por quien aprobó un candidato calibrado_solo_facturacion (sin validación de campo).';

--
-- Name: calibraciones_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.calibraciones_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;

--
-- Name: calibraciones_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.calibraciones_id_seq OWNED BY public.calibraciones.id;

--
-- Name: comandos_scada; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.comandos_scada (
    id integer NOT NULL,
    valvula_id character varying(50) NOT NULL,
    estado_solicitado character varying(20) NOT NULL,
    escenario_temporal_id integer,
    estado character varying(30) DEFAULT 'pendiente_simulacion'::character varying NOT NULL,
    simulacion_previa jsonb,
    riesgo_alto boolean DEFAULT false,
    delta_max_negativo numeric(8,4),
    nodos_afectados integer DEFAULT 0,
    motivo_rechazo text,
    creado_en timestamp with time zone DEFAULT now() NOT NULL,
    simulado_en timestamp with time zone,
    ejecutado_en timestamp with time zone,
    usuario_id integer NOT NULL,
    municipio_id integer NOT NULL,
    CONSTRAINT comandos_scada_estado_check CHECK ((estado IN ('pendiente_simulacion', 'simulacion_exitosa', 'simulacion_fallida', 'pendiente_aprobacion', 'aprobado', 'ejecutado', 'rechazado', 'rollback'))),
    CONSTRAINT comandos_scada_estado_solicitado_check CHECK ((estado_solicitado IN ('open', 'closed')))
);

--
-- Name: TABLE comandos_scada; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON TABLE public.comandos_scada IS 'Registro de comandos de tele-control SCADA enviados desde el HMI';

--
-- Name: COLUMN comandos_scada.estado; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.comandos_scada.estado IS 'Ciclo de vida: pendiente_simulacion → simulacion_exitosa → pendiente_aprobacion → aprobado → ejecutado';

--
-- Name: COLUMN comandos_scada.simulacion_previa; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.comandos_scada.simulacion_previa IS 'Resultado JSON de simular_antes_de_operar: {nodos_afectados, delta_max, riesgo_alto}';

--
-- Name: COLUMN comandos_scada.riesgo_alto; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.comandos_scada.riesgo_alto IS 'TRUE si delta_max_negativo > 10 mca (rollback automático)';

--
-- Name: comandos_scada_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.comandos_scada_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;

--
-- Name: comandos_scada_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.comandos_scada_id_seq OWNED BY public.comandos_scada.id;

--
-- Name: confianza_nodo; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.confianza_nodo (
    municipio_id integer NOT NULL,
    nodo_id character varying(50) NOT NULL,
    nivel smallint NOT NULL,
    nivel_confianza character varying(30) NOT NULL,
    presion_min_estimada numeric(10,4),
    presion_max_estimada numeric(10,4),
    presion_referencia numeric(10,4),
    hora_referencia smallint,
    supuestos_banda jsonb,
    ultima_simulacion timestamp with time zone,
    calibracion_id integer,
    medicion_id bigint,
    ultima_validacion timestamp with time zone,
    delta_mca numeric(10,4),
    actualizado_en timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT confianza_nodo_nivel_check CHECK (((nivel >= 0) AND (nivel <= 3))),
    CONSTRAINT confianza_nodo_nivel_confianza_check CHECK ((nivel_confianza IN ('topologia', 'simulado', 'calibrado_facturacion', 'validado_campo')))
);

--
-- Name: TABLE confianza_nodo; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON TABLE public.confianza_nodo IS 'Nivel de confianza hidráulica N0–N3 y banda de incertidumbre Monte Carlo por nodo.';

--
-- Name: COLUMN confianza_nodo.supuestos_banda; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.confianza_nodo.supuestos_banda IS 'Supuestos del Monte Carlo (muestras, semilla, variación de C y demanda, hora). La banda NO es una medición.';

--
-- Name: configuracion_alertas; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.configuracion_alertas (
    id integer NOT NULL,
    municipio_id integer,
    tipo character varying(50) NOT NULL,
    umbral_min numeric(10,4),
    umbral_max numeric(10,4),
    habilitado boolean DEFAULT true,
    enviar_email boolean DEFAULT false,
    enviar_sms boolean DEFAULT false,
    created_at timestamp with time zone DEFAULT now(),
    updated_at timestamp with time zone DEFAULT now()
);

--
-- Name: configuracion_alertas_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.configuracion_alertas_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;

--
-- Name: configuracion_alertas_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.configuracion_alertas_id_seq OWNED BY public.configuracion_alertas.id;

--
-- Name: configuracion_calidad; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.configuracion_calidad (
    id integer NOT NULL,
    municipio_id integer,
    cloro_dosis_entrada numeric(8,4) DEFAULT 1.0,
    cloro_min_admisible numeric(8,4) DEFAULT 0.2,
    cloro_max_admisible numeric(8,4) DEFAULT 2.0,
    edad_agua_max_horas integer DEFAULT 72,
    constante_decaimiento numeric(8,6) DEFAULT 0.5
);

--
-- Name: configuracion_calidad_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.configuracion_calidad_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;

--
-- Name: configuracion_calidad_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.configuracion_calidad_id_seq OWNED BY public.configuracion_calidad.id;

--
-- Name: cuadrillas; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.cuadrillas (
    id integer NOT NULL,
    municipio_id integer,
    nombre character varying(100) NOT NULL,
    supervisor character varying(100),
    telefono character varying(20),
    activa boolean DEFAULT true,
    created_at timestamp with time zone DEFAULT now()
);

--
-- Name: cuadrillas_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.cuadrillas_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;

--
-- Name: cuadrillas_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.cuadrillas_id_seq OWNED BY public.cuadrillas.id;

--
-- Name: datos_facturacion; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.datos_facturacion (
    id integer NOT NULL,
    municipio_id integer,
    conexion_id character varying(50) NOT NULL,
    periodo_mes integer,
    periodo_ano integer NOT NULL,
    consumo_m3 numeric(10,2),
    latitud numeric(10,6),
    longitud numeric(10,6),
    nodo_epanet_id character varying(50),
    fuente character varying(50) DEFAULT 'csv_upload'::character varying,
    cargado_en timestamp without time zone DEFAULT now(),
    CONSTRAINT datos_facturacion_consumo_m3_check CHECK ((consumo_m3 >= (0)::numeric)),
    CONSTRAINT datos_facturacion_periodo_mes_check CHECK (((periodo_mes >= 1) AND (periodo_mes <= 12)))
);

--
-- Name: TABLE datos_facturacion; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON TABLE public.datos_facturacion IS 'Datos de consumo facturado por conexión (cliente). Entrada del pipeline de calibración EPANET.';

--
-- Name: COLUMN datos_facturacion.nodo_epanet_id; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.datos_facturacion.nodo_epanet_id IS 'ID del nodo EPANET más cercano (radio 100m via ST_DWithin). NULL si sin coordenadas.';

--
-- Name: datos_facturacion_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.datos_facturacion_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;

--
-- Name: datos_facturacion_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.datos_facturacion_id_seq OWNED BY public.datos_facturacion.id;

--
-- Name: detecciones_anomalias; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.detecciones_anomalias (
    id bigint NOT NULL,
    nodo_id character varying(50) NOT NULL,
    "timestamp" timestamp with time zone DEFAULT now() NOT NULL,
    anomaly_score numeric(10,6) NOT NULL,
    is_anomaly boolean DEFAULT false NOT NULL,
    umbral numeric(10,6) DEFAULT 3.0 NOT NULL,
    metrica character varying(50) DEFAULT 'presion'::character varying NOT NULL,
    municipio_id integer,
    creado_en timestamp with time zone DEFAULT now() NOT NULL
);

--
-- Name: detecciones_anomalias_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.detecciones_anomalias_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;

--
-- Name: detecciones_anomalias_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.detecciones_anomalias_id_seq OWNED BY public.detecciones_anomalias.id;

--
-- Name: escenarios; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.escenarios (
    id integer NOT NULL,
    municipio_id integer,
    nombre character varying(200) NOT NULL,
    descripcion text,
    creado_por integer,
    estado character varying(20) DEFAULT 'borrador'::character varying,
    archivo_inp_escenario text,
    tarea_celery_id character varying(200),
    creado_en timestamp with time zone DEFAULT now(),
    simulado_en timestamp with time zone,
    notas_resultado text,
    CONSTRAINT escenarios_estado_check CHECK ((estado IN ('borrador', 'simulando', 'completado', 'error')))
);

--
-- Name: TABLE escenarios; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON TABLE public.escenarios IS 'Escenarios hipotéticos what-if para análisis de sensibilidad hidráulica.';

--
-- Name: escenarios_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.escenarios_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;

--
-- Name: escenarios_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.escenarios_id_seq OWNED BY public.escenarios.id;

--
-- Name: mediciones_campo; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.mediciones_campo (
    id bigint NOT NULL,
    municipio_id integer NOT NULL,
    nodo_id character varying(50) NOT NULL,
    fecha_hora timestamp with time zone NOT NULL,
    presion_mca numeric(10,4) NOT NULL,
    tipo_captura character varying(20) NOT NULL,
    instrumento_codigo character varying(60) NOT NULL,
    observaciones text,
    operario_id integer,
    geom_captura public.geometry(Point,4326),
    distancia_nodo_m numeric(10,2),
    lote_id uuid,
    presion_simulada_mca numeric(10,4),
    delta_mca numeric(10,4),
    error_porcentual numeric(10,4),
    simulacion_timestamp timestamp with time zone,
    creado_en timestamp with time zone DEFAULT now() NOT NULL,
    plan_visita_id integer,
    CONSTRAINT mediciones_campo_presion_mca_check CHECK (((presion_mca >= ('-10'::integer)::numeric) AND (presion_mca <= (200)::numeric))),
    CONSTRAINT mediciones_campo_tipo_captura_check CHECK ((tipo_captura IN ('manometro_puntual', 'datalogger_csv')))
);

--
-- Name: TABLE mediciones_campo; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON TABLE public.mediciones_campo IS 'Mediciones físicas de presión (manómetro puntual o data-logger). delta_mca = medido - simulado de la misma hora.';

--
-- Name: COLUMN mediciones_campo.presion_simulada_mca; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.mediciones_campo.presion_simulada_mca IS 'Presión simulada del nodo en la hora que contiene fecha_hora (NULL si no hay simulación de esa hora).';

--
-- Name: mediciones_campo_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.mediciones_campo_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;

--
-- Name: mediciones_campo_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.mediciones_campo_id_seq OWNED BY public.mediciones_campo.id;

--
-- Name: modificaciones_escenario; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.modificaciones_escenario (
    id integer NOT NULL,
    escenario_id integer,
    tipo character varying(30) NOT NULL,
    elemento_id character varying(50) NOT NULL,
    parametros jsonb DEFAULT '{}'::jsonb NOT NULL,
    descripcion text,
    creada_en timestamp with time zone DEFAULT now()
);

--
-- Name: TABLE modificaciones_escenario; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON TABLE public.modificaciones_escenario IS 'Modificaciones aplicadas a un escenario (válvulas, tuberías, demandas).';

--
-- Name: COLUMN modificaciones_escenario.tipo; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.modificaciones_escenario.tipo IS 'Tipos válidos: cerrar_valvula, abrir_valvula, cambiar_diametro, cambiar_rugosidad, agregar_demanda, quitar_demanda, cambiar_elevacion, cerrar_bomba';

--
-- Name: modificaciones_escenario_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.modificaciones_escenario_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;

--
-- Name: modificaciones_escenario_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.modificaciones_escenario_id_seq OWNED BY public.modificaciones_escenario.id;

--
-- Name: municipios; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.municipios (
    id integer NOT NULL,
    codigo character varying(50) NOT NULL,
    nombre character varying(100) NOT NULL,
    departamento character varying(100),
    poblacion integer,
    bounding_box public.geometry(Polygon,4326),
    activo boolean DEFAULT true,
    creado_en timestamp with time zone DEFAULT now(),
    actualizado_en timestamp with time zone DEFAULT now()
);

--
-- Name: municipios_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.municipios_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;

--
-- Name: municipios_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.municipios_id_seq OWNED BY public.municipios.id;

--
-- Name: nodos; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.nodos (
    id character varying(50) NOT NULL,
    municipio_id integer NOT NULL,
    tipo character varying(20) NOT NULL,
    elevacion numeric(10,4),
    demanda_base numeric(10,6),
    demanda_patron character varying(50),
    calidad_entrada numeric(8,4),
    descripcion text,
    geom public.geometry(Point,4326) NOT NULL,
    activo boolean DEFAULT true,
    creado_en timestamp with time zone DEFAULT now(),
    CONSTRAINT nodos_tipo_check CHECK ((tipo IN ('junction', 'reservoir', 'tank')))
);

--
-- Name: mvt_nodos; Type: VIEW; Schema: public; Owner: -
--

CREATE VIEW public.mvt_nodos AS
 SELECT nodos.id,
    nodos.municipio_id,
    nodos.tipo,
    nodos.elevacion,
    nodos.geom
   FROM public.nodos
  WHERE (nodos.activo = true);

--
-- Name: tuberias; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.tuberias (
    id character varying(50) NOT NULL,
    municipio_id integer NOT NULL,
    nodo_inicio character varying(50),
    nodo_fin character varying(50),
    longitud_m numeric(10,2),
    diametro_mm numeric(8,2),
    diametro_pulgadas numeric(6,2),
    material character varying(50),
    tipo character varying(20) DEFAULT 'pipe'::character varying,
    rugosidad numeric(10,4),
    anio_instalacion integer,
    roturas_historicas integer DEFAULT 0,
    estado character varying(20) DEFAULT 'activo'::character varying,
    geom public.geometry(LineString,4326),
    activo boolean DEFAULT true,
    creado_en timestamp with time zone DEFAULT now(),
    CONSTRAINT tuberias_estado_check CHECK ((estado IN ('activo', 'inactivo', 'mantenimiento'))),
    CONSTRAINT tuberias_tipo_check CHECK ((tipo IN ('pipe', 'valve', 'pump')))
);

--
-- Name: mvt_tuberias; Type: VIEW; Schema: public; Owner: -
--

CREATE VIEW public.mvt_tuberias AS
 SELECT tuberias.id,
    tuberias.municipio_id,
    tuberias.tipo,
    tuberias.diametro_mm,
    tuberias.material,
    tuberias.roturas_historicas AS riesgo_score,
    tuberias.geom
   FROM public.tuberias
  WHERE (tuberias.activo = true);

--
-- Name: nodos_ajustados; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.nodos_ajustados (
    id integer NOT NULL,
    calibracion_id integer,
    nodo_id character varying(50) NOT NULL,
    demanda_antes numeric(10,6),
    demanda_despues numeric(10,6),
    factor_aplicado numeric(10,4),
    presion_media_antes numeric(10,2),
    presion_media_despues numeric(10,2),
    creado_en timestamp without time zone DEFAULT now(),
    factor_calculado numeric(14,4),
    fue_limitado boolean
);

--
-- Name: TABLE nodos_ajustados; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON TABLE public.nodos_ajustados IS 'Detalle de cada nodo EPANET ajustado en una calibración. Permite auditoría y rollback.';

--
-- Name: COLUMN nodos_ajustados.factor_aplicado; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.nodos_ajustados.factor_aplicado IS 'Factor de ajuste efectivamente aplicado al modelo. Rango limitado [0.3, 3.0] según Persona §1 Etapa 4.';

--
-- Name: COLUMN nodos_ajustados.factor_calculado; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.nodos_ajustados.factor_calculado IS 'F6: factor demanda facturada / demanda del modelo antes de limitarlo al rango [0,3; 3,0]. NULL en calibraciones anteriores a F6.';

--
-- Name: COLUMN nodos_ajustados.fue_limitado; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.nodos_ajustados.fue_limitado IS 'F6: TRUE si el factor calculado se recortó al rango [0,3; 3,0]. NULL en calibraciones anteriores a F6.';

--
-- Name: nodos_ajustados_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.nodos_ajustados_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;

--
-- Name: nodos_ajustados_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.nodos_ajustados_id_seq OWNED BY public.nodos_ajustados.id;

--
-- Name: ordenes; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.ordenes (
    id integer NOT NULL,
    municipio_id integer,
    alerta_id integer,
    cuadrilla_id integer,
    titulo character varying(200) NOT NULL,
    descripcion text,
    prioridad character varying(20) DEFAULT 'normal'::character varying,
    estado character varying(30) DEFAULT 'pendiente'::character varying,
    nodo_id character varying(50),
    geom public.geometry(Point,4326),
    foto_url text,
    created_at timestamp with time zone DEFAULT now(),
    assigned_at timestamp with time zone,
    completed_at timestamp with time zone,
    CONSTRAINT ordenes_estado_check CHECK ((estado IN ('pendiente', 'asignada', 'en_proceso', 'completada', 'cancelada'))),
    CONSTRAINT ordenes_prioridad_check CHECK ((prioridad IN ('baja', 'normal', 'alta', 'critica')))
);

--
-- Name: ordenes_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.ordenes_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;

--
-- Name: ordenes_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.ordenes_id_seq OWNED BY public.ordenes.id;

--
-- Name: patrones_demanda; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.patrones_demanda (
    id integer NOT NULL,
    municipio_id integer,
    nombre character varying(50) NOT NULL,
    tipo character varying(20) DEFAULT 'residencial'::character varying,
    multipliers jsonb NOT NULL,
    activo boolean DEFAULT true,
    creado_en timestamp with time zone DEFAULT now(),
    CONSTRAINT patrones_demanda_tipo_check CHECK ((tipo IN ('residencial', 'comercial', 'industrial', 'mixto')))
);

--
-- Name: patrones_demanda_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.patrones_demanda_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;

--
-- Name: patrones_demanda_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.patrones_demanda_id_seq OWNED BY public.patrones_demanda.id;

--
-- Name: planes_visita; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.planes_visita (
    id integer NOT NULL,
    red_id integer NOT NULL,
    nombre character varying(160) NOT NULL,
    fecha_visita timestamp with time zone NOT NULL,
    notas text,
    estado character varying(20) DEFAULT 'abierto'::character varying NOT NULL,
    simulacion_estado character varying(20) DEFAULT 'pendiente'::character varying NOT NULL,
    simulacion_task_id character varying(60),
    simulacion_hora smallint,
    simulacion_modelo_sha256 character varying(64),
    simulacion_supuestos jsonb,
    simulacion_error text,
    simulacion_en timestamp with time zone,
    confianza_inicial jsonb,
    resumen_cierre jsonb,
    creado_por integer,
    creado_en timestamp with time zone DEFAULT now() NOT NULL,
    actualizado_en timestamp with time zone DEFAULT now() NOT NULL,
    cerrado_por integer,
    cerrado_en timestamp with time zone,
    CONSTRAINT planes_visita_estado_check CHECK ((estado IN ('abierto', 'cerrado'))),
    CONSTRAINT planes_visita_simulacion_estado_check CHECK ((simulacion_estado IN ('pendiente', 'ejecutando', 'lista', 'error')))
);

--
-- Name: TABLE planes_visita; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON TABLE public.planes_visita IS 'F12: plan de visita de campo preparado en la oficina. La cuadrilla mide; las lecturas se registran en /campo contra el plan.';

--
-- Name: COLUMN planes_visita.simulacion_hora; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.planes_visita.simulacion_hora IS 'Hora local (America/Bogota) de fecha_visita simulada con el modelo activo (hora del patrón del .inp).';

--
-- Name: planes_visita_enlaces; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.planes_visita_enlaces (
    id integer NOT NULL,
    plan_id integer NOT NULL,
    token_sha256 character(64) NOT NULL,
    creado_por integer,
    creado_en timestamp with time zone DEFAULT now() NOT NULL,
    vence_en timestamp with time zone NOT NULL,
    revocado_por integer,
    revocado_en timestamp with time zone,
    ultimo_uso_en timestamp with time zone,
    usos integer DEFAULT 0 NOT NULL
);

--
-- Name: planes_visita_enlaces_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.planes_visita_enlaces_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;

--
-- Name: planes_visita_enlaces_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.planes_visita_enlaces_id_seq OWNED BY public.planes_visita_enlaces.id;

--
-- Name: planes_visita_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.planes_visita_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;

--
-- Name: planes_visita_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.planes_visita_id_seq OWNED BY public.planes_visita.id;

--
-- Name: planes_visita_puntos; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.planes_visita_puntos (
    id integer NOT NULL,
    plan_id integer NOT NULL,
    red_id integer NOT NULL,
    nodo_id character varying(50) NOT NULL,
    orden integer DEFAULT 0 NOT NULL,
    origen character varying(10) NOT NULL,
    motivos jsonb DEFAULT '[]'::jsonb NOT NULL,
    acceso text,
    instrumento character varying(120) DEFAULT 'Manómetro'::character varying NOT NULL,
    nivel_inicial smallint,
    presion_esperada_mca numeric(10,4),
    banda_min_mca numeric(10,4),
    banda_max_mca numeric(10,4),
    creado_en timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT planes_visita_puntos_origen_check CHECK ((origen IN ('sugerido', 'manual')))
);

--
-- Name: planes_visita_puntos_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.planes_visita_puntos_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;

--
-- Name: planes_visita_puntos_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.planes_visita_puntos_id_seq OWNED BY public.planes_visita_puntos.id;

--
-- Name: plantillas_reportes; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.plantillas_reportes (
    id integer NOT NULL,
    nombre character varying(100) NOT NULL,
    tipo character varying(50),
    formato character varying(20) DEFAULT 'pdf'::character varying,
    activa boolean DEFAULT true,
    CONSTRAINT plantillas_reportes_tipo_check CHECK ((tipo IN ('semanal', 'mensual', 'trimestral', 'anual')))
);

--
-- Name: plantillas_reportes_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.plantillas_reportes_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;

--
-- Name: plantillas_reportes_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.plantillas_reportes_id_seq OWNED BY public.plantillas_reportes.id;

--
-- Name: predicciones_demanda; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.predicciones_demanda (
    id bigint NOT NULL,
    nodo_id character varying(50) NOT NULL,
    "timestamp" timestamp with time zone DEFAULT now() NOT NULL,
    demanda_predicha numeric(10,4) NOT NULL,
    horizonte_horas integer DEFAULT 1 NOT NULL,
    modelo character varying(100) DEFAULT 'nhits'::character varying NOT NULL,
    municipio_id integer,
    creado_en timestamp with time zone DEFAULT now() NOT NULL
);

--
-- Name: predicciones_demanda_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.predicciones_demanda_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;

--
-- Name: predicciones_demanda_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.predicciones_demanda_id_seq OWNED BY public.predicciones_demanda.id;

--
-- Name: reportes_generados; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.reportes_generados (
    id integer NOT NULL,
    municipio_id integer,
    plantilla_id integer,
    periodo_inicio date NOT NULL,
    periodo_fin date NOT NULL,
    generado_en timestamp with time zone DEFAULT now(),
    ruta_archivo text,
    indicadores_snapshot jsonb,
    sha256_hash character varying(64),
    estado character varying(20) DEFAULT 'borrador'::character varying,
    task_id character varying(60),
    CONSTRAINT chk_reporte_estado CHECK ((estado IN ('borrador', 'aprobado', 'bloqueado')))
);

--
-- Name: reportes_generados_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.reportes_generados_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;

--
-- Name: reportes_generados_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.reportes_generados_id_seq OWNED BY public.reportes_generados.id;

--
-- Name: resultados_calidad; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.resultados_calidad (
    id bigint NOT NULL,
    municipio_id integer,
    nodo_id character varying(50),
    "timestamp" timestamp with time zone NOT NULL,
    cloro_residual numeric(8,4),
    edad_agua_horas numeric(8,2),
    trazador numeric(10,4),
    cumple_norma boolean,
    tipo_alerta character varying(30)
);

--
-- Name: resultados_calidad_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.resultados_calidad_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;

--
-- Name: resultados_calidad_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.resultados_calidad_id_seq OWNED BY public.resultados_calidad.id;

--
-- Name: resultados_escenario; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.resultados_escenario (
    id bigint NOT NULL,
    escenario_id integer,
    nodo_id character varying(50) NOT NULL,
    hora_simulacion integer NOT NULL,
    presion_base_mca numeric(10,4),
    presion_modificada_mca numeric(10,4),
    presion_delta_mca numeric(10,4),
    alerta_generada boolean DEFAULT false
);

--
-- Name: TABLE resultados_escenario; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON TABLE public.resultados_escenario IS 'Resultados de simulación por nodo con delta vs modelo base. presion_delta > 0 = mejora.';

--
-- Name: resultados_escenario_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.resultados_escenario_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;

--
-- Name: resultados_escenario_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.resultados_escenario_id_seq OWNED BY public.resultados_escenario.id;

--
-- Name: resultados_simulacion; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.resultados_simulacion (
    id bigint NOT NULL,
    municipio_id integer,
    nodo_id character varying(50),
    simulacion_id integer,
    "timestamp" timestamp with time zone NOT NULL,
    presion numeric(10,4),
    demanda numeric(12,6),
    calidad numeric(10,6),
    edad_agua numeric(10,4),
    caudal_entrada numeric(12,6),
    nivel numeric(10,4)
);

--
-- Name: resultados_simulacion_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.resultados_simulacion_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;

--
-- Name: resultados_simulacion_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.resultados_simulacion_id_seq OWNED BY public.resultados_simulacion.id;

--
-- Name: roles; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.roles (
    id integer NOT NULL,
    nombre character varying(50) NOT NULL,
    descripcion text,
    permisos jsonb
);

--
-- Name: roles_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.roles_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;

--
-- Name: roles_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.roles_id_seq OWNED BY public.roles.id;

--
-- Name: sectores_hidraulicos; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.sectores_hidraulicos (
    id integer NOT NULL,
    municipio_id integer,
    nombre character varying(100) NOT NULL,
    geom public.geometry(Polygon,4326),
    nodo_entrada character varying(50),
    activo boolean DEFAULT true
);

--
-- Name: sectores_hidraulicos_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.sectores_hidraulicos_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;

--
-- Name: sectores_hidraulicos_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.sectores_hidraulicos_id_seq OWNED BY public.sectores_hidraulicos.id;

--
-- Name: simulaciones; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.simulaciones (
    id integer NOT NULL,
    municipio_id integer,
    "timestamp" timestamp with time zone DEFAULT now() NOT NULL,
    duracion_horas integer,
    tipo character varying(30) DEFAULT 'steady'::character varying,
    archivo_inp character varying(500),
    parametros jsonb,
    nodos_simulados integer,
    estado character varying(20) DEFAULT 'completada'::character varying,
    error_mensaje text,
    ejecutada_en timestamp with time zone DEFAULT now(),
    created_at timestamp with time zone DEFAULT now(),
    CONSTRAINT simulaciones_estado_check CHECK ((estado IN ('en_proceso', 'completada', 'error', 'cancelada'))),
    CONSTRAINT simulaciones_tipo_check CHECK ((tipo IN ('steady', 'extended', 'quality', 'fire_flow')))
);

--
-- Name: simulaciones_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.simulaciones_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;

--
-- Name: simulaciones_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.simulaciones_id_seq OWNED BY public.simulaciones.id;

--
-- Name: tareas_async; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.tareas_async (
    id character varying(50) NOT NULL,
    tipo_tarea character varying(50) NOT NULL,
    referencia_id integer NOT NULL,
    municipio_id integer,
    estado character varying(20) DEFAULT 'PENDIENTE'::character varying,
    resultado jsonb,
    error text,
    creado_en timestamp with time zone DEFAULT now(),
    actualizado_en timestamp with time zone,
    nombre_tarea character varying(150),
    intentos integer DEFAULT 0 NOT NULL,
    limite_s integer,
    iniciado_en timestamp with time zone
);

--
-- Name: COLUMN tareas_async.intentos; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.tareas_async.intentos IS 'Veces que un worker empezó la tarea. Más de una significa que Celery la reentregó (worker caído) o la reintentó.';

--
-- Name: COLUMN tareas_async.limite_s; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.tareas_async.limite_s IS 'Límite duro de tiempo de la tarea (s) al encolarla. La limpieza marca FAILED a las 2× sin respuesta.';

--
-- Name: telemetria_promedios; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.telemetria_promedios (
    id bigint NOT NULL,
    municipio_id integer NOT NULL,
    nodo_id character varying(50) NOT NULL,
    ventana_inicio timestamp with time zone NOT NULL,
    ventana_fin timestamp with time zone NOT NULL,
    tipo_sensor character varying(20) NOT NULL,
    valor_prom numeric(10,4),
    valor_min numeric(10,4),
    valor_max numeric(10,4),
    muestras integer
);

--
-- Name: TABLE telemetria_promedios; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON TABLE public.telemetria_promedios IS 'Agregados 5min/1h de telemetría. Retención: 2 años.';

--
-- Name: COLUMN telemetria_promedios.ventana_inicio; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.telemetria_promedios.ventana_inicio IS 'Inicio de la ventana de agregación (tumbling window, UTC).';

--
-- Name: COLUMN telemetria_promedios.muestras; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.telemetria_promedios.muestras IS 'Cantidad de lecturas crudas agregadas en esta ventana.';

--
-- Name: telemetria_promedios_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.telemetria_promedios_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;

--
-- Name: telemetria_promedios_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.telemetria_promedios_id_seq OWNED BY public.telemetria_promedios.id;

--
-- Name: telemetria_raw; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.telemetria_raw (
    id bigint NOT NULL,
    municipio_id integer NOT NULL,
    nodo_id character varying(50) NOT NULL,
    "timestamp" timestamp with time zone NOT NULL,
    tipo_sensor character varying(20),
    valor numeric(10,4),
    calidad_dato character varying(20) DEFAULT 'valido'::character varying,
    recibido_en timestamp with time zone DEFAULT now(),
    CONSTRAINT telemetria_raw_tipo_sensor_check CHECK ((tipo_sensor IN ('presion', 'caudal', 'cloro')))
);

--
-- Name: TABLE telemetria_raw; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON TABLE public.telemetria_raw IS 'Datos crudos de sensores IoT/SCADA. Retención: 7 días (limpieza vía Celery).';

--
-- Name: COLUMN telemetria_raw.calidad_dato; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.telemetria_raw.calidad_dato IS 'Estado del dato: valido, fuera_rango, desconectado, calibrando.';

--
-- Name: COLUMN telemetria_raw.recibido_en; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.telemetria_raw.recibido_en IS 'Timestamp de recepción en servidor (UTC).';

--
-- Name: telemetria_raw_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.telemetria_raw_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;

--
-- Name: telemetria_raw_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.telemetria_raw_id_seq OWNED BY public.telemetria_raw.id;

--
-- Name: usuarios; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.usuarios (
    id integer NOT NULL,
    rol_id integer NOT NULL,
    username character varying(100) NOT NULL,
    email character varying(255) NOT NULL,
    nombre_completo character varying(255),
    hashed_password character varying(255) NOT NULL,
    activo boolean DEFAULT true,
    ultimo_acceso timestamp with time zone,
    ultimo_login timestamp with time zone,
    created_at timestamp with time zone DEFAULT now()
);

--
-- Name: usuarios_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.usuarios_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;

--
-- Name: usuarios_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.usuarios_id_seq OWNED BY public.usuarios.id;

--
-- Name: vista_ultimos_resultados; Type: VIEW; Schema: public; Owner: -
--

CREATE VIEW public.vista_ultimos_resultados AS
 SELECT DISTINCT ON (r.nodo_id) r.id,
    r.municipio_id,
    r.nodo_id,
    r."timestamp",
    r.presion,
    r.demanda,
    r.calidad,
    r.edad_agua,
    n.tipo AS nodo_tipo,
    n.elevacion,
    n.geom
   FROM (public.resultados_simulacion r
     JOIN public.nodos n ON ((((n.id)::text = (r.nodo_id)::text) AND (n.municipio_id = r.municipio_id))))
  ORDER BY r.nodo_id, r."timestamp" DESC;

--
-- Name: vista_nodos_criticos; Type: VIEW; Schema: public; Owner: -
--

CREATE VIEW public.vista_nodos_criticos AS
 SELECT v.municipio_id,
    v.nodo_id,
    v.presion,
    v.nodo_tipo,
    v.elevacion,
    public.st_x(v.geom) AS longitud,
    public.st_y(v.geom) AS latitud,
        CASE
            WHEN (v.presion IS NULL) THEN 'sin_datos'::text
            WHEN ((v.nodo_tipo)::text <> 'junction'::text) THEN 'no_aplica'::text
            WHEN (v.presion < public.presion_minima_red(v.municipio_id)) THEN 'critica_baja'::text
            WHEN (v.presion > public.presion_maxima_estatica()) THEN 'critica_alta'::text
            WHEN (public.presion_minima_red(v.municipio_id) IS NULL) THEN 'sin_regla'::text
            ELSE 'normal'::text
        END AS estado_presion
   FROM public.vista_ultimos_resultados v;

--
-- Name: vista_resumen_municipio; Type: VIEW; Schema: public; Owner: -
--

CREATE VIEW public.vista_resumen_municipio AS
 SELECT m.id AS municipio_id,
    m.codigo,
    m.nombre,
    ( SELECT count(*) AS count
           FROM public.nodos n
          WHERE (n.municipio_id = m.id)) AS total_nodos,
    ( SELECT count(*) AS count
           FROM public.tuberias t
          WHERE (t.municipio_id = m.id)) AS total_tuberias,
    ( SELECT count(DISTINCT r.nodo_id) AS count
           FROM public.resultados_simulacion r
          WHERE (r.municipio_id = m.id)) AS nodos_simulados,
    u.presion_promedio,
    u.presion_min,
    u.presion_max,
        CASE
            WHEN (public.presion_minima_red(m.id) IS NULL) THEN NULL::bigint
            ELSE u.nodos_bajo
        END AS nodos_presion_baja,
    u.ultima_simulacion
   FROM (public.municipios m
     LEFT JOIN LATERAL ( SELECT round(avg(v.presion), 2) AS presion_promedio,
            min(v.presion) AS presion_min,
            max(v.presion) AS presion_max,
            count(DISTINCT
                CASE
                    WHEN (((v.nodo_tipo)::text = 'junction'::text) AND (v.presion < public.presion_minima_red(m.id))) THEN v.nodo_id
                    ELSE NULL::character varying
                END) AS nodos_bajo,
            max(v."timestamp") AS ultima_simulacion
           FROM public.vista_ultimos_resultados v
          WHERE (v.municipio_id = m.id)) u ON (true));

--
-- Name: alertas id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.alertas ALTER COLUMN id SET DEFAULT nextval('public.alertas_id_seq'::regclass);

--
-- Name: audit_findings id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.audit_findings ALTER COLUMN id SET DEFAULT nextval('public.audit_findings_id_seq'::regclass);

--
-- Name: audit_projects id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.audit_projects ALTER COLUMN id SET DEFAULT nextval('public.audit_projects_id_seq'::regclass);

--
-- Name: audit_rules id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.audit_rules ALTER COLUMN id SET DEFAULT nextval('public.audit_rules_id_seq'::regclass);

--
-- Name: audit_runs id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.audit_runs ALTER COLUMN id SET DEFAULT nextval('public.audit_runs_id_seq'::regclass);

--
-- Name: balance_hidrico id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.balance_hidrico ALTER COLUMN id SET DEFAULT nextval('public.balance_hidrico_id_seq'::regclass);

--
-- Name: bitacora_accesos id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.bitacora_accesos ALTER COLUMN id SET DEFAULT nextval('public.bitacora_accesos_id_seq'::regclass);

--
-- Name: calibraciones id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.calibraciones ALTER COLUMN id SET DEFAULT nextval('public.calibraciones_id_seq'::regclass);

--
-- Name: comandos_scada id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.comandos_scada ALTER COLUMN id SET DEFAULT nextval('public.comandos_scada_id_seq'::regclass);

--
-- Name: configuracion_alertas id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.configuracion_alertas ALTER COLUMN id SET DEFAULT nextval('public.configuracion_alertas_id_seq'::regclass);

--
-- Name: configuracion_calidad id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.configuracion_calidad ALTER COLUMN id SET DEFAULT nextval('public.configuracion_calidad_id_seq'::regclass);

--
-- Name: cuadrillas id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.cuadrillas ALTER COLUMN id SET DEFAULT nextval('public.cuadrillas_id_seq'::regclass);

--
-- Name: datos_facturacion id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.datos_facturacion ALTER COLUMN id SET DEFAULT nextval('public.datos_facturacion_id_seq'::regclass);

--
-- Name: detecciones_anomalias id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.detecciones_anomalias ALTER COLUMN id SET DEFAULT nextval('public.detecciones_anomalias_id_seq'::regclass);

--
-- Name: escenarios id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.escenarios ALTER COLUMN id SET DEFAULT nextval('public.escenarios_id_seq'::regclass);

--
-- Name: mediciones_campo id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.mediciones_campo ALTER COLUMN id SET DEFAULT nextval('public.mediciones_campo_id_seq'::regclass);

--
-- Name: modificaciones_escenario id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.modificaciones_escenario ALTER COLUMN id SET DEFAULT nextval('public.modificaciones_escenario_id_seq'::regclass);

--
-- Name: municipios id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.municipios ALTER COLUMN id SET DEFAULT nextval('public.municipios_id_seq'::regclass);

--
-- Name: nodos_ajustados id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.nodos_ajustados ALTER COLUMN id SET DEFAULT nextval('public.nodos_ajustados_id_seq'::regclass);

--
-- Name: ordenes id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ordenes ALTER COLUMN id SET DEFAULT nextval('public.ordenes_id_seq'::regclass);

--
-- Name: patrones_demanda id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.patrones_demanda ALTER COLUMN id SET DEFAULT nextval('public.patrones_demanda_id_seq'::regclass);

--
-- Name: planes_visita id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.planes_visita ALTER COLUMN id SET DEFAULT nextval('public.planes_visita_id_seq'::regclass);

--
-- Name: planes_visita_enlaces id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.planes_visita_enlaces ALTER COLUMN id SET DEFAULT nextval('public.planes_visita_enlaces_id_seq'::regclass);

--
-- Name: planes_visita_puntos id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.planes_visita_puntos ALTER COLUMN id SET DEFAULT nextval('public.planes_visita_puntos_id_seq'::regclass);

--
-- Name: plantillas_reportes id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.plantillas_reportes ALTER COLUMN id SET DEFAULT nextval('public.plantillas_reportes_id_seq'::regclass);

--
-- Name: predicciones_demanda id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.predicciones_demanda ALTER COLUMN id SET DEFAULT nextval('public.predicciones_demanda_id_seq'::regclass);

--
-- Name: reportes_generados id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.reportes_generados ALTER COLUMN id SET DEFAULT nextval('public.reportes_generados_id_seq'::regclass);

--
-- Name: resultados_calidad id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.resultados_calidad ALTER COLUMN id SET DEFAULT nextval('public.resultados_calidad_id_seq'::regclass);

--
-- Name: resultados_escenario id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.resultados_escenario ALTER COLUMN id SET DEFAULT nextval('public.resultados_escenario_id_seq'::regclass);

--
-- Name: resultados_simulacion id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.resultados_simulacion ALTER COLUMN id SET DEFAULT nextval('public.resultados_simulacion_id_seq'::regclass);

--
-- Name: roles id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.roles ALTER COLUMN id SET DEFAULT nextval('public.roles_id_seq'::regclass);

--
-- Name: sectores_hidraulicos id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.sectores_hidraulicos ALTER COLUMN id SET DEFAULT nextval('public.sectores_hidraulicos_id_seq'::regclass);

--
-- Name: simulaciones id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.simulaciones ALTER COLUMN id SET DEFAULT nextval('public.simulaciones_id_seq'::regclass);

--
-- Name: telemetria_promedios id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.telemetria_promedios ALTER COLUMN id SET DEFAULT nextval('public.telemetria_promedios_id_seq'::regclass);

--
-- Name: telemetria_raw id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.telemetria_raw ALTER COLUMN id SET DEFAULT nextval('public.telemetria_raw_id_seq'::regclass);

--
-- Name: usuarios id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.usuarios ALTER COLUMN id SET DEFAULT nextval('public.usuarios_id_seq'::regclass);

--
-- Name: alertas alertas_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.alertas
    ADD CONSTRAINT alertas_pkey PRIMARY KEY (id);

--
-- Name: audit_findings audit_findings_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.audit_findings
    ADD CONSTRAINT audit_findings_pkey PRIMARY KEY (id);

--
-- Name: audit_projects audit_projects_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.audit_projects
    ADD CONSTRAINT audit_projects_pkey PRIMARY KEY (id);

--
-- Name: audit_rules audit_rules_codigo_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.audit_rules
    ADD CONSTRAINT audit_rules_codigo_key UNIQUE (codigo);

--
-- Name: audit_rules audit_rules_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.audit_rules
    ADD CONSTRAINT audit_rules_pkey PRIMARY KEY (id);

--
-- Name: audit_runs audit_runs_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.audit_runs
    ADD CONSTRAINT audit_runs_pkey PRIMARY KEY (id);

--
-- Name: balance_hidrico balance_hidrico_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.balance_hidrico
    ADD CONSTRAINT balance_hidrico_pkey PRIMARY KEY (id);

--
-- Name: bitacora_accesos bitacora_accesos_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.bitacora_accesos
    ADD CONSTRAINT bitacora_accesos_pkey PRIMARY KEY (id);

--
-- Name: calibraciones calibraciones_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.calibraciones
    ADD CONSTRAINT calibraciones_pkey PRIMARY KEY (id);

--
-- Name: comandos_scada comandos_scada_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.comandos_scada
    ADD CONSTRAINT comandos_scada_pkey PRIMARY KEY (id);

--
-- Name: confianza_nodo confianza_nodo_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.confianza_nodo
    ADD CONSTRAINT confianza_nodo_pkey PRIMARY KEY (municipio_id, nodo_id);

--
-- Name: configuracion_alertas configuracion_alertas_municipio_id_tipo_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.configuracion_alertas
    ADD CONSTRAINT configuracion_alertas_municipio_id_tipo_key UNIQUE (municipio_id, tipo);

--
-- Name: configuracion_alertas configuracion_alertas_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.configuracion_alertas
    ADD CONSTRAINT configuracion_alertas_pkey PRIMARY KEY (id);

--
-- Name: configuracion_calidad configuracion_calidad_municipio_id_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.configuracion_calidad
    ADD CONSTRAINT configuracion_calidad_municipio_id_key UNIQUE (municipio_id);

--
-- Name: configuracion_calidad configuracion_calidad_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.configuracion_calidad
    ADD CONSTRAINT configuracion_calidad_pkey PRIMARY KEY (id);

--
-- Name: cuadrillas cuadrillas_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.cuadrillas
    ADD CONSTRAINT cuadrillas_pkey PRIMARY KEY (id);

--
-- Name: datos_facturacion datos_facturacion_municipio_id_conexion_id_periodo_ano_peri_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.datos_facturacion
    ADD CONSTRAINT datos_facturacion_municipio_id_conexion_id_periodo_ano_peri_key UNIQUE (municipio_id, conexion_id, periodo_ano, periodo_mes);

--
-- Name: datos_facturacion datos_facturacion_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.datos_facturacion
    ADD CONSTRAINT datos_facturacion_pkey PRIMARY KEY (id);

--
-- Name: detecciones_anomalias detecciones_anomalias_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.detecciones_anomalias
    ADD CONSTRAINT detecciones_anomalias_pkey PRIMARY KEY (id);

--
-- Name: escenarios escenarios_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.escenarios
    ADD CONSTRAINT escenarios_pkey PRIMARY KEY (id);

--
-- Name: mediciones_campo mediciones_campo_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.mediciones_campo
    ADD CONSTRAINT mediciones_campo_pkey PRIMARY KEY (id);

--
-- Name: modificaciones_escenario modificaciones_escenario_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.modificaciones_escenario
    ADD CONSTRAINT modificaciones_escenario_pkey PRIMARY KEY (id);

--
-- Name: municipios municipios_codigo_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.municipios
    ADD CONSTRAINT municipios_codigo_key UNIQUE (codigo);

--
-- Name: municipios municipios_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.municipios
    ADD CONSTRAINT municipios_pkey PRIMARY KEY (id);

--
-- Name: nodos_ajustados nodos_ajustados_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.nodos_ajustados
    ADD CONSTRAINT nodos_ajustados_pkey PRIMARY KEY (id);

--
-- Name: nodos nodos_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.nodos
    ADD CONSTRAINT nodos_pkey PRIMARY KEY (municipio_id, id);

--
-- Name: ordenes ordenes_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ordenes
    ADD CONSTRAINT ordenes_pkey PRIMARY KEY (id);

--
-- Name: patrones_demanda patrones_demanda_municipio_id_nombre_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.patrones_demanda
    ADD CONSTRAINT patrones_demanda_municipio_id_nombre_key UNIQUE (municipio_id, nombre);

--
-- Name: patrones_demanda patrones_demanda_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.patrones_demanda
    ADD CONSTRAINT patrones_demanda_pkey PRIMARY KEY (id);

--
-- Name: planes_visita_enlaces planes_visita_enlaces_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.planes_visita_enlaces
    ADD CONSTRAINT planes_visita_enlaces_pkey PRIMARY KEY (id);

--
-- Name: planes_visita_enlaces planes_visita_enlaces_token_sha256_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.planes_visita_enlaces
    ADD CONSTRAINT planes_visita_enlaces_token_sha256_key UNIQUE (token_sha256);

--
-- Name: planes_visita planes_visita_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.planes_visita
    ADD CONSTRAINT planes_visita_pkey PRIMARY KEY (id);

--
-- Name: planes_visita_puntos planes_visita_puntos_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.planes_visita_puntos
    ADD CONSTRAINT planes_visita_puntos_pkey PRIMARY KEY (id);

--
-- Name: planes_visita_puntos planes_visita_puntos_plan_id_nodo_id_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.planes_visita_puntos
    ADD CONSTRAINT planes_visita_puntos_plan_id_nodo_id_key UNIQUE (plan_id, nodo_id);

--
-- Name: plantillas_reportes plantillas_reportes_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.plantillas_reportes
    ADD CONSTRAINT plantillas_reportes_pkey PRIMARY KEY (id);

--
-- Name: predicciones_demanda predicciones_demanda_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.predicciones_demanda
    ADD CONSTRAINT predicciones_demanda_pkey PRIMARY KEY (id);

--
-- Name: reportes_generados reportes_generados_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.reportes_generados
    ADD CONSTRAINT reportes_generados_pkey PRIMARY KEY (id);

--
-- Name: resultados_calidad resultados_calidad_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.resultados_calidad
    ADD CONSTRAINT resultados_calidad_pkey PRIMARY KEY (id);

--
-- Name: resultados_escenario resultados_escenario_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.resultados_escenario
    ADD CONSTRAINT resultados_escenario_pkey PRIMARY KEY (id);

--
-- Name: resultados_simulacion resultados_simulacion_municipio_id_nodo_id_timestamp_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.resultados_simulacion
    ADD CONSTRAINT resultados_simulacion_municipio_id_nodo_id_timestamp_key UNIQUE (municipio_id, nodo_id, "timestamp");

--
-- Name: resultados_simulacion resultados_simulacion_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.resultados_simulacion
    ADD CONSTRAINT resultados_simulacion_pkey PRIMARY KEY (id);

--
-- Name: roles roles_nombre_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.roles
    ADD CONSTRAINT roles_nombre_key UNIQUE (nombre);

--
-- Name: roles roles_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.roles
    ADD CONSTRAINT roles_pkey PRIMARY KEY (id);

--
-- Name: sectores_hidraulicos sectores_hidraulicos_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.sectores_hidraulicos
    ADD CONSTRAINT sectores_hidraulicos_pkey PRIMARY KEY (id);

--
-- Name: simulaciones simulaciones_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.simulaciones
    ADD CONSTRAINT simulaciones_pkey PRIMARY KEY (id);

--
-- Name: tareas_async tareas_async_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tareas_async
    ADD CONSTRAINT tareas_async_pkey PRIMARY KEY (id);

--
-- Name: telemetria_promedios telemetria_promedios_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.telemetria_promedios
    ADD CONSTRAINT telemetria_promedios_pkey PRIMARY KEY (id);

--
-- Name: telemetria_raw telemetria_raw_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.telemetria_raw
    ADD CONSTRAINT telemetria_raw_pkey PRIMARY KEY (id);

--
-- Name: tuberias tuberias_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tuberias
    ADD CONSTRAINT tuberias_pkey PRIMARY KEY (municipio_id, id);

--
-- Name: resultados_simulacion uq_resultados_municipio_nodo_ts; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.resultados_simulacion
    ADD CONSTRAINT uq_resultados_municipio_nodo_ts UNIQUE (municipio_id, nodo_id, "timestamp");

--
-- Name: telemetria_promedios uq_telemetria_ventana; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.telemetria_promedios
    ADD CONSTRAINT uq_telemetria_ventana UNIQUE (municipio_id, nodo_id, tipo_sensor, ventana_inicio);

--
-- Name: usuarios usuarios_email_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.usuarios
    ADD CONSTRAINT usuarios_email_key UNIQUE (email);

--
-- Name: usuarios usuarios_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.usuarios
    ADD CONSTRAINT usuarios_pkey PRIMARY KEY (id);

--
-- Name: usuarios usuarios_username_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.usuarios
    ADD CONSTRAINT usuarios_username_key UNIQUE (username);

--
-- Name: idx_alertas_activa; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_alertas_activa ON public.alertas USING btree (activa, created_at DESC);

--
-- Name: idx_alertas_municipio; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_alertas_municipio ON public.alertas USING btree (municipio_id);

--
-- Name: idx_alertas_origen; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_alertas_origen ON public.alertas USING btree (origen, activa, created_at DESC);

--
-- Name: idx_alertas_timestamp; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_alertas_timestamp ON public.alertas USING btree (created_at DESC);

--
-- Name: idx_audit_findings_run; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_audit_findings_run ON public.audit_findings USING btree (run_id, severidad);

--
-- Name: idx_audit_runs_huella; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_audit_runs_huella ON public.audit_runs USING btree (huella_sha256);

--
-- Name: idx_audit_runs_project; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_audit_runs_project ON public.audit_runs USING btree (project_id, iniciado_en DESC);

--
-- Name: idx_balance_municipio; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_balance_municipio ON public.balance_hidrico USING btree (municipio_id, "timestamp" DESC);

--
-- Name: idx_balance_ts; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_balance_ts ON public.balance_hidrico USING btree ("timestamp" DESC);

--
-- Name: idx_bitacora_accesos_accion; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_bitacora_accesos_accion ON public.bitacora_accesos USING btree (accion, fecha DESC);

--
-- Name: idx_bitacora_accesos_fecha; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_bitacora_accesos_fecha ON public.bitacora_accesos USING btree (fecha DESC);

--
-- Name: idx_bitacora_accesos_usuario; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_bitacora_accesos_usuario ON public.bitacora_accesos USING btree (usuario_id, fecha DESC);

--
-- Name: idx_calibraciones_estado; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_calibraciones_estado ON public.calibraciones USING btree (estado);

--
-- Name: idx_calibraciones_municipio; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_calibraciones_municipio ON public.calibraciones USING btree (municipio_id);

--
-- Name: idx_calibraciones_periodo; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_calibraciones_periodo ON public.calibraciones USING btree (periodo_ano, periodo_mes);

--
-- Name: idx_calidad_nodo; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_calidad_nodo ON public.resultados_calidad USING btree (nodo_id, "timestamp" DESC);

--
-- Name: idx_calidad_timestamp; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_calidad_timestamp ON public.resultados_calidad USING btree ("timestamp" DESC);

--
-- Name: idx_calidad_ts; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_calidad_ts ON public.resultados_calidad USING btree ("timestamp" DESC);

--
-- Name: idx_comandos_scada_estado; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_comandos_scada_estado ON public.comandos_scada USING btree (estado);

--
-- Name: idx_comandos_scada_municipio; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_comandos_scada_municipio ON public.comandos_scada USING btree (municipio_id, creado_en DESC);

--
-- Name: idx_comandos_scada_valvula; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_comandos_scada_valvula ON public.comandos_scada USING btree (valvula_id, creado_en DESC);

--
-- Name: idx_confianza_municipio_nivel; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_confianza_municipio_nivel ON public.confianza_nodo USING btree (municipio_id, nivel);

--
-- Name: idx_det_anomalias_is_anomaly; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_det_anomalias_is_anomaly ON public.detecciones_anomalias USING btree (is_anomaly) WHERE (is_anomaly = true);

--
-- Name: idx_det_anomalias_nodo_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_det_anomalias_nodo_id ON public.detecciones_anomalias USING btree (nodo_id);

--
-- Name: idx_det_anomalias_nodo_ts; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_det_anomalias_nodo_ts ON public.detecciones_anomalias USING btree (nodo_id, "timestamp" DESC);

--
-- Name: idx_det_anomalias_timestamp; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_det_anomalias_timestamp ON public.detecciones_anomalias USING btree ("timestamp" DESC);

--
-- Name: idx_escenarios_estado; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_escenarios_estado ON public.escenarios USING btree (estado);

--
-- Name: idx_escenarios_municipio; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_escenarios_municipio ON public.escenarios USING btree (municipio_id);

--
-- Name: idx_facturacion_conexion; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_facturacion_conexion ON public.datos_facturacion USING btree (conexion_id);

--
-- Name: idx_facturacion_municipio; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_facturacion_municipio ON public.datos_facturacion USING btree (municipio_id);

--
-- Name: idx_facturacion_nodo; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_facturacion_nodo ON public.datos_facturacion USING btree (nodo_epanet_id);

--
-- Name: idx_facturacion_periodo; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_facturacion_periodo ON public.datos_facturacion USING btree (periodo_ano, periodo_mes);

--
-- Name: idx_med_campo_lote; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_med_campo_lote ON public.mediciones_campo USING btree (lote_id);

--
-- Name: idx_med_campo_mun_nodo_fecha; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_med_campo_mun_nodo_fecha ON public.mediciones_campo USING btree (municipio_id, nodo_id, fecha_hora DESC);

--
-- Name: idx_med_campo_plan; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_med_campo_plan ON public.mediciones_campo USING btree (plan_visita_id, nodo_id) WHERE (plan_visita_id IS NOT NULL);

--
-- Name: idx_modif_escenario; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_modif_escenario ON public.modificaciones_escenario USING btree (escenario_id);

--
-- Name: idx_municipios_activo; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_municipios_activo ON public.municipios USING btree (activo);

--
-- Name: idx_municipios_codigo; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_municipios_codigo ON public.municipios USING btree (codigo);

--
-- Name: idx_nodos_ajustados_cal; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_nodos_ajustados_cal ON public.nodos_ajustados USING btree (calibracion_id);

--
-- Name: idx_nodos_ajustados_nodo; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_nodos_ajustados_nodo ON public.nodos_ajustados USING btree (nodo_id);

--
-- Name: idx_nodos_geom; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_nodos_geom ON public.nodos USING gist (geom);

--
-- Name: idx_nodos_municipio; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_nodos_municipio ON public.nodos USING btree (municipio_id);

--
-- Name: idx_nodos_tipo; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_nodos_tipo ON public.nodos USING btree (tipo);

--
-- Name: idx_ordenes_estado; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_ordenes_estado ON public.ordenes USING btree (estado);

--
-- Name: idx_ordenes_municipio; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_ordenes_municipio ON public.ordenes USING btree (municipio_id);

--
-- Name: idx_ordenes_prioridad; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_ordenes_prioridad ON public.ordenes USING btree (prioridad);

--
-- Name: idx_planes_visita_enlaces_plan; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_planes_visita_enlaces_plan ON public.planes_visita_enlaces USING btree (plan_id);

--
-- Name: idx_planes_visita_puntos_plan; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_planes_visita_puntos_plan ON public.planes_visita_puntos USING btree (plan_id, orden);

--
-- Name: idx_planes_visita_red; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_planes_visita_red ON public.planes_visita USING btree (red_id, creado_en DESC);

--
-- Name: idx_pred_demanda_nodo_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_pred_demanda_nodo_id ON public.predicciones_demanda USING btree (nodo_id);

--
-- Name: idx_pred_demanda_nodo_ts; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_pred_demanda_nodo_ts ON public.predicciones_demanda USING btree (nodo_id, "timestamp" DESC);

--
-- Name: idx_pred_demanda_timestamp; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_pred_demanda_timestamp ON public.predicciones_demanda USING btree ("timestamp" DESC);

--
-- Name: idx_res_esc_delta; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_res_esc_delta ON public.resultados_escenario USING btree (escenario_id, presion_delta_mca);

--
-- Name: idx_res_esc_escenario; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_res_esc_escenario ON public.resultados_escenario USING btree (escenario_id);

--
-- Name: idx_res_esc_nodo; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_res_esc_nodo ON public.resultados_escenario USING btree (escenario_id, nodo_id);

--
-- Name: idx_resultados_municipio; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_resultados_municipio ON public.resultados_simulacion USING btree (municipio_id);

--
-- Name: idx_resultados_nodo_ts; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_resultados_nodo_ts ON public.resultados_simulacion USING btree (nodo_id, "timestamp" DESC);

--
-- Name: idx_resultados_simulacion; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_resultados_simulacion ON public.resultados_simulacion USING btree (simulacion_id);

--
-- Name: idx_resultados_ts; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_resultados_ts ON public.resultados_simulacion USING btree ("timestamp" DESC);

--
-- Name: idx_sectores_geom; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_sectores_geom ON public.sectores_hidraulicos USING gist (geom);

--
-- Name: idx_simulaciones_municipio; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_simulaciones_municipio ON public.simulaciones USING btree (municipio_id);

--
-- Name: idx_simulaciones_timestamp; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_simulaciones_timestamp ON public.simulaciones USING btree ("timestamp" DESC);

--
-- Name: idx_tareas_async_estado; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_tareas_async_estado ON public.tareas_async USING btree (estado, creado_en);

--
-- Name: idx_tareas_async_mun; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_tareas_async_mun ON public.tareas_async USING btree (municipio_id, estado);

--
-- Name: idx_tareas_async_ref; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_tareas_async_ref ON public.tareas_async USING btree (tipo_tarea, referencia_id);

--
-- Name: idx_telem_prom_municipio_nodo_ventana; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_telem_prom_municipio_nodo_ventana ON public.telemetria_promedios USING btree (municipio_id, nodo_id, ventana_inicio DESC);

--
-- Name: idx_telem_prom_ventana_nodo; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_telem_prom_ventana_nodo ON public.telemetria_promedios USING btree (ventana_inicio DESC, nodo_id);

--
-- Name: idx_telem_raw_municipio_nodo_ts; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_telem_raw_municipio_nodo_ts ON public.telemetria_raw USING btree (municipio_id, nodo_id, "timestamp" DESC);

--
-- Name: idx_telem_raw_ts; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_telem_raw_ts ON public.telemetria_raw USING btree ("timestamp" DESC);

--
-- Name: idx_tuberias_geom; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_tuberias_geom ON public.tuberias USING gist (geom);

--
-- Name: idx_tuberias_material; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_tuberias_material ON public.tuberias USING btree (material);

--
-- Name: idx_tuberias_municipio; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_tuberias_municipio ON public.tuberias USING btree (municipio_id);

--
-- Name: idx_usuarios_email; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_usuarios_email ON public.usuarios USING btree (email);

--
-- Name: idx_usuarios_username; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_usuarios_username ON public.usuarios USING btree (username);

--
-- Name: uq_audit_runs_task_id; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX uq_audit_runs_task_id ON public.audit_runs USING btree (task_id) WHERE (task_id IS NOT NULL);

--
-- Name: uq_calibraciones_task_id; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX uq_calibraciones_task_id ON public.calibraciones USING btree (task_id) WHERE (task_id IS NOT NULL);

--
-- Name: uq_med_campo_logger; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX uq_med_campo_logger ON public.mediciones_campo USING btree (municipio_id, nodo_id, instrumento_codigo, fecha_hora) WHERE ((tipo_captura)::text = 'datalogger_csv'::text);

--
-- Name: uq_planes_visita_task; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX uq_planes_visita_task ON public.planes_visita USING btree (simulacion_task_id) WHERE (simulacion_task_id IS NOT NULL);

--
-- Name: uq_reportes_generados_task_id; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX uq_reportes_generados_task_id ON public.reportes_generados USING btree (task_id) WHERE (task_id IS NOT NULL);

--
-- Name: reportes_generados trigger_reportes_inmutables; Type: TRIGGER; Schema: public; Owner: -
--

CREATE TRIGGER trigger_reportes_inmutables BEFORE DELETE OR UPDATE ON public.reportes_generados FOR EACH ROW EXECUTE FUNCTION public.trg_prevent_mod_bloqueado();

--
-- Name: municipios update_municipios_updated_at; Type: TRIGGER; Schema: public; Owner: -
--

CREATE TRIGGER update_municipios_updated_at BEFORE UPDATE ON public.municipios FOR EACH ROW EXECUTE FUNCTION public.update_updated_at();

--
-- Name: alertas alertas_creado_por_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.alertas
    ADD CONSTRAINT alertas_creado_por_fkey FOREIGN KEY (creado_por) REFERENCES public.usuarios(id) ON DELETE SET NULL;

--
-- Name: alertas alertas_municipio_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.alertas
    ADD CONSTRAINT alertas_municipio_id_fkey FOREIGN KEY (municipio_id) REFERENCES public.municipios(id) ON DELETE CASCADE;

--
-- Name: audit_findings audit_findings_project_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.audit_findings
    ADD CONSTRAINT audit_findings_project_id_fkey FOREIGN KEY (project_id) REFERENCES public.audit_projects(id) ON DELETE CASCADE;

--
-- Name: audit_findings audit_findings_run_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.audit_findings
    ADD CONSTRAINT audit_findings_run_id_fkey FOREIGN KEY (run_id) REFERENCES public.audit_runs(id) ON DELETE CASCADE;

--
-- Name: audit_projects audit_projects_creado_por_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.audit_projects
    ADD CONSTRAINT audit_projects_creado_por_fkey FOREIGN KEY (creado_por) REFERENCES public.usuarios(id) ON DELETE SET NULL;

--
-- Name: audit_projects audit_projects_target_municipio_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.audit_projects
    ADD CONSTRAINT audit_projects_target_municipio_id_fkey FOREIGN KEY (target_municipio_id) REFERENCES public.municipios(id) ON DELETE SET NULL;

--
-- Name: audit_rules audit_rules_actualizado_por_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.audit_rules
    ADD CONSTRAINT audit_rules_actualizado_por_fkey FOREIGN KEY (actualizado_por) REFERENCES public.usuarios(id) ON DELETE SET NULL;

--
-- Name: audit_runs audit_runs_iniciado_por_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.audit_runs
    ADD CONSTRAINT audit_runs_iniciado_por_fkey FOREIGN KEY (iniciado_por) REFERENCES public.usuarios(id) ON DELETE SET NULL;

--
-- Name: audit_runs audit_runs_project_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.audit_runs
    ADD CONSTRAINT audit_runs_project_id_fkey FOREIGN KEY (project_id) REFERENCES public.audit_projects(id) ON DELETE CASCADE;

--
-- Name: balance_hidrico balance_hidrico_municipio_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.balance_hidrico
    ADD CONSTRAINT balance_hidrico_municipio_id_fkey FOREIGN KEY (municipio_id) REFERENCES public.municipios(id) ON DELETE CASCADE;

--
-- Name: balance_hidrico balance_hidrico_sector_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.balance_hidrico
    ADD CONSTRAINT balance_hidrico_sector_id_fkey FOREIGN KEY (sector_id) REFERENCES public.sectores_hidraulicos(id);

--
-- Name: bitacora_accesos bitacora_accesos_usuario_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.bitacora_accesos
    ADD CONSTRAINT bitacora_accesos_usuario_id_fkey FOREIGN KEY (usuario_id) REFERENCES public.usuarios(id) ON DELETE SET NULL;

--
-- Name: calibraciones calibraciones_aprobado_por_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.calibraciones
    ADD CONSTRAINT calibraciones_aprobado_por_fkey FOREIGN KEY (aprobado_por) REFERENCES public.usuarios(id) ON DELETE SET NULL;

--
-- Name: calibraciones calibraciones_ejecutado_por_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.calibraciones
    ADD CONSTRAINT calibraciones_ejecutado_por_fkey FOREIGN KEY (ejecutado_por) REFERENCES public.usuarios(id) ON DELETE SET NULL;

--
-- Name: calibraciones calibraciones_municipio_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.calibraciones
    ADD CONSTRAINT calibraciones_municipio_id_fkey FOREIGN KEY (municipio_id) REFERENCES public.municipios(id) ON DELETE CASCADE;

--
-- Name: comandos_scada comandos_scada_escenario_temporal_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.comandos_scada
    ADD CONSTRAINT comandos_scada_escenario_temporal_id_fkey FOREIGN KEY (escenario_temporal_id) REFERENCES public.escenarios(id) ON DELETE SET NULL;

--
-- Name: comandos_scada comandos_scada_municipio_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.comandos_scada
    ADD CONSTRAINT comandos_scada_municipio_id_fkey FOREIGN KEY (municipio_id) REFERENCES public.municipios(id);

--
-- Name: comandos_scada comandos_scada_usuario_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.comandos_scada
    ADD CONSTRAINT comandos_scada_usuario_id_fkey FOREIGN KEY (usuario_id) REFERENCES public.usuarios(id);

--
-- Name: confianza_nodo confianza_nodo_calibracion_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.confianza_nodo
    ADD CONSTRAINT confianza_nodo_calibracion_id_fkey FOREIGN KEY (calibracion_id) REFERENCES public.calibraciones(id) ON DELETE SET NULL;

--
-- Name: confianza_nodo confianza_nodo_municipio_id_nodo_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.confianza_nodo
    ADD CONSTRAINT confianza_nodo_municipio_id_nodo_id_fkey FOREIGN KEY (municipio_id, nodo_id) REFERENCES public.nodos(municipio_id, id) ON DELETE CASCADE;

--
-- Name: configuracion_alertas configuracion_alertas_municipio_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.configuracion_alertas
    ADD CONSTRAINT configuracion_alertas_municipio_id_fkey FOREIGN KEY (municipio_id) REFERENCES public.municipios(id) ON DELETE CASCADE;

--
-- Name: configuracion_calidad configuracion_calidad_municipio_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.configuracion_calidad
    ADD CONSTRAINT configuracion_calidad_municipio_id_fkey FOREIGN KEY (municipio_id) REFERENCES public.municipios(id);

--
-- Name: cuadrillas cuadrillas_municipio_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.cuadrillas
    ADD CONSTRAINT cuadrillas_municipio_id_fkey FOREIGN KEY (municipio_id) REFERENCES public.municipios(id) ON DELETE CASCADE;

--
-- Name: datos_facturacion datos_facturacion_municipio_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.datos_facturacion
    ADD CONSTRAINT datos_facturacion_municipio_id_fkey FOREIGN KEY (municipio_id) REFERENCES public.municipios(id) ON DELETE CASCADE;

--
-- Name: detecciones_anomalias detecciones_anomalias_municipio_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.detecciones_anomalias
    ADD CONSTRAINT detecciones_anomalias_municipio_id_fkey FOREIGN KEY (municipio_id) REFERENCES public.municipios(id) ON DELETE SET NULL;

--
-- Name: escenarios escenarios_creado_por_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.escenarios
    ADD CONSTRAINT escenarios_creado_por_fkey FOREIGN KEY (creado_por) REFERENCES public.usuarios(id);

--
-- Name: escenarios escenarios_municipio_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.escenarios
    ADD CONSTRAINT escenarios_municipio_id_fkey FOREIGN KEY (municipio_id) REFERENCES public.municipios(id);

--
-- Name: telemetria_promedios fk_telem_prom_nodo; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.telemetria_promedios
    ADD CONSTRAINT fk_telem_prom_nodo FOREIGN KEY (municipio_id, nodo_id) REFERENCES public.nodos(municipio_id, id) ON DELETE CASCADE;

--
-- Name: mediciones_campo mediciones_campo_municipio_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.mediciones_campo
    ADD CONSTRAINT mediciones_campo_municipio_id_fkey FOREIGN KEY (municipio_id) REFERENCES public.municipios(id) ON DELETE CASCADE;

--
-- Name: mediciones_campo mediciones_campo_municipio_id_nodo_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.mediciones_campo
    ADD CONSTRAINT mediciones_campo_municipio_id_nodo_id_fkey FOREIGN KEY (municipio_id, nodo_id) REFERENCES public.nodos(municipio_id, id) ON DELETE CASCADE;

--
-- Name: mediciones_campo mediciones_campo_operario_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.mediciones_campo
    ADD CONSTRAINT mediciones_campo_operario_id_fkey FOREIGN KEY (operario_id) REFERENCES public.usuarios(id) ON DELETE SET NULL;

--
-- Name: mediciones_campo mediciones_campo_plan_visita_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.mediciones_campo
    ADD CONSTRAINT mediciones_campo_plan_visita_id_fkey FOREIGN KEY (plan_visita_id) REFERENCES public.planes_visita(id) ON DELETE SET NULL;

--
-- Name: modificaciones_escenario modificaciones_escenario_escenario_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.modificaciones_escenario
    ADD CONSTRAINT modificaciones_escenario_escenario_id_fkey FOREIGN KEY (escenario_id) REFERENCES public.escenarios(id) ON DELETE CASCADE;

--
-- Name: nodos_ajustados nodos_ajustados_calibracion_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.nodos_ajustados
    ADD CONSTRAINT nodos_ajustados_calibracion_id_fkey FOREIGN KEY (calibracion_id) REFERENCES public.calibraciones(id) ON DELETE CASCADE;

--
-- Name: nodos nodos_municipio_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.nodos
    ADD CONSTRAINT nodos_municipio_id_fkey FOREIGN KEY (municipio_id) REFERENCES public.municipios(id) ON DELETE CASCADE;

--
-- Name: ordenes ordenes_alerta_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ordenes
    ADD CONSTRAINT ordenes_alerta_id_fkey FOREIGN KEY (alerta_id) REFERENCES public.alertas(id) ON DELETE SET NULL;

--
-- Name: ordenes ordenes_cuadrilla_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ordenes
    ADD CONSTRAINT ordenes_cuadrilla_id_fkey FOREIGN KEY (cuadrilla_id) REFERENCES public.cuadrillas(id);

--
-- Name: ordenes ordenes_municipio_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ordenes
    ADD CONSTRAINT ordenes_municipio_id_fkey FOREIGN KEY (municipio_id) REFERENCES public.municipios(id) ON DELETE CASCADE;

--
-- Name: patrones_demanda patrones_demanda_municipio_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.patrones_demanda
    ADD CONSTRAINT patrones_demanda_municipio_id_fkey FOREIGN KEY (municipio_id) REFERENCES public.municipios(id) ON DELETE CASCADE;

--
-- Name: planes_visita planes_visita_cerrado_por_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.planes_visita
    ADD CONSTRAINT planes_visita_cerrado_por_fkey FOREIGN KEY (cerrado_por) REFERENCES public.usuarios(id) ON DELETE SET NULL;

--
-- Name: planes_visita planes_visita_creado_por_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.planes_visita
    ADD CONSTRAINT planes_visita_creado_por_fkey FOREIGN KEY (creado_por) REFERENCES public.usuarios(id) ON DELETE SET NULL;

--
-- Name: planes_visita_enlaces planes_visita_enlaces_creado_por_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.planes_visita_enlaces
    ADD CONSTRAINT planes_visita_enlaces_creado_por_fkey FOREIGN KEY (creado_por) REFERENCES public.usuarios(id) ON DELETE SET NULL;

--
-- Name: planes_visita_enlaces planes_visita_enlaces_plan_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.planes_visita_enlaces
    ADD CONSTRAINT planes_visita_enlaces_plan_id_fkey FOREIGN KEY (plan_id) REFERENCES public.planes_visita(id) ON DELETE CASCADE;

--
-- Name: planes_visita_enlaces planes_visita_enlaces_revocado_por_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.planes_visita_enlaces
    ADD CONSTRAINT planes_visita_enlaces_revocado_por_fkey FOREIGN KEY (revocado_por) REFERENCES public.usuarios(id) ON DELETE SET NULL;

--
-- Name: planes_visita_puntos planes_visita_puntos_plan_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.planes_visita_puntos
    ADD CONSTRAINT planes_visita_puntos_plan_id_fkey FOREIGN KEY (plan_id) REFERENCES public.planes_visita(id) ON DELETE CASCADE;

--
-- Name: planes_visita_puntos planes_visita_puntos_red_id_nodo_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.planes_visita_puntos
    ADD CONSTRAINT planes_visita_puntos_red_id_nodo_id_fkey FOREIGN KEY (red_id, nodo_id) REFERENCES public.nodos(municipio_id, id) ON DELETE CASCADE;

--
-- Name: planes_visita planes_visita_red_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.planes_visita
    ADD CONSTRAINT planes_visita_red_id_fkey FOREIGN KEY (red_id) REFERENCES public.municipios(id) ON DELETE CASCADE;

--
-- Name: predicciones_demanda predicciones_demanda_municipio_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.predicciones_demanda
    ADD CONSTRAINT predicciones_demanda_municipio_id_fkey FOREIGN KEY (municipio_id) REFERENCES public.municipios(id) ON DELETE SET NULL;

--
-- Name: reportes_generados reportes_generados_municipio_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.reportes_generados
    ADD CONSTRAINT reportes_generados_municipio_id_fkey FOREIGN KEY (municipio_id) REFERENCES public.municipios(id);

--
-- Name: reportes_generados reportes_generados_plantilla_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.reportes_generados
    ADD CONSTRAINT reportes_generados_plantilla_id_fkey FOREIGN KEY (plantilla_id) REFERENCES public.plantillas_reportes(id);

--
-- Name: resultados_calidad resultados_calidad_municipio_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.resultados_calidad
    ADD CONSTRAINT resultados_calidad_municipio_id_fkey FOREIGN KEY (municipio_id) REFERENCES public.municipios(id) ON DELETE CASCADE;

--
-- Name: resultados_calidad resultados_calidad_municipio_id_nodo_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.resultados_calidad
    ADD CONSTRAINT resultados_calidad_municipio_id_nodo_id_fkey FOREIGN KEY (municipio_id, nodo_id) REFERENCES public.nodos(municipio_id, id) ON DELETE CASCADE;

--
-- Name: resultados_escenario resultados_escenario_escenario_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.resultados_escenario
    ADD CONSTRAINT resultados_escenario_escenario_id_fkey FOREIGN KEY (escenario_id) REFERENCES public.escenarios(id) ON DELETE CASCADE;

--
-- Name: resultados_simulacion resultados_simulacion_municipio_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.resultados_simulacion
    ADD CONSTRAINT resultados_simulacion_municipio_id_fkey FOREIGN KEY (municipio_id) REFERENCES public.municipios(id) ON DELETE CASCADE;

--
-- Name: resultados_simulacion resultados_simulacion_municipio_id_nodo_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.resultados_simulacion
    ADD CONSTRAINT resultados_simulacion_municipio_id_nodo_id_fkey FOREIGN KEY (municipio_id, nodo_id) REFERENCES public.nodos(municipio_id, id) ON DELETE CASCADE;

--
-- Name: resultados_simulacion resultados_simulacion_simulacion_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.resultados_simulacion
    ADD CONSTRAINT resultados_simulacion_simulacion_id_fkey FOREIGN KEY (simulacion_id) REFERENCES public.simulaciones(id) ON DELETE CASCADE;

--
-- Name: sectores_hidraulicos sectores_hidraulicos_municipio_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.sectores_hidraulicos
    ADD CONSTRAINT sectores_hidraulicos_municipio_id_fkey FOREIGN KEY (municipio_id) REFERENCES public.municipios(id);

--
-- Name: sectores_hidraulicos sectores_hidraulicos_municipio_id_nodo_entrada_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.sectores_hidraulicos
    ADD CONSTRAINT sectores_hidraulicos_municipio_id_nodo_entrada_fkey FOREIGN KEY (municipio_id, nodo_entrada) REFERENCES public.nodos(municipio_id, id);

--
-- Name: simulaciones simulaciones_municipio_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.simulaciones
    ADD CONSTRAINT simulaciones_municipio_id_fkey FOREIGN KEY (municipio_id) REFERENCES public.municipios(id) ON DELETE CASCADE;

--
-- Name: tuberias tuberias_municipio_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tuberias
    ADD CONSTRAINT tuberias_municipio_id_fkey FOREIGN KEY (municipio_id) REFERENCES public.municipios(id) ON DELETE CASCADE;

--
-- Name: usuarios usuarios_rol_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.usuarios
    ADD CONSTRAINT usuarios_rol_id_fkey FOREIGN KEY (rol_id) REFERENCES public.roles(id);

--
-- PostgreSQL database dump complete
--

-- Datos semilla de la cadena legada (sin las columnas con now() por defecto).

-- public.audit_rules: 15 filas
INSERT INTO "public"."audit_rules" ("id", "codigo", "nombre", "norma_referencia", "articulo", "parametro", "escenario", "valor_min", "valor_max", "unidad", "poblacion_min", "poblacion_max", "estado_confirmacion", "nota", "activo", "version", "actualizado_por") VALUES ('10'::integer, 'CONTINUIDAD_TANQUES'::character varying(40), 'Continuidad: ningún tanque se vacía en 72 h'::character varying(200), 'Criterio de interventoría'::character varying(200), NULL, 'nivel_tanque'::character varying(60), 'eps72'::character varying(20), NULL, NULL, 'm'::character varying(20), NULL, NULL, 'confirmado'::character varying(30), 'Se evalúa contra el nivel mínimo declarado de cada tanque en el modelo.'::text, 'true'::boolean, '1'::integer, NULL);
INSERT INTO "public"."audit_rules" ("id", "codigo", "nombre", "norma_referencia", "articulo", "parametro", "escenario", "valor_min", "valor_max", "unidad", "poblacion_min", "poblacion_max", "estado_confirmacion", "nota", "activo", "version", "actualizado_por") VALUES ('11'::integer, 'EMPALME_DELTA_MAX'::character varying(40), 'Caída de presión máxima admisible en usuarios existentes'::character varying(200), 'Criterio de interventoría'::character varying(200), NULL, 'delta_presion'::character varying(60), 'empalme'::character varying(20), NULL, '2.0000'::numeric(12,4), 'mca'::character varying(20), NULL, NULL, 'confirmado'::character varying(30), 'Caída máxima de 2,0 mca en usuarios existentes por el empalme, aprobada por ingeniería para el piloto (migración 022). Además, ningún usuario existente debe quedar bajo la presión mínima del Art. 61.'::text, 'true'::boolean, '2'::integer, NULL);
INSERT INTO "public"."audit_rules" ("id", "codigo", "nombre", "norma_referencia", "articulo", "parametro", "escenario", "valor_min", "valor_max", "unidad", "poblacion_min", "poblacion_max", "estado_confirmacion", "nota", "activo", "version", "actualizado_por") VALUES ('12'::integer, 'CAIDA_CRITICA_OPERACION'::character varying(40), 'Caída de presión crítica en escenarios y telecontrol'::character varying(200), 'Criterio de operación del prestador'::character varying(200), NULL, 'delta_presion'::character varying(60), 'operacion'::character varying(20), NULL, '5.0000'::numeric(12,4), 'mca'::character varying(20), NULL, NULL, 'pendiente_revision_ingeniero'::character varying(30), 'Valor que el código usaba fijo antes de F5 (5 mca): semáforo rojo de los escenarios y nodos críticos del telecontrol. Confirmar con el ingeniero civil.'::text, 'true'::boolean, '1'::integer, NULL);
INSERT INTO "public"."audit_rules" ("id", "codigo", "nombre", "norma_referencia", "articulo", "parametro", "escenario", "valor_min", "valor_max", "unidad", "poblacion_min", "poblacion_max", "estado_confirmacion", "nota", "activo", "version", "actualizado_por") VALUES ('13'::integer, 'CAIDA_RIESGO_TELECONTROL'::character varying(40), 'Caída de presión que rechaza una orden de telecontrol'::character varying(200), 'Criterio de operación del prestador'::character varying(200), NULL, 'delta_presion'::character varying(60), 'operacion'::character varying(20), NULL, '10.0000'::numeric(12,4), 'mca'::character varying(20), NULL, NULL, 'pendiente_revision_ingeniero'::character varying(30), 'Valor que el código usaba fijo antes de F5 (10 mca): la simulación previa rechaza la orden si alguna caída lo iguala o supera. Sin valor, toda orden se rechaza. Confirmar con el ingeniero civil.'::text, 'true'::boolean, '1'::integer, NULL);
INSERT INTO "public"."audit_rules" ("id", "codigo", "nombre", "norma_referencia", "articulo", "parametro", "escenario", "valor_min", "valor_max", "unidad", "poblacion_min", "poblacion_max", "estado_confirmacion", "nota", "activo", "version", "actualizado_por") VALUES ('14'::integer, 'VALIDACION_DELTA_ADVERTENCIA'::character varying(40), 'Diferencia medido − simulado que se marca como advertencia (▲)'::character varying(200), 'Criterio de operación del prestador'::character varying(200), NULL, 'delta_medido_simulado'::character varying(60), 'operacion'::character varying(20), NULL, '2.0000'::numeric(12,4), 'mca'::character varying(20), NULL, NULL, 'pendiente_revision_ingeniero'::character varying(30), 'Valor que el frontend usaba fijo desde la Semana 2 (2 mca): |medido − simulado| mayor que este valor se marca ▲ en /campo y en la capa de confianza. No es una presión de servicio. Confirmar con el ingeniero civil.'::text, 'true'::boolean, '1'::integer, NULL);
INSERT INTO "public"."audit_rules" ("id", "codigo", "nombre", "norma_referencia", "articulo", "parametro", "escenario", "valor_min", "valor_max", "unidad", "poblacion_min", "poblacion_max", "estado_confirmacion", "nota", "activo", "version", "actualizado_por") VALUES ('15'::integer, 'VALIDACION_DELTA_ALARMA'::character varying(40), 'Diferencia medido − simulado que se marca como alarma (■)'::character varying(200), 'Criterio de operación del prestador'::character varying(200), NULL, 'delta_medido_simulado'::character varying(60), 'operacion'::character varying(20), NULL, '5.0000'::numeric(12,4), 'mca'::character varying(20), NULL, NULL, 'pendiente_revision_ingeniero'::character varying(30), 'Valor que el frontend usaba fijo desde la Semana 2 (5 mca): |medido − simulado| mayor que este valor se marca ■ en /campo y en la capa de confianza. No es una presión de servicio. Confirmar con el ingeniero civil.'::text, 'true'::boolean, '1'::integer, NULL);
INSERT INTO "public"."audit_rules" ("id", "codigo", "nombre", "norma_referencia", "articulo", "parametro", "escenario", "valor_min", "valor_max", "unidad", "poblacion_min", "poblacion_max", "estado_confirmacion", "nota", "activo", "version", "actualizado_por") VALUES ('1'::integer, 'P_MIN_DIN_HASTA_12500'::character varying(40), 'Presión dinámica mínima (población ≤ 12.500 hab.)'::character varying(200), 'Res. 0330 de 2017 (MVCT)'::character varying(200), 'Art. 61'::character varying(60), 'presion'::character varying(60), 'qmh'::character varying(20), '10.0000'::numeric(12,4), NULL, 'mca'::character varying(20), NULL, '12500'::integer, 'confirmado'::character varying(30), 'Verificada en concepto SSPD 0000069 de 2020.'::text, 'true'::boolean, '1'::integer, NULL);
INSERT INTO "public"."audit_rules" ("id", "codigo", "nombre", "norma_referencia", "articulo", "parametro", "escenario", "valor_min", "valor_max", "unidad", "poblacion_min", "poblacion_max", "estado_confirmacion", "nota", "activo", "version", "actualizado_por") VALUES ('2'::integer, 'P_MIN_DIN_MAS_12500'::character varying(40), 'Presión dinámica mínima (población > 12.500 hab.)'::character varying(200), 'Res. 0330 de 2017 (MVCT)'::character varying(200), 'Art. 61'::character varying(60), 'presion'::character varying(60), 'qmh'::character varying(20), '15.0000'::numeric(12,4), NULL, 'mca'::character varying(20), '12501'::integer, NULL, 'confirmado'::character varying(30), 'Verificada en concepto SSPD 0000069 de 2020.'::text, 'true'::boolean, '1'::integer, NULL);
INSERT INTO "public"."audit_rules" ("id", "codigo", "nombre", "norma_referencia", "articulo", "parametro", "escenario", "valor_min", "valor_max", "unidad", "poblacion_min", "poblacion_max", "estado_confirmacion", "nota", "activo", "version", "actualizado_por") VALUES ('3'::integer, 'P_MAX_EST'::character varying(40), 'Presión estática máxima'::character varying(200), 'Res. 0330 de 2017 (MVCT)'::character varying(200), 'Art. 62'::character varying(60), 'presion'::character varying(60), 'estatico'::character varying(20), NULL, '50.0000'::numeric(12,4), 'mca'::character varying(20), NULL, NULL, 'confirmado'::character varying(30), 'Sistemas nuevos u optimizaciones; el parágrafo admite excepciones en áreas limitadas.'::text, 'true'::boolean, '1'::integer, NULL);
INSERT INTO "public"."audit_rules" ("id", "codigo", "nombre", "norma_referencia", "articulo", "parametro", "escenario", "valor_min", "valor_max", "unidad", "poblacion_min", "poblacion_max", "estado_confirmacion", "nota", "activo", "version", "actualizado_por") VALUES ('4'::integer, 'V_MIN'::character varying(40), 'Velocidad mínima en tuberías (QMH)'::character varying(200), 'Res. 0330 de 2017 / Res. 0799 de 2021'::character varying(200), NULL, 'velocidad'::character varying(60), 'qmh'::character varying(20), '0.5000'::numeric(12,4), NULL, 'm/s'::character varying(20), NULL, NULL, 'confirmado'::character varying(30), 'Velocidad mínima 0,50 m/s en QMH, aprobada por ingeniería para el piloto (migración 022). Verificar contra la Res. 0330/2017 y la Res. 0799/2021 vigentes.'::text, 'true'::boolean, '2'::integer, NULL);
INSERT INTO "public"."audit_rules" ("id", "codigo", "nombre", "norma_referencia", "articulo", "parametro", "escenario", "valor_min", "valor_max", "unidad", "poblacion_min", "poblacion_max", "estado_confirmacion", "nota", "activo", "version", "actualizado_por") VALUES ('5'::integer, 'V_MAX'::character varying(40), 'Velocidad máxima en tuberías (QMH)'::character varying(200), 'Res. 0330 de 2017 / Res. 0799 de 2021'::character varying(200), NULL, 'velocidad'::character varying(60), 'qmh'::character varying(20), NULL, '3.0000'::numeric(12,4), 'm/s'::character varying(20), NULL, NULL, 'confirmado'::character varying(30), 'Velocidad máxima 3,00 m/s en QMH, aprobada por ingeniería para el piloto (migración 022). Verificar contra la Res. 0330/2017 y la Res. 0799/2021 vigentes.'::text, 'true'::boolean, '2'::integer, NULL);
INSERT INTO "public"."audit_rules" ("id", "codigo", "nombre", "norma_referencia", "articulo", "parametro", "escenario", "valor_min", "valor_max", "unidad", "poblacion_min", "poblacion_max", "estado_confirmacion", "nota", "activo", "version", "actualizado_por") VALUES ('6'::integer, 'D_MIN'::character varying(40), 'Diámetro interno mínimo en red de distribución'::character varying(200), 'Res. 0330 de 2017 (MVCT)'::character varying(200), 'Art. 63'::character varying(60), 'diametro'::character varying(60), 'diseno'::character varying(20), '75.0000'::numeric(12,4), NULL, 'mm'::character varying(20), NULL, NULL, 'confirmado'::character varying(30), 'Diámetro mínimo 75 mm (3") en red de distribución, aprobado por ingeniería para el piloto (migración 022). Se compara con el diámetro declarado en el .inp.'::text, 'true'::boolean, '2'::integer, NULL);
INSERT INTO "public"."audit_rules" ("id", "codigo", "nombre", "norma_referencia", "articulo", "parametro", "escenario", "valor_min", "valor_max", "unidad", "poblacion_min", "poblacion_max", "estado_confirmacion", "nota", "activo", "version", "actualizado_por") VALUES ('7'::integer, 'INCENDIO_CAUDAL'::character varying(40), 'Caudal de incendio aplicado al nodo más desfavorable'::character varying(200), 'Res. 0330 de 2017 / NSR-10'::character varying(200), NULL, 'caudal_incendio'::character varying(60), 'incendio'::character varying(20), '5.0000'::numeric(12,4), NULL, 'L/s'::character varying(20), NULL, NULL, 'confirmado'::character varying(30), 'Caudal de incendio 5,0 L/s aplicado al nudo más desfavorable en QMH, aprobado por ingeniería para el piloto (migración 022).'::text, 'true'::boolean, '2'::integer, NULL);
INSERT INTO "public"."audit_rules" ("id", "codigo", "nombre", "norma_referencia", "articulo", "parametro", "escenario", "valor_min", "valor_max", "unidad", "poblacion_min", "poblacion_max", "estado_confirmacion", "nota", "activo", "version", "actualizado_por") VALUES ('8'::integer, 'INCENDIO_P_RESIDUAL'::character varying(40), 'Presión residual mínima en condición de incendio'::character varying(200), 'Res. 0330 de 2017 / NSR-10'::character varying(200), NULL, 'presion'::character varying(60), 'incendio'::character varying(20), '10.0000'::numeric(12,4), NULL, 'mca'::character varying(20), NULL, NULL, 'confirmado'::character varying(30), 'Presión residual mínima 10,0 mca en condición de incendio, aprobada por ingeniería para el piloto (migración 022).'::text, 'true'::boolean, '2'::integer, NULL);
INSERT INTO "public"."audit_rules" ("id", "codigo", "nombre", "norma_referencia", "articulo", "parametro", "escenario", "valor_min", "valor_max", "unidad", "poblacion_min", "poblacion_max", "estado_confirmacion", "nota", "activo", "version", "actualizado_por") VALUES ('9'::integer, 'EDAD_AGUA_MAX'::character varying(40), 'Edad máxima del agua (EPS 72 h)'::character varying(200), 'Criterio de calidad del prestador'::character varying(200), NULL, 'edad_agua'::character varying(60), 'eps72'::character varying(20), NULL, '72.0000'::numeric(12,4), 'h'::character varying(20), NULL, NULL, 'confirmado'::character varying(30), 'Edad máxima del agua 72 h al final de la simulación extendida, aprobada por ingeniería para el piloto (migración 022).'::text, 'true'::boolean, '2'::integer, NULL);

-- public.municipios: 4 filas
INSERT INTO "public"."municipios" ("id", "codigo", "nombre", "departamento", "poblacion", "bounding_box", "activo") VALUES ('1'::integer, 'cerete'::character varying(50), 'Cerete'::character varying(100), 'Cordoba'::character varying(100), '85000'::integer, '0103000020E6100000010000000500000085EB51B81EF552C03D0AD7A370BD214085EB51B81EF552C0D7A3703D0AD7214052B81E85EBF152C0D7A3703D0AD7214052B81E85EBF152C03D0AD7A370BD214085EB51B81EF552C03D0AD7A370BD2140'::public.geometry(Polygon,4326), 'true'::boolean);
INSERT INTO "public"."municipios" ("id", "codigo", "nombre", "departamento", "poblacion", "bounding_box", "activo") VALUES ('2'::integer, 'cienaga_de_oro'::character varying(50), 'Cienaga de Oro'::character varying(100), 'Cordoba'::character varying(100), '45000'::integer, '0103000020E61000000100000005000000B81E85EB51E852C0C3F5285C8FC22140B81E85EB51E852C0E17A14AE47E1214014AE47E17AE452C0E17A14AE47E1214014AE47E17AE452C0C3F5285C8FC22140B81E85EB51E852C0C3F5285C8FC22140'::public.geometry(Polygon,4326), 'true'::boolean);
INSERT INTO "public"."municipios" ("id", "codigo", "nombre", "departamento", "poblacion", "bounding_box", "activo") VALUES ('3'::integer, 'sahagun'::character varying(50), 'Sahagun'::character varying(100), 'Cordoba'::character varying(100), '90000'::integer, '0103000020E61000000100000005000000CDCCCCCCCCDC52C05C8FC2F528DC2140CDCCCCCCCCDC52C0F6285C8FC2F521409A99999999D952C0F6285C8FC2F521409A99999999D952C05C8FC2F528DC2140CDCCCCCCCCDC52C05C8FC2F528DC2140'::public.geometry(Polygon,4326), 'true'::boolean);
INSERT INTO "public"."municipios" ("id", "codigo", "nombre", "departamento", "poblacion", "bounding_box", "activo") VALUES ('4'::integer, 'san_carlos'::character varying(50), 'San Carlos'::character varying(100), 'Cordoba'::character varying(100), '22000'::integer, '0103000020E610000001000000050000001F85EB51B8EE52C085EB51B81E8521401F85EB51B8EE52C09A99999999992140EC51B81E85EB52C09A99999999992140EC51B81E85EB52C085EB51B81E8521401F85EB51B8EE52C085EB51B81E852140'::public.geometry(Polygon,4326), 'true'::boolean);

-- public.plantillas_reportes: 2 filas
INSERT INTO "public"."plantillas_reportes" ("id", "nombre", "tipo", "formato", "activa") VALUES ('1'::integer, 'Reporte SSPD Semanal'::character varying(100), 'semanal'::character varying(50), 'pdf'::character varying(20), 'true'::boolean);
INSERT INTO "public"."plantillas_reportes" ("id", "nombre", "tipo", "formato", "activa") VALUES ('2'::integer, 'Reporte SSPD Mensual'::character varying(100), 'mensual'::character varying(50), 'pdf'::character varying(20), 'true'::boolean);

-- public.roles: 4 filas
INSERT INTO "public"."roles" ("id", "nombre", "descripcion", "permisos") VALUES ('1'::integer, 'admin'::character varying(50), 'Acceso total al sistema'::text, '["*"]'::jsonb);
INSERT INTO "public"."roles" ("id", "nombre", "descripcion", "permisos") VALUES ('2'::integer, 'gerencia'::character varying(50), 'Visualizacion y reportes'::text, '["/kpis", "/simulacion/*", "/red/*"]'::jsonb);
INSERT INTO "public"."roles" ("id", "nombre", "descripcion", "permisos") VALUES ('3'::integer, 'ingeniero'::character varying(50), 'Calibracion y escenarios'::text, '["/calibracion/*", "/escenarios/*", "/red/*"]'::jsonb);
INSERT INTO "public"."roles" ("id", "nombre", "descripcion", "permisos") VALUES ('4'::integer, 'operador'::character varying(50), 'Operacion diaria'::text, '["/simulacion/ver", "/alertas/*"]'::jsonb);

-- public.configuracion_alertas: 12 filas
INSERT INTO "public"."configuracion_alertas" ("id", "municipio_id", "tipo", "umbral_min", "umbral_max", "habilitado", "enviar_email", "enviar_sms") VALUES ('10'::integer, '2'::integer, 'calidad'::character varying(50), '0.2000'::numeric(10,4), '2.0000'::numeric(10,4), 'true'::boolean, 'false'::boolean, 'false'::boolean);
INSERT INTO "public"."configuracion_alertas" ("id", "municipio_id", "tipo", "umbral_min", "umbral_max", "habilitado", "enviar_email", "enviar_sms") VALUES ('11'::integer, '3'::integer, 'calidad'::character varying(50), '0.2000'::numeric(10,4), '2.0000'::numeric(10,4), 'true'::boolean, 'false'::boolean, 'false'::boolean);
INSERT INTO "public"."configuracion_alertas" ("id", "municipio_id", "tipo", "umbral_min", "umbral_max", "habilitado", "enviar_email", "enviar_sms") VALUES ('1'::integer, '1'::integer, 'presion_baja'::character varying(50), '10.0000'::numeric(10,4), NULL, 'true'::boolean, 'false'::boolean, 'false'::boolean);
INSERT INTO "public"."configuracion_alertas" ("id", "municipio_id", "tipo", "umbral_min", "umbral_max", "habilitado", "enviar_email", "enviar_sms") VALUES ('12'::integer, '4'::integer, 'calidad'::character varying(50), '0.2000'::numeric(10,4), '2.0000'::numeric(10,4), 'true'::boolean, 'false'::boolean, 'false'::boolean);
INSERT INTO "public"."configuracion_alertas" ("id", "municipio_id", "tipo", "umbral_min", "umbral_max", "habilitado", "enviar_email", "enviar_sms") VALUES ('2'::integer, '2'::integer, 'presion_baja'::character varying(50), '10.0000'::numeric(10,4), NULL, 'true'::boolean, 'false'::boolean, 'false'::boolean);
INSERT INTO "public"."configuracion_alertas" ("id", "municipio_id", "tipo", "umbral_min", "umbral_max", "habilitado", "enviar_email", "enviar_sms") VALUES ('3'::integer, '3'::integer, 'presion_baja'::character varying(50), '10.0000'::numeric(10,4), NULL, 'true'::boolean, 'false'::boolean, 'false'::boolean);
INSERT INTO "public"."configuracion_alertas" ("id", "municipio_id", "tipo", "umbral_min", "umbral_max", "habilitado", "enviar_email", "enviar_sms") VALUES ('4'::integer, '4'::integer, 'presion_baja'::character varying(50), '10.0000'::numeric(10,4), NULL, 'true'::boolean, 'false'::boolean, 'false'::boolean);
INSERT INTO "public"."configuracion_alertas" ("id", "municipio_id", "tipo", "umbral_min", "umbral_max", "habilitado", "enviar_email", "enviar_sms") VALUES ('5'::integer, '1'::integer, 'presion_alta'::character varying(50), NULL, '70.0000'::numeric(10,4), 'true'::boolean, 'false'::boolean, 'false'::boolean);
INSERT INTO "public"."configuracion_alertas" ("id", "municipio_id", "tipo", "umbral_min", "umbral_max", "habilitado", "enviar_email", "enviar_sms") VALUES ('6'::integer, '2'::integer, 'presion_alta'::character varying(50), NULL, '70.0000'::numeric(10,4), 'true'::boolean, 'false'::boolean, 'false'::boolean);
INSERT INTO "public"."configuracion_alertas" ("id", "municipio_id", "tipo", "umbral_min", "umbral_max", "habilitado", "enviar_email", "enviar_sms") VALUES ('7'::integer, '3'::integer, 'presion_alta'::character varying(50), NULL, '70.0000'::numeric(10,4), 'true'::boolean, 'false'::boolean, 'false'::boolean);
INSERT INTO "public"."configuracion_alertas" ("id", "municipio_id", "tipo", "umbral_min", "umbral_max", "habilitado", "enviar_email", "enviar_sms") VALUES ('8'::integer, '4'::integer, 'presion_alta'::character varying(50), NULL, '70.0000'::numeric(10,4), 'true'::boolean, 'false'::boolean, 'false'::boolean);
INSERT INTO "public"."configuracion_alertas" ("id", "municipio_id", "tipo", "umbral_min", "umbral_max", "habilitado", "enviar_email", "enviar_sms") VALUES ('9'::integer, '1'::integer, 'calidad'::character varying(50), '0.2000'::numeric(10,4), '2.0000'::numeric(10,4), 'true'::boolean, 'false'::boolean, 'false'::boolean);

-- public.configuracion_calidad: 4 filas
INSERT INTO "public"."configuracion_calidad" ("id", "municipio_id", "cloro_dosis_entrada", "cloro_min_admisible", "cloro_max_admisible", "edad_agua_max_horas", "constante_decaimiento") VALUES ('1'::integer, '1'::integer, '1.0000'::numeric(8,4), '0.2000'::numeric(8,4), '2.0000'::numeric(8,4), '72'::integer, '0.500000'::numeric(8,6));
INSERT INTO "public"."configuracion_calidad" ("id", "municipio_id", "cloro_dosis_entrada", "cloro_min_admisible", "cloro_max_admisible", "edad_agua_max_horas", "constante_decaimiento") VALUES ('2'::integer, '2'::integer, '1.0000'::numeric(8,4), '0.2000'::numeric(8,4), '2.0000'::numeric(8,4), '72'::integer, '0.500000'::numeric(8,6));
INSERT INTO "public"."configuracion_calidad" ("id", "municipio_id", "cloro_dosis_entrada", "cloro_min_admisible", "cloro_max_admisible", "edad_agua_max_horas", "constante_decaimiento") VALUES ('3'::integer, '3'::integer, '1.0000'::numeric(8,4), '0.2000'::numeric(8,4), '2.0000'::numeric(8,4), '72'::integer, '0.500000'::numeric(8,6));
INSERT INTO "public"."configuracion_calidad" ("id", "municipio_id", "cloro_dosis_entrada", "cloro_min_admisible", "cloro_max_admisible", "edad_agua_max_horas", "constante_decaimiento") VALUES ('4'::integer, '4'::integer, '1.0000'::numeric(8,4), '0.2000'::numeric(8,4), '2.0000'::numeric(8,4), '72'::integer, '0.500000'::numeric(8,6));

-- public.patrones_demanda: 4 filas
INSERT INTO "public"."patrones_demanda" ("id", "municipio_id", "nombre", "tipo", "multipliers", "activo") VALUES ('1'::integer, '1'::integer, 'residencial'::character varying(50), 'residencial'::character varying(20), '[0.40, 0.35, 0.30, 0.25, 0.28, 0.45, 0.80, 1.60, 1.80, 1.50, 1.20, 1.10, 1.30, 1.20, 1.00, 0.90, 0.95, 1.10, 1.40, 1.60, 1.50, 1.30, 1.00, 0.70]'::jsonb, 'true'::boolean);
INSERT INTO "public"."patrones_demanda" ("id", "municipio_id", "nombre", "tipo", "multipliers", "activo") VALUES ('2'::integer, '2'::integer, 'residencial'::character varying(50), 'residencial'::character varying(20), '[0.40, 0.35, 0.30, 0.25, 0.28, 0.45, 0.80, 1.60, 1.80, 1.50, 1.20, 1.10, 1.30, 1.20, 1.00, 0.90, 0.95, 1.10, 1.40, 1.60, 1.50, 1.30, 1.00, 0.70]'::jsonb, 'true'::boolean);
INSERT INTO "public"."patrones_demanda" ("id", "municipio_id", "nombre", "tipo", "multipliers", "activo") VALUES ('3'::integer, '3'::integer, 'residencial'::character varying(50), 'residencial'::character varying(20), '[0.40, 0.35, 0.30, 0.25, 0.28, 0.45, 0.80, 1.60, 1.80, 1.50, 1.20, 1.10, 1.30, 1.20, 1.00, 0.90, 0.95, 1.10, 1.40, 1.60, 1.50, 1.30, 1.00, 0.70]'::jsonb, 'true'::boolean);
INSERT INTO "public"."patrones_demanda" ("id", "municipio_id", "nombre", "tipo", "multipliers", "activo") VALUES ('4'::integer, '4'::integer, 'residencial'::character varying(50), 'residencial'::character varying(20), '[0.40, 0.35, 0.30, 0.25, 0.28, 0.45, 0.80, 1.60, 1.80, 1.50, 1.20, 1.10, 1.30, 1.20, 1.00, 0.90, 0.95, 1.10, 1.40, 1.60, 1.50, 1.30, 1.00, 0.70]'::jsonb, 'true'::boolean);

-- Valor de cada secuencia al terminar la cadena legada.
SELECT pg_catalog.setval('"public"."audit_rules_id_seq"', 15, true);
SELECT pg_catalog.setval('"public"."configuracion_alertas_id_seq"', 12, true);
SELECT pg_catalog.setval('"public"."configuracion_calidad_id_seq"', 4, true);
SELECT pg_catalog.setval('"public"."municipios_id_seq"', 8, true);
SELECT pg_catalog.setval('"public"."patrones_demanda_id_seq"', 4, true);
SELECT pg_catalog.setval('"public"."plantillas_reportes_id_seq"', 2, true);
SELECT pg_catalog.setval('"public"."roles_id_seq"', 4, true);

-- Permisos para el rol histórico de desarrollo, solo si existe (de 011_tiles_views.sql).
DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'bmuser') THEN
        GRANT SELECT ON public.mvt_tuberias TO bmuser;
        GRANT SELECT ON public.mvt_nodos TO bmuser;
    END IF;
END $$;

RESET ALL;
