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
  pipesGeoJSON: any,
  nodesGeoJSON: any
): VirtualValve[] {
  if (!pipeId || !pipesGeoJSON || !nodesGeoJSON) return [];

  const pipeFeature = pipesGeoJSON.features?.find(
    (f: any) => f.properties?.id === pipeId
  );

  if (!pipeFeature) {
    console.warn(`[BLUE360] Tubería ${pipeId} no encontrada en GeoJSON.`);
    return [];
  }

  const { nodo_inicio_id, nodo_fin_id } = pipeFeature.properties;

  const startNode = nodesGeoJSON.features?.find(
    (f: any) => f.properties?.id === nodo_inicio_id
  );
  const endNode = nodesGeoJSON.features?.find(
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
export function simulateShutdown(
  pipeId: string,
  inpContent: string
): any {
  console.log(`[BLUE360] Iniciando simulación local de cierre para tubería: ${pipeId}`);
  
  const ws = new Workspace();
  const model = new Project(ws);

  try {
    // Escribir archivo INP en el workspace virtual WASM
    ws.writeFile("cerete_temp.inp", inpContent);

    // Abrir el proyecto
    model.open("cerete_temp.inp", "report.rpt", "out.bin");

    // 2.1 Obtener resultados basales de presión corriendo sin modificaciones
    model.solveH();
    model.saveH();
    
    // Leer el binario de resultados basal
    const baseBin = ws.readFile("out.bin", "binary");
    const baseResults = readBinary(baseBin);

    // 2.2 Aplicar el cierre virtual de la tubería
    // Nota: EPANET requiere cerrar el enlace modificando LinkProperty.InitStatus (0 = Cerrado, 1 = Abierto)
    const linkIndex = model.getLinkIndex(pipeId);
    model.setLinkValue(linkIndex, LinkProperty.InitStatus, 0); // Cerrar enlace

    // Re-correr simulación hidráulica
    model.solveH();
    model.saveH();
    model.close();

    // Leer el binario de resultados modificados
    const postBin = ws.readFile("out.bin", "binary");
    const postResults = readBinary(postBin);

    return {
      base: baseResults,
      post: postResults,
    };
  } catch (error) {
    console.error("[BLUE360] Error crítico en la simulación WASM epanet-js:", error);
    try {
      model.close();
    } catch (_) {}
    throw error;
  }
}

// 3. Clasificar el impacto del cierre y calcular métricas operacionales (R13, R23)
export function classifyShutdownImpact(
  baseResults: any,
  postResults: any,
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
  baseNodes.forEach((n: any) => {
    // Tomar el valor en la hora pico o el promedio de las presiones
    basePressureMap[n.id] = n.pressure[PEAK_HOUR_INDEX] ?? n.pressure[0] ?? 15;
  });

  const postPressureMap: Record<string, number> = {};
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
