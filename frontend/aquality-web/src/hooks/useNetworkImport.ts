// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
// ──────────────────────────────────────────────────────────────────────
// "Añadir red" in two steps (F25)
//   1. POST /networks/imports            → enqueues the preliminary report (does not create the
//      network)
//      GET  /networks/imports/{id}       → progress per stage until the report is ready
//      (step 0A of F27: the analysis of a 5,000-node network exceeded the 30 s
//      of the HTTP client; now it is asynchronous, like the rest since F10a)
//   2. POST /networks/imports/{id}/confirm
//        name, population (Art. 61), coordinate system if it is ambiguous,
//        control points if they are local and, ONLY if the user chose it,
//        the network to replace with its name typed as confirmation.
//   3. GET /tasks/{task_id} until the load ends and the network is activated.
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
  /** Sectors declared in [TAGS] (step 0A of F27). */
  sectors?: {
    detected: number;
    codes: string[];
    nodes_without_sector: number;
    criterion: string;
    message: string;
    /** F27b (D-F11-1): labels that are not taken as a sector and why. */
    discarded_tags?: Record<string, string>;
  };
  /** The title says "demostración": ticking the box is proposed; the user confirms. */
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

/** Import with its report ready. */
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

/** What the user decides about the preliminary report. */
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
 * What is missing to be able to confirm (empty list = it is possible). The backend validates
 * everything again; this only avoids a useless trip.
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

/** Body of POST /networks/imports/{id}/confirm. */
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

/**
 * The preliminary analysis ended with a file that cannot be read (message from the server, in
 * Spanish).
 */
export class FailedAnalysis extends Error {
  constructor(message: string, public readonly detail: Record<string, unknown> | null = null) {
    super(message);
    this.name = "FailedAnalysis";
  }
}

/**
 * Waits for the preliminary report (GET /networks/imports/{id}) with a bounded timeout and
 * tolerance only to transient errors, like the other long tasks.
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

/** Uploads the .inp and waits for its preliminary report (asynchronous). */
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

/** Result of the task that loads the network. */
export type NetworkLoadResult = { import_stats?: { nodes?: number; pipes?: number } };

/** What is used of GET /tasks/{task_id} while waiting for the load. */
type LoadTask = {
  state?: string;
  db_status?: string | null;
  progress?: number | null;
  result?: NetworkLoadResult | null;
  error?: string | null;
};

/**
 * Waits for the load (import into the database + initial simulation). Bounded timeout and tolerance
 * only to transient errors (step 0 of F10a).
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
