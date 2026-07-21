/**
 * Wrapper TypeScript para epanet-js
 * Proporciona API limpia y type-safe para simulaciones EPANET en WASM
 */

import { Project, Workspace } from 'epanet-js';

export interface EpanetNode {
  id: string;
  type: 'junction' | 'reservoir' | 'tank';
  elevation: number;
  demand: number;
  pressure: number;
  quality?: number;
}

export interface EpanetLink {
  id: string;
  type: 'pipe' | 'pump' | 'valve';
  node1: string;
  node2: string;
  length: number;
  diameter: number;
  flow: number;
  velocity: number;
}

export interface SimulationResult {
  timestamp: string;
  duration_ms: number;
  nodes: EpanetNode[];
  links: EpanetLink[];
  success: boolean;
  error?: string;
}

export interface ModelModification {
  type: 'VALVE_STATUS' | 'PIPE_DIAMETER' | 'NODE_DEMAND' | 'PIPE_ADD';
  elementId?: string;
  parameters: Record<string, any>;
}

export class EpanetWrapper {
  private workspace: Workspace | null = null;
  private project: Project | null = null;

  /**
   * Inicializa el wrapper con un modelo .inp
   */
  async initialize(modelInp: string): Promise<void> {
    try {
      // Crear workspace (sistema de archivos virtual)
      this.workspace = new Workspace();
      this.workspace.writeFile('model.inp', modelInp);

      // Crear proyecto
      this.project = new Project();
      this.project.open('model.inp', 'model.rpt', 'model.out');

      console.log('✅ epanet-js initialized successfully');
    } catch (error) {
      console.error('❌ Failed to initialize epanet-js:', error);
      throw new Error(`Failed to initialize EPANET model: ${error}`);
    }
  }

  /**
   * Ejecuta simulación hidráulica
   */
  async simulate(modifications: ModelModification[] = []): Promise<SimulationResult> {
    if (!this.project || !this.workspace) {
      throw new Error('Wrapper not initialized. Call initialize() first.');
    }

    const startTime = performance.now();

    try {
      // Aplicar modificaciones al modelo
      this.applyModifications(modifications);

      // Ejecutar simulación hidráulica
      this.project.solveH();

      // Extraer resultados
      const nodes = this.extractNodeResults();
      const links = this.extractLinkResults();

      const duration_ms = performance.now() - startTime;

      // Cerrar proyecto para liberar memoria
      this.project.close();

      return {
        timestamp: new Date().toISOString(),
        duration_ms,
        nodes,
        links,
        success: true,
      };
    } catch (error) {
      console.error('❌ Simulation failed:', error);
      return {
        timestamp: new Date().toISOString(),
        duration_ms: performance.now() - startTime,
        nodes: [],
        links: [],
        success: false,
        error: String(error),
      };
    }
  }

  /**
   * Aplica modificaciones al modelo
   */
  private applyModifications(modifications: ModelModification[]): void {
    if (!this.project) return;

    for (const mod of modifications) {
      switch (mod.type) {
        case 'VALVE_STATUS':
          const valveIndex = this.project.getLinkIndex(mod.elementId!);
          const status = mod.parameters.nuevo_estado === 'closed' ? 0 : 1;
          this.project.setLinkValue(valveIndex, 'STATUS', status);
          break;

        case 'PIPE_DIAMETER':
          const pipeIndex = this.project.getLinkIndex(mod.elementId!);
          const diameterM = mod.parameters.diametro_mm / 1000; // mm → m
          this.project.setLinkValue(pipeIndex, 'DIAMETER', diameterM);
          break;

        case 'NODE_DEMAND':
          const nodeIndex = this.project.getNodeIndex(mod.elementId!);
          const demandM3s = mod.parameters.nueva_demanda_ls / 1000; // L/s → m³/s
          this.project.setNodeValue(nodeIndex, 'DEMAND', demandM3s);
          break;

        case 'PIPE_ADD':
          // Nota: Agregar tuberías dinámicamente es complejo en epanet-js
          // Por ahora, lanzar error y fallback a backend
          throw new Error('PIPE_ADD not supported in WASM. Use backend.');

        default:
          console.warn(`Unknown modification type: ${mod.type}`);
      }
    }
  }

  /**
   * Extrae resultados de nodos
   */
  private extractNodeResults(): EpanetNode[] {
    if (!this.project) return [];

    const nodeCount = this.project.getCount('NODE');
    const nodes: EpanetNode[] = [];

    for (let i = 1; i <= nodeCount; i++) {
      const id = this.project.getNodeId(i);
      const type = this.getNodeType(i);
      const elevation = this.project.getNodeValue(i, 'ELEVATION');
      const demand = this.project.getNodeValue(i, 'DEMAND') * 1000; // m³/s → L/s
      const pressure = this.project.getNodeValue(i, 'PRESSURE');

      nodes.push({
        id,
        type,
        elevation,
        demand,
        pressure,
      });
    }

    return nodes;
  }

  /**
   * Extrae resultados de links
   */
  private extractLinkResults(): EpanetLink[] {
    if (!this.project) return [];

    const linkCount = this.project.getCount('LINK');
    const links: EpanetLink[] = [];

    for (let i = 1; i <= linkCount; i++) {
      const id = this.project.getLinkId(i);
      const type = this.getLinkType(i);
      const node1 = this.project.getNodeId(this.project.getLinkNodes(i)[0]);
      const node2 = this.project.getNodeId(this.project.getLinkNodes(i)[1]);
      const length = this.project.getLinkValue(i, 'LENGTH');
      const diameter = this.project.getLinkValue(i, 'DIAMETER') * 1000; // m → mm
      const flow = this.project.getLinkValue(i, 'FLOW') * 1000; // m³/s → L/s
      const velocity = this.project.getLinkValue(i, 'VELOCITY');

      links.push({
        id,
        type,
        node1,
        node2,
        length,
        diameter,
        flow,
        velocity,
      });
    }

    return links;
  }

  /**
   * Obtiene tipo de nodo
   */
  private getNodeType(index: number): 'junction' | 'reservoir' | 'tank' {
    const typeCode = this.project!.getNodeType(index);
    switch (typeCode) {
      case 0: return 'junction';
      case 1: return 'reservoir';
      case 2: return 'tank';
      default: return 'junction';
    }
  }

  /**
   * Obtiene tipo de link
   */
  private getLinkType(index: number): 'pipe' | 'pump' | 'valve' {
    const typeCode = this.project!.getLinkType(index);
    if (typeCode <= 1) return 'pipe';
    if (typeCode === 2) return 'pump';
    return 'valve';
  }

  /**
   * Libera recursos
   */
  dispose(): void {
    if (this.project) {
      this.project.close();
      this.project = null;
    }
    this.workspace = null;
    console.log('✅ epanet-js resources released');
  }
}

// Export singleton instance
export const epanetWrapper = new EpanetWrapper();
