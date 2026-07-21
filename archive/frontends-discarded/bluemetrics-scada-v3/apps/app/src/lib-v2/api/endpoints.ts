// Funciones tipadas para consumir los endpoints del backend (Sprint 1-4)
// Cada función retorna datos con tipos explícitos del dominio hidráulico

import { apiClient } from './client';
import type {
  NodoFeatureCollection,
  TuberiaFeatureCollection,
  TelemetriaFusion,
  HealthResponse,
  Alerta,
  PrediccionDemanda,
  Escenario,
  EscenarioDetalle,
  SimulacionResponse,
  ComandoScada,
} from 'src/types/hydraulic';

// ── Red Hidráulica ──────────────────────────────────────────────────────

// Obtiene el GeoJSON de todos los nodos del municipio
export async function fetchNodos(
  municipioId: number
): Promise<NodoFeatureCollection> {
  const response = await apiClient.get<NodoFeatureCollection>(
    '/api/v1/red/nodos',
    { params: { municipio_id: municipioId } }
  );
  return response.data;
}

// Obtiene el GeoJSON de todas las tuberías del municipio
export async function fetchTuberias(
  municipioId: number
): Promise<TuberiaFeatureCollection> {
  const response = await apiClient.get<TuberiaFeatureCollection>(
    '/api/v1/red/tuberias',
    { params: { municipio_id: municipioId } }
  );
  return response.data;
}

// ── Telemetría ──────────────────────────────────────────────────────────

// Obtiene datos fusionados de telemetría para un nodo específico
export async function fetchTelemetriaFusion(
  nodoId: string,
  municipioId: number
): Promise<TelemetriaFusion[]> {
  const response = await apiClient.get<TelemetriaFusion[]>(
    `/api/v1/telemetria/fusion/${nodoId}`,
    { params: { municipio_id: municipioId } }
  );
  return response.data;
}

// ── Sistema ─────────────────────────────────────────────────────────────

// Verifica el estado de salud del backend
export async function checkHealth(): Promise<HealthResponse> {
  const response = await apiClient.get<HealthResponse>('/health');
  return response.data;
}

// ── Alertas STUMPY (Sprint 2) ───────────────────────────────────────────

// Obtiene alertas de anomalías detectadas por STUMPY Matrix Profile
export async function fetchAlertas(
  municipioId: number,
  tipo?: string,
  atendida?: boolean
): Promise<Alerta[]> {
  const response = await apiClient.get<{ alertas: Alerta[]; total: number }>('/api/v1/alertas', {
    params: {
      municipio_id: municipioId,
      ...(tipo && { tipo }),
      ...(atendida !== undefined && { atendida }),
    },
  });
  return response.data.alertas || [];
}

// Marca una alerta como reconocida/atendida por el operador
export async function reconocerAlerta(alertaId: number): Promise<void> {
  await apiClient.post(`/api/v1/alertas/${alertaId}/reconocer`);
}

// ── Predicción N-HiTS (Sprint 2) ────────────────────────────────────────

// Obtiene predicción de demanda de un nodo: histórico 7d + predicción 24h + IC 95%
export async function fetchPrediccionDemanda(
  nodoId: string,
  horas: number = 24
): Promise<PrediccionDemanda> {
  const response = await apiClient.get<PrediccionDemanda>(
    '/api/v1/kpis/prediccion_demanda',
    { params: { nodo_id: nodoId, horas } }
  );
  return response.data;
}

// ── Escenarios What-If (Sprint 3) ───────────────────────────────────────

// Crear un nuevo escenario hipotético (estado: borrador)
export async function crearEscenario(data: {
  nombre: string;
  descripcion?: string;
  municipio_codigo: string;
  modificaciones: Array<{
    tipo: string;
    elemento_id: string;
    parametros: Record<string, number | string>;
    descripcion?: string;
  }>;
}): Promise<Escenario> {
  const response = await apiClient.post<Escenario>(
    '/api/v1/escenarios',
    data
  );
  return response.data;
}

// Listar escenarios existentes con filtros opcionales
export async function listarEscenarios(
  municipioCodigo: string = 'cerete',
  estado?: string,
  limite: number = 20
): Promise<Escenario[]> {
  const response = await apiClient.get<Escenario[]>('/api/v1/escenarios', {
    params: {
      municipio_codigo: municipioCodigo,
      ...(estado && { estado }),
      limite,
    },
  });
  return response.data;
}

// Obtener detalle completo de un escenario (incluye resultados si completado)
export async function obtenerEscenario(
  escenarioId: number
): Promise<EscenarioDetalle> {
  const response = await apiClient.get<EscenarioDetalle>(
    `/api/v1/escenarios/${escenarioId}`
  );
  return response.data;
}

// Disparar simulación comparativa en background (Celery)
export async function simularEscenario(
  escenarioId: number
): Promise<SimulacionResponse> {
  const response = await apiClient.post<SimulacionResponse>(
    `/api/v1/escenarios/${escenarioId}/simular`
  );
  return response.data;
}

// Eliminar escenario y datos asociados (CASCADE)
export async function eliminarEscenario(
  escenarioId: number
): Promise<void> {
  await apiClient.delete(`/api/v1/escenarios/${escenarioId}`);
}

// ── Tele-Control SCADA (Sprint 4) ───────────────────────────────────────

export async function operarValvula(
  valvulaId: string,
  estado: 'open' | 'closed',
  municipioCodigo: string = 'cerete'
): Promise<{ comando_id: number; estado: string }> {
  const response = await apiClient.post(
    `/api/v1/scada/control/valvula/${valvulaId}`,
    { estado, confirmar: true, municipio_codigo: municipioCodigo }
  );
  return response.data;
}

export async function listarComandos(
  municipioCodigo: string = 'cerete',
  estado?: string
): Promise<ComandoScada[]> {
  const response = await apiClient.get<ComandoScada[]>(
    '/api/v1/scada/control/comandos',
    { params: { municipio_codigo: municipioCodigo, ...(estado && { estado }) } }
  );
  return response.data;
}

export async function obtenerComando(
  comandoId: number
): Promise<ComandoScada> {
  const response = await apiClient.get<ComandoScada>(
    `/api/v1/scada/control/comandos/${comandoId}`
  );
  return response.data;
}

export async function aprobarComando(
  comandoId: number
): Promise<{ estado: string }> {
  const response = await apiClient.post(
    `/api/v1/scada/control/comandos/${comandoId}/aprobar`
  );
  return response.data;
}

export async function rechazarComando(
  comandoId: number,
  motivo: string
): Promise<{ estado: string }> {
  const response = await apiClient.post(
    `/api/v1/scada/control/comandos/${comandoId}/rechazar`,
    { motivo }
  );
  return response.data;
}

