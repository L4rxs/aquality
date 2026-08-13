// eslint-disable-next-line @typescript-eslint/no-unused-vars
import { Workspace, Project, LinkProperty, readBinary } from "epanet-js";

export interface VirtualValve {
  id: string;
  pipeId: string;
  nodoId: string;
  lat: number;
  lon: number;
  nombre: string;
  confirmado: boolean;
}

export interface AffectedNode {
  id: string;
  tipo: "afectado" | "critico" | "estable";
  presionBase: number;
  presionShutdown: number;
  delta: number;
  lat: number;
  lon: number;
}

export interface ShutdownMetrics {
  totalNodos: number;
  nodosAfectados: number;
  nodosCriticos: number;
  nodosEstables: number;
  presionPromedioBase: number;
  presionPromedioShutdown: number;
  caidaPresionPromedio: number;
}

// 1. Identificar válvulas virtuales a cerrar en los extremos de la tubería Burst (R13, R23)
export function findIsolationValves(
  pipeId: string,
  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  pipesGeoJSON: any,
  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  nodesGeoJSON: any
): VirtualValve[] {
  if (!pipeId || !pipesGeoJSON || !nodesGeoJSON) return [];

  const pipeFeature = pipesGeoJSON.features?.find(
    // eslint-disable-next-line @typescript-eslint/no-explicit-any
    (f: any) => f.properties?.id === pipeId
  );

  if (!pipeFeature) {
    console.warn(`[BLUE360] Tubería ${pipeId} no encontrada en GeoJSON.`);
    return [];
  }

  const { nodo_inicio_id, nodo_fin_id } = pipeFeature.properties;

  const startNode = nodesGeoJSON.features?.find(
    // eslint-disable-next-line @typescript-eslint/no-explicit-any
    (f: any) => f.properties?.id === nodo_inicio_id
  );
  const endNode = nodesGeoJSON.features?.find(
    // eslint-disable-next-line @typescript-eslint/no-explicit-any
    (f: any) => f.properties?.id === nodo_fin_id
  );

  const valves: VirtualValve[] = [];

  if (startNode) {
    const [lon, lat] = startNode.geometry.coordinates;
    valves.push({
      id: `VALV-${pipeId}-A`,
      pipeId,
      nodoId: nodo_inicio_id,
      lat,
      lon,
      nombre: `Válvula Aisl. Extremo A (${nodo_inicio_id})`,
      confirmado: false,
    });
  }

  if (endNode) {
    const [lon, lat] = endNode.geometry.coordinates;
    valves.push({
      id: `VALV-${pipeId}-B`,
      pipeId,
      nodoId: nodo_fin_id,
      lat,
      lon,
      nombre: `Válvula Aisl. Extremo B (${nodo_fin_id})`,
      confirmado: false,
    });
  }

  return valves;
}

// 2. Ejecutar Simulación Hidráulica Local usando epanet-js WASM (Preview < 2s) (R23)
export async function simulateShutdown(
  pipeId: string,
  inpContent: string
// eslint-disable-next-line @typescript-eslint/no-explicit-any
): Promise<any> {
  console.log(`[BLUE360] Iniciando simulación WASM asíncrona (Web Worker) para tubería: ${pipeId}`);
  
  return new Promise((resolve, reject) => {
    // Habilitar Web Worker nativo de Next.js
    const worker = new Worker(new URL('./worker.ts', import.meta.url));

    worker.onmessage = (event) => {
      const { status, data, error } = event.data;
      if (status === "success") {
        resolve(data);
      } else {
        reject(new Error(error));
      }
      worker.terminate();
    };

    worker.onerror = (error) => {
      reject(error);
      worker.terminate();
    };

    worker.postMessage({ pipeId, inpContent });
  });
}

// 3. Clasificar el impacto del cierre y calcular métricas operacionales (R13, R23)
export function classifyShutdownImpact(
  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  baseResults: any,
  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  postResults: any,
  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  nodesGeoJSON: any
): { affectedNodes: AffectedNode[]; metrics: ShutdownMetrics } {
  if (!baseResults || !postResults || !nodesGeoJSON) {
    return { affectedNodes: [], metrics: {
      totalNodos: 0,
      nodosAfectados: 0,
      nodosCriticos: 0,
      nodosEstables: 0,
      presionPromedioBase: 0,
      presionPromedioShutdown: 0,
      caidaPresionPromedio: 0
    }};
  }

  // Mapear los resultados de epanet-js para una consulta de O(1)
  // Nota: Los resultados de epanet-js contienen un array de nodos con sus presiones por cada hora (ej: 24 horas)
  // Usamos la hora 8 (8:00 AM, pico de consumo en Cereté) para clasificar el impacto crítico de servicio
  const PEAK_HOUR_INDEX = 8;

  const baseNodes = baseResults.results?.nodes || [];
  const postNodes = postResults.results?.nodes || [];

  const basePressureMap: Record<string, number> = {};
  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  baseNodes.forEach((n: any) => {
    // Tomar el valor en la hora pico o el promedio de las presiones
    basePressureMap[n.id] = n.pressure[PEAK_HOUR_INDEX] ?? n.pressure[0] ?? 15;
  });

  const postPressureMap: Record<string, number> = {};
  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  postNodes.forEach((n: any) => {
    postPressureMap[n.id] = n.pressure[PEAK_HOUR_INDEX] ?? n.pressure[0] ?? 0;
  });

  let sumBasePressure = 0;
  let sumPostPressure = 0;
  let countNodes = 0;

  let countAfectados = 0; // Sin servicio
  let countCriticos = 0;  // Presión baja
  let countEstables = 0;  // Servicio normal

  const affectedNodes: AffectedNode[] = [];

  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  nodesGeoJSON.features?.forEach((f: any) => {
    const nodoId = f.properties?.id;
    if (!nodoId) return;

    const baseP = basePressureMap[nodoId] ?? 15;
    const postP = postPressureMap[nodoId] ?? 0;
    const delta = postP - baseP;

    sumBasePressure += baseP;
    sumPostPressure += postP;
    countNodes++;

    const [lon, lat] = f.geometry.coordinates;

    // Reglas de Clasificación Operativa:
    // - Sin servicio: < 0.1 mca (corte total de flujo)
    // - Críticos: < 10 mca (baja presión normativa)
    // - Estables: >= 10 mca (abastecimiento normal)
    let tipo: "afectado" | "critico" | "estable" = "estable";
    if (postP < 0.1) {
      tipo = "afectado";
      countAfectados++;
    } else if (postP < 10.0) {
      tipo = "critico";
      countCriticos++;
    } else {
      tipo = "estable";
      countEstables++;
    }

    affectedNodes.push({
      id: nodoId,
      tipo,
      presionBase: Number(baseP.toFixed(2)),
      presionShutdown: Number(postP.toFixed(2)),
      delta: Number(delta.toFixed(2)),
      lat,
      lon,
    });
  });

  const pPromBase = countNodes > 0 ? sumBasePressure / countNodes : 0;
  const pPromPost = countNodes > 0 ? sumPostPressure / countNodes : 0;

  const metrics: ShutdownMetrics = {
    totalNodos: countNodes,
    nodosAfectados: countAfectados,
    nodosCriticos: countCriticos,
    nodosEstables: countEstables,
    presionPromedioBase: Number(pPromBase.toFixed(2)),
    presionPromedioShutdown: Number(pPromPost.toFixed(2)),
    caidaPresionPromedio: Number((pPromPost - pPromBase).toFixed(2)),
  };

  return {
    affectedNodes,
    metrics,
  };
}
