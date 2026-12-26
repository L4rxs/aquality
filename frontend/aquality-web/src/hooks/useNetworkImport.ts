// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
// ──────────────────────────────────────────────────────────────────────
// "Añadir red" en dos pasos (F25)
//   1. POST /networks/imports            → encola el informe previo (no crea la red)
//      GET  /networks/imports/{id}       → progreso por etapa hasta tener el informe
//      (paso 0A de F27: el análisis de una red de 5.000 nodos pasaba de los 30 s
//      del cliente HTTP; ahora es asíncrono, como el resto desde F10a)
//   2. POST /networks/imports/{id}/confirm
//        nombre, población (Art. 61), sistema de coordenadas si es ambiguo,
//        puntos de control si son locales, y SOLO si el usuario la eligió,
//        la red a reemplazar con su nombre escrito como confirmación.
//   3. GET /tasks/{task_id} hasta que la carga termina y la red se activa.
// ──────────────────────────────────────────────────────────────────────
import { useMutation, useQuery } from "@tanstack/react-query";
import { apiClient } from "@/lib/api/client";
import {
  WaitTimeoutError,
  TIMEOUTS_MS,
  TRANSIENT_RETRIES,
  describeWaitError,
  isTransientError,
} from "@/lib/tasks/wait";

export type CrsCandidate = {
  code: string;
  name: string;
  equivalents: string[];
  center: { lon: number; lat: number };
  area: string;
};

export type ReferenceNode = { id: string; type: string; x: number; y: number };

export type CoordinateStatus = "detectado" | "ambiguo" | "locales" | "sin_coordenadas";

export type DiagnosisProblem = {
  code: string;
  severity: "bloqueante" | "advertencia";
  message: string;
  total: number;
  examples: string[];
};

export type PreliminaryReport = {
  file: {
    name: string;
    bytes: number;
    sha256: string;
    encoding: string;
    encoding_detail: string;
    lines: number;
    normalized_utf8: boolean;
  };
  suggested_name: string;
  suggested_code?: string;
  model: {
    flow_units: string;
    headloss_formula: string;
    formula_name: string;
    demand_model: string;
    times: { duration: string; hydraulic_step: string } & Record<string, unknown>;
    quality: { parameter: string } & Record<string, unknown>;
  } & Record<string, unknown>;
  elements: Record<string, number | Record<string, number>>;
  coordinates: {
    status: CoordinateStatus;
    message: string;
    nodes_with_coordinates: number;
    nodes_without_coordinates: number;
    candidates: CrsCandidate[];
    detected_crs: string | null;
    reference_nodes: ReferenceNode[];
  };
  diagnosis: { problems: DiagnosisProblem[]; blockers: number; warnings: number; components: number };
  test_simulation: { ok: boolean; message: string; seconds?: number };
  /** Sectores declarados en [TAGS] (paso 0A de F27). */
  sectors?: {
    detected: number;
    codes: string[];
    nodes_without_sector: number;
    criterion: string;
    message: string;
    /** F27b (D-F11-1): etiquetas que no se toman como sector y por qué. */
    discarded_tags?: Record<string, string>;
  };
  /** El título dice "demostración": se propone marcar la casilla; el usuario confirma. */
  suggest_demo?: boolean;
  analysis_seconds?: number;
  honored: string[];
  unsupported: Array<{ element: string; detail: string; effect: string }>;
  is_suitable: boolean;
};

export type AnalysisProgress = { stage: string; percentage: number; message: string };

export type NetworkImport = {
  id: string;
  status: "analizando" | "error" | "pendiente" | "confirmada" | "descartada";
  report: PreliminaryReport | null;
  progress?: AnalysisProgress | null;
  error?: string | null;
  error_detail?: Record<string, unknown> | null;
};

/** Importación con su informe ya listo. */
export type ReadyImport = NetworkImport & { report: PreliminaryReport };

export type ExistingNetwork = {
  id: number;
  code: string;
  name: string;
  is_active: boolean;
  is_demo: boolean;
  nodes: number;
  updated_at: string | null;
};

export type CoordinateSystem = { code: string; name: string; area: string; is_geographic: boolean };

export type ControlPoint = { node: string; lon: number; lat: number };

/** Lo que el usuario decide sobre el informe previo. */
export type Decision = {
  name: string;
  department: string;
  population: string;
  unknownPopulation: boolean;
  crs: string;
  controlPoints: ControlPoint[];
  noMap: boolean;
  isDemo: boolean;
  replaceId: number | null;
  confirmationText: string;
};

export function initialDecision(report: PreliminaryReport): Decision {
  return {
    name: report.suggested_name,
    department: "",
    population: "",
    unknownPopulation: false,
    crs: report.coordinates.detected_crs ?? "",
    controlPoints: [],
    noMap: report.coordinates.status === "sin_coordenadas",
    isDemo: report.suggest_demo === true,
    replaceId: null,
    confirmationText: "",
  };
}

/**
 * Qué falta para poder confirmar (lista vacía = se puede).
 * El backend vuelve a validar todo; esto solo evita un viaje inútil.
 */
export function missing(report: PreliminaryReport, d: Decision, networks: ExistingNetwork[]): string[] {
  const missing: string[] = [];
  if (!report.is_suitable) missing.push("El modelo tiene errores bloqueantes: corríjalos en EPANET y vuelva a subirlo");
  if (d.name.trim().length < 2) missing.push("Escriba el nombre de la red");
  const population = Number(d.population);
  if (!d.unknownPopulation && !(Number.isInteger(population) && population > 0)) {
    missing.push("Indique la población servida (Art. 61) o marque que no se conoce");
  }
  const status = report.coordinates.status;
  if (!d.noMap) {
    if (status === "ambiguo" && !d.crs) missing.push("Elija el sistema de coordenadas del modelo");
    if (status === "locales" && d.controlPoints.length < 2) {
      missing.push("Georreferencie con dos o más puntos de control, o importe sin mapa");
    }
  }
  if (d.replaceId != null) {
    const network = networks.find((r) => r.id === d.replaceId);
    if (!network) missing.push("La red elegida para reemplazar ya no existe");
    else if (d.confirmationText !== network.name) {
      missing.push(`Para reemplazar, escriba exactamente el nombre de la red: ${network.name}`);
    }
  }
  return missing;
}

/** Cuerpo de POST /networks/imports/{id}/confirm. */
export function confirmationBody(report: PreliminaryReport, d: Decision) {
  const status = report.coordinates.status;
  return {
    name: d.name.trim(),
    department: d.department.trim() || null,
    population: d.unknownPopulation ? null : Number(d.population),
    population_unknown: d.unknownPopulation,
    crs: !d.noMap && (status === "ambiguo" || status === "detectado") && d.crs ? d.crs : null,
    control_points: !d.noMap && status === "locales" ? d.controlPoints : null,
    without_map: d.noMap,
    is_demo: d.isDemo,
    existing_network_id: d.replaceId,
    confirmation_text: d.replaceId != null ? d.confirmationText : null,
  };
}

export type ConfirmationResult = {
  import_id: string;
  network_id: number;
  network_code: string;
  replacement: boolean;
  task_id: string;
};

/** El análisis previo terminó con un archivo que no se puede leer (mensaje del servidor, en español). */
export class FailedAnalysis extends Error {
  constructor(message: string, public readonly detail: Record<string, unknown> | null = null) {
    super(message);
    this.name = "FailedAnalysis";
  }
}

/**
 * Espera el informe previo (GET /networks/imports/{id}) con plazo acotado y
 * tolerancia solo a errores transitorios, como las demás tareas largas.
 */
export async function waitReport(
  id: string,
  onProgress: (p: AnalysisProgress) => void = () => {},
  intervalMs = 1500
): Promise<ReadyImport> {
  const attempts = Math.ceil(TIMEOUTS_MS.preliminaryReport / intervalMs);
  let consecutiveFailures = 0;
  for (let i = 0; i < attempts; i++) {
    let imp: NetworkImport;
    try {
      imp = (await apiClient.get<NetworkImport>(`/networks/imports/${encodeURIComponent(id)}`)).data;
      consecutiveFailures = 0;
    } catch (err) {
      if (isTransientError(err) && ++consecutiveFailures <= TRANSIENT_RETRIES) {
        await new Promise((r) => setTimeout(r, intervalMs));
        continue;
      }
      throw new Error(describeWaitError(err));
    }
    if (imp.progress) onProgress(imp.progress);
    if (imp.status === "pendiente" && imp.report) return imp as ReadyImport;
    if (imp.status === "error") {
      throw new FailedAnalysis(imp.error || "El archivo no se pudo analizar.", imp.error_detail ?? null);
    }
    if (imp.status !== "analizando") throw new FailedAnalysis(`La importación ya está ${imp.status}.`);
    await new Promise((r) => setTimeout(r, intervalMs));
  }
  throw new WaitTimeoutError(TIMEOUTS_MS.preliminaryReport);
}

/** Sube el .inp y espera su informe previo (asíncrono). */
export function useUploadModel() {
  return useMutation<ReadyImport, unknown, { file: File; onProgress?: (p: AnalysisProgress) => void }>({
    mutationFn: async ({ file, onProgress }) => {
      const form = new FormData();
      form.append("file", file);
      const { data } = await apiClient.post<NetworkImport>("/networks/imports", form, {
        headers: { "Content-Type": "multipart/form-data" },
      });
      return waitReport(data.id, onProgress);
    },
  });
}

export function useConfirmImport() {
  return useMutation<ConfirmationResult, unknown, { id: string; body: ReturnType<typeof confirmationBody> }>({
    mutationFn: async ({ id, body }) => {
      const { data } = await apiClient.post<ConfirmationResult>(
        `/networks/imports/${encodeURIComponent(id)}/confirm`,
        body
      );
      return data;
    },
  });
}

export function useDiscardImport() {
  return useMutation<unknown, unknown, string>({
    mutationFn: async (id) => (await apiClient.post(`/networks/imports/${encodeURIComponent(id)}/discard`)).data,
  });
}

export function useExistingNetworks(isEnabled: boolean) {
  return useQuery<ExistingNetwork[]>({
    queryKey: ["existing-networks"],
    enabled: isEnabled,
    queryFn: async () => (await apiClient.get<ExistingNetwork[]>("/networks/existing")).data,
    staleTime: 30000,
  });
}

export function useCoordinateSystems(isEnabled: boolean) {
  return useQuery<CoordinateSystem[]>({
    queryKey: ["coordinate-systems"],
    enabled: isEnabled,
    queryFn: async () => (await apiClient.get<CoordinateSystem[]>("/networks/coordinate-systems")).data,
    staleTime: Infinity,
  });
}

/** Resultado de la tarea que carga la red. */
export type NetworkLoadResult = { import_stats?: { nodes?: number; pipes?: number } };

/** Lo que se usa de GET /tasks/{task_id} al esperar la carga. */
type LoadTask = {
  state?: string;
  db_status?: string | null;
  progress?: number | null;
  result?: NetworkLoadResult | null;
  error?: string | null;
};

/**
 * Espera la carga (importación a la base + simulación inicial). Plazo acotado
 * y tolerancia solo a errores transitorios (Paso 0 de F10a).
 */
export async function waitLoad(
  taskId: string,
  onProgress: (percentage: number) => void = () => {},
  intervalMs = 3000
): Promise<NetworkLoadResult | null> {
  const attempts = Math.ceil(TIMEOUTS_MS.network / intervalMs);
  let consecutiveFailures = 0;
  for (let i = 0; i < attempts; i++) {
    await new Promise((r) => setTimeout(r, intervalMs));
    let data: LoadTask;
    try {
      data = (await apiClient.get<LoadTask>(`/tasks/${taskId}`)).data;
      consecutiveFailures = 0;
    } catch (err) {
      if (isTransientError(err) && ++consecutiveFailures <= TRANSIENT_RETRIES) continue;
      throw new Error(describeWaitError(err));
    }
    const status = data.db_status || data.state || "PENDING";
    if (typeof data.progress === "number" && data.progress > 0) onProgress(data.progress);
    if (status === "COMPLETED" || status === "SUCCESS") return data.result ?? null;
    if (status === "FAILED" || status === "FAILURE") {
      throw new Error(data.error || "La carga de la red falló en el servidor.");
    }
  }
  throw new WaitTimeoutError(TIMEOUTS_MS.network);
}
