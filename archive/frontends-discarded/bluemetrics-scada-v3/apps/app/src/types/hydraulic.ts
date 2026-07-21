// Tipos del dominio hidráulico para el HMI SCADA de BlueMetrics
// Basados en el esquema PostGIS del backend (tablas nodos, tuberias, sensores)

import type { Feature, FeatureCollection, Point, LineString } from 'geojson';

// ── Nodos de la red hidráulica ──────────────────────────────────────────

export type NodoTipo = 'junction' | 'reservoir' | 'tank';

export interface NodoProperties {
  id: string;
  tipo: NodoTipo;
  elevacion: number;
  demanda_base: number;
  municipio_id: number;
  activo: boolean;
}

export type NodoFeature = Feature<Point, NodoProperties>;
export type NodoFeatureCollection = FeatureCollection<Point, NodoProperties>;

// ── Tuberías de la red hidráulica ───────────────────────────────────────

export interface TuberiaProperties {
  id: string;
  diametro_mm: number;
  longitud_m: number;
  material: string;
  nodo_inicio: string;
  nodo_fin: string;
  municipio_id: number;
}

export type TuberiaFeature = Feature<LineString, TuberiaProperties>;
export type TuberiaFeatureCollection = FeatureCollection<LineString, TuberiaProperties>;

// ── Telemetría fusionada ────────────────────────────────────────────────

export interface TelemetriaFusion {
  timestamp: string;
  presion_medida: number | null;
  presion_simulada: number;
  desviacion_pct: number;
  calidad_dato: 'valido' | 'fuera_rango' | 'sin_sensor';
}

// ── Respuestas del sistema ──────────────────────────────────────────────

export interface HealthResponse {
  status: string;
  version?: string;
}

// ── Tipos auxiliares para la UI ─────────────────────────────────────────

// Etiquetas legibles para tipos de nodo (para el PropertiesPanel)
export const NODO_TIPO_LABELS: Record<NodoTipo, string> = {
  junction: 'Unión',
  reservoir: 'Reservorio',
  tank: 'Tanque',
};

// ── Alertas y anomalías STUMPY (Sprint 2) ───────────────────────────────

export type AlertaSeveridad = 'alta' | 'media' | 'baja';
export type AlertaTipo = 'presion_baja' | 'rotura_probable' | 'demanda_anomala';

export interface Alerta {
  id: number;
  nodo_id: string;
  tipo: AlertaTipo;
  severidad: AlertaSeveridad;
  descripcion: string;
  discord_score: number;
  creada_en: string;
  atendida: boolean;
}

// Colores SCADA por severidad (para badges y filas de tabla)
export const SEVERIDAD_COLORS: Record<AlertaSeveridad, string> = {
  alta: 'var(--scada-alarm)',
  media: 'var(--scada-warning)',
  baja: 'var(--scada-info)',
};

export const SEVERIDAD_LABELS: Record<AlertaSeveridad, string> = {
  alta: 'Alta',
  media: 'Media',
  baja: 'Baja',
};

export const ALERTA_TIPO_LABELS: Record<AlertaTipo, string> = {
  presion_baja: 'Presión Baja',
  rotura_probable: 'Rotura Probable',
  demanda_anomala: 'Demanda Anómala',
};

// ── Predicción N-HiTS (Sprint 2) ───────────────────────────────────────

export interface PuntoHistorico {
  timestamp: string;
  demanda_ls: number;
}

export interface PuntoPrediccion {
  timestamp: string;
  demanda_pred_ls: number;
  lower_ic: number;
  upper_ic: number;
}

export interface PrediccionDemanda {
  nodo_id: string;
  historico: PuntoHistorico[];
  prediccion: PuntoPrediccion[];
  modelo_version: string;
  mae_validacion: number;
}

// ── Escenarios What-If (Sprint 3) ──────────────────────────────────────

export type EscenarioEstado = 'borrador' | 'simulando' | 'completado' | 'error';

// Tipos de modificación del backend (8 tipos whitelist)
export type ModificacionTipo =
  | 'cerrar_valvula'
  | 'abrir_valvula'
  | 'cambiar_diametro'
  | 'cambiar_rugosidad'
  | 'agregar_demanda'
  | 'quitar_demanda'
  | 'cambiar_elevacion'
  | 'cerrar_bomba';

export const MODIFICACION_TIPO_LABELS: Record<ModificacionTipo, string> = {
  cerrar_valvula: 'Cerrar Válvula',
  abrir_valvula: 'Abrir Válvula',
  cambiar_diametro: 'Cambiar Diámetro',
  cambiar_rugosidad: 'Cambiar Rugosidad',
  agregar_demanda: 'Agregar Demanda',
  quitar_demanda: 'Quitar Demanda',
  cambiar_elevacion: 'Cambiar Elevación',
  cerrar_bomba: 'Cerrar Bomba',
};

// Tipos que requieren parámetros adicionales
export const MODIFICACION_PARAMETROS: Record<ModificacionTipo, string | null> = {
  cerrar_valvula: null,
  abrir_valvula: null,
  cambiar_diametro: 'diametro_mm',
  cambiar_rugosidad: 'rugosidad',
  agregar_demanda: 'demanda_ls',
  quitar_demanda: null,
  cambiar_elevacion: 'elevacion_m',
  cerrar_bomba: null,
};

export interface Modificacion {
  tipo: ModificacionTipo;
  elemento_id: string;
  parametros: Record<string, number | string>;
  descripcion?: string;
}

export interface Escenario {
  id: number;
  nombre: string;
  descripcion?: string;
  municipio_codigo: string;
  estado: EscenarioEstado;
  num_modificaciones: number;
  creado_en: string;
  simulado_en?: string;
}

// Resultado de nodo individual (delta de presión)
export interface ResultadoNodo {
  nodo_id: string;
  hora: number;
  presion_base_mca: number | null;
  presion_modificada_mca: number | null;
  delta_presion_mca: number | null;
  alerta: boolean;
}

// Resumen estadístico con semáforo de colores
export interface ResumenResultados {
  total_nodos: number;
  nodos_mejoran_verde: number;
  nodos_leve_amarillo: number;
  nodos_criticos_rojo: number;
  delta_min_mca: number | null;
  delta_max_mca: number | null;
  delta_promedio_mca: number | null;
}

export interface EscenarioDetalle {
  id: number;
  nombre: string;
  descripcion?: string;
  municipio_codigo: string;
  estado: EscenarioEstado;
  modificaciones: Modificacion[];
  resultados?: ResultadoNodo[];
  resumen_resultados?: ResumenResultados;
  notas_resultado?: string;
  creado_en: string;
  simulado_en?: string;
}

// Respuesta del POST /escenarios/{id}/simular (HTTP 202)
export interface SimulacionResponse {
  mensaje: string;
  escenario_id: number;
  estado: string;
  task_id: string;
  status_url: string;
  estimated_seconds: number;
}

// Colores del semáforo de delta presión (5 niveles)
export const DELTA_SEMAFORO = {
  mejora_alta: { color: '#4caf50', label: '> +5 mca', min: 5 },
  mejora_leve: { color: '#8bc34a', label: '0 a +5 mca', min: 0 },
  neutro: { color: '#ffeb3b', label: '-2 a 0 mca', min: -2 },
  degradacion: { color: '#ff9800', label: '-5 a -2 mca', min: -5 },
  critico: { color: '#f44336', label: '< -5 mca', min: -Infinity },
} as const;

// ── Tele-Control SCADA (Sprint 4) ──────────────────────────────────────

export type ComandoScadaEstado =
  | 'pendiente_simulacion'
  | 'simulacion_exitosa'
  | 'simulacion_fallida'
  | 'pendiente_aprobacion'
  | 'aprobado'
  | 'ejecutado'
  | 'rechazado'
  | 'rollback';

export interface ComandoScada {
  id: number;
  valvula_id: string;
  estado_solicitado: 'open' | 'closed';
  estado: ComandoScadaEstado;
  riesgo_alto: boolean;
  nodos_afectados: number;
  delta_max_negativo: number | null;
  simulacion_previa: {
    nodos_afectados: number;
    nodos_criticos: number;
    delta_min_mca: number;
    delta_max_mca: number;
    riesgo_alto: boolean;
    total_registros: number;
    top_criticos: Array<{
      nodo_id: string;
      hora: number;
      delta_mca: number;
    }>;
  } | null;
  motivo_rechazo: string | null;
  creado_en: string;
  simulado_en: string | null;
  ejecutado_en: string | null;
}

export interface SCADAUpdateMessage {
  tipo: 'scada_update' | 'scada_error';
  municipio_id: number;
  timestamp: string;
  comandos_pendientes?: number;
  alertas_activas?: number;
  ultimo_comando?: {
    valvula_id: string;
    estado: 'open' | 'closed';
    ejecutado_en: string;
  } | null;
  error?: string;
}


