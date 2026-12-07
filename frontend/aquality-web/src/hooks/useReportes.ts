// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
import { useState, useCallback } from "react";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { apiClient } from "@/lib/api/client";
import { nombreDeDescarga } from "@/lib/api/descargas";
import { describeApiError } from "@/lib/api/errors";
import {
  PLAZOS_MS,
  describirErrorEspera,
  intervaloMientras,
  reintentarSiTransitorio,
  retrasoReintento,
  usePlazoEspera,
} from "@/lib/tareas/espera";
import { toast } from "sonner";

// ──────────────────────────────────────────────────────────────────────
// Reportes regulatorios — solo datos del backend (Semana 1, auditoría R4;
// vista /reportes en la Semana 4).
//   GET  /reportes/historial?red_codigo=…   historial con SHA-256 e indicadores
//   POST /reportes/semanal?red_codigo=…     generación asíncrona (Celery)
//   GET  /reportes/descargar/{id}          PDF verificado contra su SHA-256
// Un indicador sin registros en el periodo llega como null: se muestra
// "Sin datos", nunca 0.
// ──────────────────────────────────────────────────────────────────────

export type Estadistica = {
  registros: number;
  promedio: number;
  minimo: number;
  maximo: number;
  desde: string | null;
  hasta: string | null;
  registros_no_cumplen?: number;
};

export type Indicadores = {
  periodo_inicio: string;
  periodo_fin: string;
  ianc_pct: Estadistica | null;
  cloro_residual_mg_l: Estadistica | null;
};

export type ReporteItem = {
  id: number;
  red: string;
  red_codigo: string;
  periodo_inicio: string;
  periodo_fin: string;
  generado: string;
  estado: "borrador" | "aprobado" | "bloqueado";
  sha256: string | null;
  /** Null en reportes anteriores a la Semana 4 (no guardaban indicadores) */
  indicadores: Indicadores | null;
  /** F27: documento firmable del reporte (null en reportes anteriores a F27) */
  firma?: { documento_id: number; estado: "pendiente_firma" | "firmado" | "anulado"; huella_firma: string | null } | null;
};

export type EstadoGeneracion = "idle" | "encolado" | "generando" | "error";

export function useReportes(redCodigo: string | null) {
  const queryClient = useQueryClient();
  const [activeTaskId, setActiveTaskId] = useState<string | null>(null);
  const [errorGeneracion, setErrorGeneracion] = useState<string | null>(null);

  const historial = useQuery<ReporteItem[]>({
    queryKey: ["reportes-historial", redCodigo],
    enabled: !!redCodigo,
    queryFn: async () => {
      const { data } = await apiClient.get<{ total: number; datos: ReporteItem[] }>("/reportes/historial", {
        params: { red_codigo: redCodigo },
      });
      return data?.datos ?? [];
    },
    staleTime: 30000,
  });

  const generar = useMutation<{ taskId: string }, unknown, void>({
    mutationFn: async () => {
      if (!redCodigo) throw new Error("Seleccione una red hidráulica");
      const { data } = await apiClient.post("/reportes/semanal", null, { params: { red_codigo: redCodigo } });
      if (!data?.task_id) throw new Error("El servidor no devolvió un identificador de tarea");
      return { taskId: data.task_id };
    },
    onMutate: () => setErrorGeneracion(null),
    onSuccess: ({ taskId }) => setActiveTaskId(taskId),
    onError: (err) => setErrorGeneracion(describeApiError(err)),
  });

  // Estado real de la tarea en Celery (GET /tareas/{id}). Paso 0 de F10a:
  // reintenta solo errores transitorios; si sigue fallando deja de consultar,
  // muestra el error y permite volver a consultar la misma tarea; tiene plazo.
  const plazo = usePlazoEspera(activeTaskId, PLAZOS_MS.reporte);
  const tarea = useQuery<{ state: string; error?: string | null; progress?: number; mensaje?: string | null } | null>({
    queryKey: ["reporte-task-status", activeTaskId],
    enabled: !!activeTaskId,
    queryFn: async () => {
      const { data } = await apiClient.get(`/tareas/${activeTaskId}`);
      if (data.state === "SUCCESS") {
        setActiveTaskId(null);
        await queryClient.invalidateQueries({ queryKey: ["reportes-historial"] });
        toast.success("Reporte generado y bloqueado con su huella SHA-256.");
      } else if (data.state === "FAILURE") {
        setActiveTaskId(null);
        setErrorGeneracion(data.error ? `La generación falló en el servidor: ${data.error}` : "La generación falló en el servidor.");
      } else {
        plazo.comprobar();
      }
      return data;
    },
    retry: reintentarSiTransitorio,
    retryDelay: retrasoReintento,
    refetchInterval: (q) => intervaloMientras(true, q.state.status, 2000),
    staleTime: 0,
  });
  const errorConsulta = activeTaskId && tarea.isError ? describirErrorEspera(tarea.error) : null;
  const { refetch } = tarea;
  const reconsultar = useCallback(() => {
    plazo.reiniciar();
    void refetch();
  }, [plazo, refetch]);

  /** Descarga el PDF y devuelve el SHA-256 verificado por el servidor. */
  const descargar = useCallback(async (r: ReporteItem): Promise<string> => {
    const response = await apiClient.get(`/reportes/descargar/${r.id}`, { responseType: "blob" });
    const blobUrl = window.URL.createObjectURL(new Blob([response.data], { type: "application/pdf" }));
    const link = document.createElement("a");
    link.href = blobUrl;
    // F11: el nombre lo da el servidor, con el identificador visible no secuencial (REP-…)
    link.download = nombreDeDescarga(
      response.headers["content-disposition"],
      `reporte_regulatorio_${r.red_codigo}_${r.periodo_fin}.pdf`,
    );
    document.body.appendChild(link);
    link.click();
    document.body.removeChild(link);
    window.URL.revokeObjectURL(blobUrl);
    return String(response.headers["x-content-sha256"] ?? "");
  }, []);

  const estado: EstadoGeneracion = generar.isPending
    ? "encolado"
    : activeTaskId && !errorConsulta
      ? "generando"
      : errorGeneracion || errorConsulta
        ? "error"
        : "idle";

  return {
    reportes: historial.data ?? [],
    cargando: historial.isLoading,
    errorHistorial: historial.error ? describeApiError(historial.error) : null,
    estado,
    estadoTarea: tarea.data?.state ?? null,
    /** F24b: progreso real que publica la tarea (etapa y porcentaje). */
    progreso: {
      porcentaje: activeTaskId ? (tarea.data?.progress ?? 0) : 0,
      mensaje: activeTaskId ? (tarea.data?.mensaje ?? null) : null,
      enCola: generar.isPending || !tarea.data || tarea.data.state === "PENDING",
    },
    errorGeneracion: errorGeneracion ?? errorConsulta,
    /** Vuelve a consultar la tarea cuyo seguimiento falló (no la repite). */
    reconsultar: errorConsulta ? reconsultar : undefined,
    generar: () => generar.mutate(),
    descargar,
  };
}
