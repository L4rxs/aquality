// ============================================================
// NODOS — Tipado alineado con secciones EPANET .inp
// ============================================================

export interface HydraulicNode {
  id: string;
  tipo: 'JUNCTION' | 'RESERVOIR' | 'TANK';
  posicion_x: number;
  posicion_y: number;
  elevacion_m?: number;
  demanda_base_lps?: number;
  patron_demanda?: string;
  // Resultados de simulación
  pressure_mca?: number;
  demanda_lps?: number;
  calidad_cloro_mgl?: number;
}

export interface HydraulicTank extends HydraulicNode {
  tipo: 'TANK';
  nivel_minimo_m: number;
  nivel_maximo_m: number;
  diametro_m?: number;
  nivel_inicial_m?: number;
}

export interface HydraulicReservoir extends HydraulicNode {
  tipo: 'RESERVOIR';
  nivel_base_m?: number;
}

export interface HydraulicJunction extends HydraulicNode {
  tipo: 'JUNCTION';
  coeficiente_emisor?: number;
}

// ============================================================
// TUBERÍAS — Tipado alineado con secciones EPANET .inp
// ============================================================

export interface HydraulicPipe {
  id: string;
  nodo_inicio: string;
  nodo_fin: string;
  longitud_m: number;
  diametro_mm: number;
  rugosidad_mm?: number;
  estado: 'OPEN' | 'CLOSED' | 'CV';
  // Resultados de simulación
  flujo_m3h?: number;
  velocidad_ms?: number;
  perdida_carga_mkm?: number;
}

export interface HydraulicValve {
  id: string;
  nodo_inicio: string;
  nodo_fin: string;
  tipo: 'PRV' | 'PSV' | 'FCV' | 'TCV' | 'GPV';
  diametro_mm: number;
  configuracion: {
    presion_ajustada_m?: number;  // PRV, PSV
    flujo_max_m3h?: number;       // FCV
    perdida_presion_fija_m?: number; // TCV
  };
}

export interface HydraulicPump {
  id: string;
  nodo_inicio: string;
  nodo_fin: string;
  curva_potencia?: string;
  potencia_kw?: number;
  estado: 'OPEN' | 'CLOSED';
}

// ============================================================
// SIMULACIÓN — Interfaces para resultados y configuración
// ============================================================

export interface SimulationConfig {
  duracion_hs: number;
  paso_hidraulico_s: number;
  paso_calidad_s: number;
  patron_tiempo?: string;
}

export interface SimulationResult {
  id: string;
  estado: 'running' | 'completed' | 'error' | 'pending';
  nodo_resultados: Record<string, HydraulicNode>;
  tuberia_resultados: Record<string, HydraulicPipe>;
  error?: string;
  creado_en: string;
  completado_en?: string;
}

// ============================================================
// KPIs — Resumen de métricas operacionales
// ============================================================

export interface KpiResumen {
  ianc_global_pct: number;
  presion_promedio_mca: number;
  alertas_activas: number;
  cloro_fuera_rango: number;
  nodos_presion_baja: number;
  nodos_presion_alta: number;
  demanda_total_lps: number;
  ultimo_indice_actualizacion: string;
  ultima_simulacion?: string;
}

// ============================================================
// ESCENARIOS — Editor what-if
// ============================================================

export interface Escenario {
  id: number;
  nombre: string;
  descripcion?: string;
  estado: 'borrador' | 'simulando' | 'completado' | 'error';
  configuracion: {
    nodo_id?: string;
    elemento_tipo?: 'valve' | 'pump' | 'pipe';
    accion: 'cerrar' | 'abrir' | 'ajustar';
    valor?: number;
  }[];
  resultados?: SimulationResult;
  creado_en: string;
  modificado_en: string;
}

// ============================================================
// INTELIGENCIA — Predicción y detección de anomalías
// ============================================================

export interface PrediccionDemanda {
  nodo_id: string;
  fecha_hora: string;
  demanda_predicha_lps: number;
  intervalo_confianza_low: number;
  intervalo_confianza_high: number;
  modelo: string;
}

export interface AnomaliaDetectada {
  id: number;
  nodo_id: string;
  tipo: 'fuga' | 'sensor_falla' | 'consumo_anomalo' | 'calidad';
  severidad: 'alta' | 'media' | 'baja';
  score: number;
  descripcion: string;
  detectada_en: string;
  confirmada: boolean;
}

// ============================================================
// CALIBRACIÓN — Historial y resultados
// ============================================================

export interface Calibracion {
  id: number;
  periodo_mes: number;
  periodo_anio: number;
  nodos_ajustados: number;
  mae_antes: number;
  mae_despues: number;
  estado: 'exitosa' | 'sospechosa' | 'fallida';
  parametros_cmq?: Record<string, number>;
  ejecutada_en: string;
}

// ============================================================
// ALERTAS — Sistema de notificaciones
// ============================================================

export interface Alerta {
  id: number;
  tipo: string;
  nodo_id?: string;
  severidad: 'critica' | 'alta' | 'media' | 'baja';
  descripcion: string;
  parametros?: Record<string, string | number>;
  creada_en: string;
  confirmada: boolean;
  resuelta_en?: string;
}
