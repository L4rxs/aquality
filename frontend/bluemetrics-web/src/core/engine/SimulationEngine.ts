import { apiClient } from '@/lib/api/client';
import type { SimulationConfig, SimulationResult } from '@/lib/types/hydraulic';

// ============================================================
// Interfaz para el motor de simulación
// ============================================================

export interface ISimulationEngine {
  run(config: SimulationConfig): Promise<SimulationResult>;
  getStatus(simulationId: string): Promise<SimulationResult>;
  cancel(simulationId: string): Promise<void>;
}

// ============================================================
// Implementación: Backend Engine (FastAPI + Celery + WNTR)
// ============================================================

export class BackendEngine implements ISimulationEngine {
  private readonly POLL_INTERVAL_MS = 2_000;
  private readonly MAX_POLL_ATTEMPTS = 30;

  async run(config: SimulationConfig): Promise<SimulationResult> {
    // POST a FastAPI para iniciar tarea Celery
    const response = await apiClient.post<{ task_id: string }>(
      '/simulaciones/iniciar',
      config
    );

    const taskId = response.data.task_id;
    console.log(`[Simulation] Task iniciada: ${taskId}`);

    // Polling hasta completado o timeout
    return this.pollForCompletion(taskId);
  }

  private async pollForCompletion(taskId: string): Promise<SimulationResult> {
    for (let attempt = 0; attempt < this.MAX_POLL_ATTEMPTS; attempt++) {
      await this.delay(this.POLL_INTERVAL_MS);
      const status = await this.getStatus(taskId);

      if (status.estado === 'completed') {
        console.log(`[Simulation] ✓ Completada en ${attempt * 2}s`);
        return status;
      }

      if (status.estado === 'error') {
        throw new Error(`Simulación fallida: ${status.error}`);
      }

      console.log(`[Simulation] Polling... ${attempt + 1}/${this.MAX_POLL_ATTEMPTS}`);
    }

    throw new Error('Timeout: simulación no completó en tiempo esperado');
  }

  async getStatus(simulationId: string): Promise<SimulationResult> {
    const response = await apiClient.get<SimulationResult>(
      `/simulaciones/${simulationId}`
    );
    return response.data;
  }

  async cancel(simulationId: string): Promise<void> {
    await apiClient.post(`/simulaciones/${simulationId}/cancelar`);
  }

  private delay(ms: number): Promise<void> {
    return new Promise((resolve) => setTimeout(resolve, ms));
  }
}

// ============================================================
// Implementación stub: WASM Engine (Fase 8.5.2)
// ============================================================

export class WasmEngine implements ISimulationEngine {
  async initialize(): Promise<void> {
    // TODO: Cargar módulo epanet-js WASM
    console.log('[WASM] Módulo no disponible — usar BackendEngine');
  }

  async run(): Promise<SimulationResult> {
    throw new Error('WASM no implementado — usar BackendEngine');
  }

  async getStatus(): Promise<SimulationResult> {
    throw new Error('WASM no implementado — usar BackendEngine');
  }

  async cancel(): Promise<void> {
    console.log('[WASM] Cancelar no soportado en stub');
  }
}

// ============================================================
// Factory: detectar y usar el motor apropiado
// ============================================================

export function createSimulationEngine(): ISimulationEngine {
  // Por ahora, siempre usar BackendEngine
  // En Fase 8.5.2, detectar soporte WASM y usar WasmEngine con fallback
  return new BackendEngine();
}
