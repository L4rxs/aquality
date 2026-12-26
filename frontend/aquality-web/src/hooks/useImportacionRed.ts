// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
// ──────────────────────────────────────────────────────────────────────
// "Añadir red" en dos pasos (F25)
//   1. POST /redes/importaciones            → encola el informe previo (no crea la red)
//      GET  /redes/importaciones/{id}       → progreso por etapa hasta tener el informe
//      (paso 0A de F27: el análisis de una red de 5.000 nodos pasaba de los 30 s
//      del cliente HTTP; ahora es asíncrono, como el resto desde F10a)
//   2. POST /redes/importaciones/{id}/confirmar
//        nombre, población (Art. 61), sistema de coordenadas si es ambiguo,
//        puntos de control si son locales, y SOLO si el usuario la eligió,
//        la red a reemplazar con su nombre escrito como confirmación.
//   3. GET /tareas/{task_id} hasta que la carga termina y la red se activa.
// ──────────────────────────────────────────────────────────────────────
import { useMutation, useQuery } from "@tanstack/react-query";
import { apiClient } from "@/lib/api/client";
import {
  EsperaVencida,
  PLAZOS_MS,
  REINTENTOS_TRANSITORIOS,
  describirErrorEspera,
  esErrorTransitorio,
} from "@/lib/tareas/espera";

export type CandidatoCrs = {
  codigo: string;
  nombre: string;
  equivalentes: string[];
  centro: { lon: number; lat: number };
  area: string;
};

export type NodoReferencia = { id: string; tipo: string; x: number; y: number };

export type EstadoCoordenadas = "detectado" | "ambiguo" | "locales" | "sin_coordenadas";

export type ProblemaDiagnostico = {
  codigo: string;
  severidad: "bloqueante" | "advertencia";
  mensaje: string;
  total: number;
  ejemplos: string[];
};

export type InformePrevio = {
  archivo: {
    nombre: string;
    bytes: number;
    sha256: string;
    codificacion: string;
    codificacion_detalle: string;
    lineas: number;
    normalizado_utf8: boolean;
  };
  nombre_sugerido: string;
  codigo_sugerido?: string;
  modelo: {
    unidades_caudal: string;
    formula_perdidas: string;
    formula_nombre: string;
    modelo_demanda: string;
    tiempos: { duracion: string; paso_hidraulico: string } & Record<string, unknown>;
    calidad: { parametro: string } & Record<string, unknown>;
  } & Record<string, unknown>;
  elementos: Record<string, number | Record<string, number>>;
  coordenadas: {
    estado: EstadoCoordenadas;
    mensaje: string;
    nodos_con_coordenadas: number;
    nodos_sin_coordenadas: number;
    candidatos: CandidatoCrs[];
    crs_detectado: string | null;
    nodos_referencia: NodoReferencia[];
  };
  diagnostico: { problemas: ProblemaDiagnostico[]; bloqueantes: number; advertencias: number; componentes: number };
  simulacion_prueba: { ok: boolean; mensaje: string; segundos?: number };
  /** Sectores declarados en [TAGS] (paso 0A de F27). */
  sectores?: {
    detectados: number;
    codigos: string[];
    nodos_sin_sector: number;
    criterio: string;
    mensaje: string;
    /** F27b (D-F11-1): etiquetas que no se toman como sector y por qué. */
    etiquetas_descartadas?: Record<string, string>;
  };
  /** El título dice "demostración": se propone marcar la casilla; el usuario confirma. */
  sugerir_demostracion?: boolean;
  segundos_analisis?: number;
  respetado: string[];
  no_soportado: Array<{ elemento: string; detalle: string; efecto: string }>;
  apto: boolean;
};

export type ProgresoAnalisis = { etapa: string; porcentaje: number; mensaje: string };

export type Importacion = {
  id: string;
  estado: "analizando" | "error" | "pendiente" | "confirmada" | "descartada";
  informe: InformePrevio | null;
  progreso?: ProgresoAnalisis | null;
  error?: string | null;
  error_detalle?: Record<string, unknown> | null;
};

/** Importación con su informe ya listo. */
export type ImportacionLista = Importacion & { informe: InformePrevio };

export type RedExistente = {
  id: number;
  codigo: string;
  nombre: string;
  activo: boolean;
  es_demostracion: boolean;
  nodos: number;
  actualizado_en: string | null;
};

export type SistemaCoordenadas = { codigo: string; nombre: string; area: string; geografico: boolean };

export type PuntoControl = { nodo: string; lon: number; lat: number };

/** Lo que el usuario decide sobre el informe previo. */
export type Decision = {
  nombre: string;
  departamento: string;
  poblacion: string;
  poblacionDesconocida: boolean;
  crs: string;
  puntosControl: PuntoControl[];
  sinMapa: boolean;
  esDemostracion: boolean;
  reemplazarId: number | null;
  confirmacionTexto: string;
};

export function decisionInicial(informe: InformePrevio): Decision {
  return {
    nombre: informe.nombre_sugerido,
    departamento: "",
    poblacion: "",
    poblacionDesconocida: false,
    crs: informe.coordenadas.crs_detectado ?? "",
    puntosControl: [],
    sinMapa: informe.coordenadas.estado === "sin_coordenadas",
    esDemostracion: informe.sugerir_demostracion === true,
    reemplazarId: null,
    confirmacionTexto: "",
  };
}

/**
 * Qué falta para poder confirmar (lista vacía = se puede).
 * El backend vuelve a validar todo; esto solo evita un viaje inútil.
 */
export function faltantes(informe: InformePrevio, d: Decision, redes: RedExistente[]): string[] {
  const falta: string[] = [];
  if (!informe.apto) falta.push("El modelo tiene errores bloqueantes: corríjalos en EPANET y vuelva a subirlo");
  if (d.nombre.trim().length < 2) falta.push("Escriba el nombre de la red");
  const poblacion = Number(d.poblacion);
  if (!d.poblacionDesconocida && !(Number.isInteger(poblacion) && poblacion > 0)) {
    falta.push("Indique la población servida (Art. 61) o marque que no se conoce");
  }
  const estado = informe.coordenadas.estado;
  if (!d.sinMapa) {
    if (estado === "ambiguo" && !d.crs) falta.push("Elija el sistema de coordenadas del modelo");
    if (estado === "locales" && d.puntosControl.length < 2) {
      falta.push("Georreferencie con dos o más puntos de control, o importe sin mapa");
    }
  }
  if (d.reemplazarId != null) {
    const red = redes.find((r) => r.id === d.reemplazarId);
    if (!red) falta.push("La red elegida para reemplazar ya no existe");
    else if (d.confirmacionTexto !== red.nombre) {
      falta.push(`Para reemplazar, escriba exactamente el nombre de la red: ${red.nombre}`);
    }
  }
  return falta;
}

/** Cuerpo de POST /redes/importaciones/{id}/confirmar. */
export function cuerpoConfirmacion(informe: InformePrevio, d: Decision) {
  const estado = informe.coordenadas.estado;
  return {
    nombre: d.nombre.trim(),
    departamento: d.departamento.trim() || null,
    poblacion: d.poblacionDesconocida ? null : Number(d.poblacion),
    poblacion_desconocida: d.poblacionDesconocida,
    crs: !d.sinMapa && (estado === "ambiguo" || estado === "detectado") && d.crs ? d.crs : null,
    puntos_control: !d.sinMapa && estado === "locales" ? d.puntosControl : null,
    sin_mapa: d.sinMapa,
    es_demostracion: d.esDemostracion,
    red_existente_id: d.reemplazarId,
    confirmacion_texto: d.reemplazarId != null ? d.confirmacionTexto : null,
  };
}

export type ResultadoConfirmacion = {
  importacion_id: string;
  red_id: number;
  codigo_red: string;
  reemplazo: boolean;
  task_id: string;
};

/** El análisis previo terminó con un archivo que no se puede leer (mensaje del servidor, en español). */
export class AnalisisFallido extends Error {
  constructor(message: string, public readonly detalle: Record<string, unknown> | null = null) {
    super(message);
    this.name = "AnalisisFallido";
  }
}

/**
 * Espera el informe previo (GET /redes/importaciones/{id}) con plazo acotado y
 * tolerancia solo a errores transitorios, como las demás tareas largas.
 */
export async function esperarInforme(
  id: string,
  alProgresar: (p: ProgresoAnalisis) => void = () => {},
  intervaloMs = 1500
): Promise<ImportacionLista> {
  const intentos = Math.ceil(PLAZOS_MS.informe / intervaloMs);
  let fallosSeguidos = 0;
  for (let i = 0; i < intentos; i++) {
    let imp: Importacion;
    try {
      imp = (await apiClient.get<Importacion>(`/redes/importaciones/${encodeURIComponent(id)}`)).data;
      fallosSeguidos = 0;
    } catch (err) {
      if (esErrorTransitorio(err) && ++fallosSeguidos <= REINTENTOS_TRANSITORIOS) {
        await new Promise((r) => setTimeout(r, intervaloMs));
        continue;
      }
      throw new Error(describirErrorEspera(err));
    }
    if (imp.progreso) alProgresar(imp.progreso);
    if (imp.estado === "pendiente" && imp.informe) return imp as ImportacionLista;
    if (imp.estado === "error") {
      throw new AnalisisFallido(imp.error || "El archivo no se pudo analizar.", imp.error_detalle ?? null);
    }
    if (imp.estado !== "analizando") throw new AnalisisFallido(`La importación ya está ${imp.estado}.`);
    await new Promise((r) => setTimeout(r, intervaloMs));
  }
  throw new EsperaVencida(PLAZOS_MS.informe);
}

/** Sube el .inp y espera su informe previo (asíncrono). */
export function useSubirModelo() {
  return useMutation<ImportacionLista, unknown, { archivo: File; alProgresar?: (p: ProgresoAnalisis) => void }>({
    mutationFn: async ({ archivo, alProgresar }) => {
      const form = new FormData();
      form.append("file", archivo);
      const { data } = await apiClient.post<Importacion>("/redes/importaciones", form, {
        headers: { "Content-Type": "multipart/form-data" },
      });
      return esperarInforme(data.id, alProgresar);
    },
  });
}

export function useConfirmarImportacion() {
  return useMutation<ResultadoConfirmacion, unknown, { id: string; cuerpo: ReturnType<typeof cuerpoConfirmacion> }>({
    mutationFn: async ({ id, cuerpo }) => {
      const { data } = await apiClient.post<ResultadoConfirmacion>(
        `/redes/importaciones/${encodeURIComponent(id)}/confirmar`,
        cuerpo
      );
      return data;
    },
  });
}

export function useDescartarImportacion() {
  return useMutation<unknown, unknown, string>({
    mutationFn: async (id) => (await apiClient.post(`/redes/importaciones/${encodeURIComponent(id)}/descartar`)).data,
  });
}

export function useRedesExistentes(habilitado: boolean) {
  return useQuery<RedExistente[]>({
    queryKey: ["redes-existentes"],
    enabled: habilitado,
    queryFn: async () => (await apiClient.get<RedExistente[]>("/redes/existentes")).data,
    staleTime: 30000,
  });
}

export function useSistemasCoordenadas(habilitado: boolean) {
  return useQuery<SistemaCoordenadas[]>({
    queryKey: ["sistemas-coordenadas"],
    enabled: habilitado,
    queryFn: async () => (await apiClient.get<SistemaCoordenadas[]>("/redes/sistemas-coordenadas")).data,
    staleTime: Infinity,
  });
}

/** Resultado de la tarea que carga la red. */
export type NetworkLoadResult = { import_stats?: { nodos?: number; tuberias?: number } };

/** Lo que se usa de GET /tareas/{task_id} al esperar la carga. */
type LoadTask = {
  state?: string;
  estado_db?: string | null;
  progress?: number | null;
  result?: NetworkLoadResult | null;
  error?: string | null;
};

/**
 * Espera la carga (importación a la base + simulación inicial). Plazo acotado
 * y tolerancia solo a errores transitorios (Paso 0 de F10a).
 */
export async function esperarCarga(
  taskId: string,
  alProgresar: (porcentaje: number) => void = () => {},
  intervaloMs = 3000
): Promise<NetworkLoadResult | null> {
  const intentos = Math.ceil(PLAZOS_MS.red / intervaloMs);
  let fallosSeguidos = 0;
  for (let i = 0; i < intentos; i++) {
    await new Promise((r) => setTimeout(r, intervaloMs));
    let data: LoadTask;
    try {
      data = (await apiClient.get<LoadTask>(`/tareas/${taskId}`)).data;
      fallosSeguidos = 0;
    } catch (err) {
      if (esErrorTransitorio(err) && ++fallosSeguidos <= REINTENTOS_TRANSITORIOS) continue;
      throw new Error(describirErrorEspera(err));
    }
    const estado = data.estado_db || data.state || "PENDING";
    if (typeof data.progress === "number" && data.progress > 0) alProgresar(data.progress);
    if (estado === "COMPLETED" || estado === "SUCCESS") return data.result ?? null;
    if (estado === "FAILED" || estado === "FAILURE") {
      throw new Error(data.error || "La carga de la red falló en el servidor.");
    }
  }
  throw new EsperaVencida(PLAZOS_MS.red);
}
