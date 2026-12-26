// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
import { useState, useCallback } from "react";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { apiClient } from "@/lib/api/client";
import { downloadName } from "@/lib/api/downloads";
import { describeApiError } from "@/lib/api/errors";
import {
  TIMEOUTS_MS,
  describeWaitError,
  pollInterval,
  retryIfTransient,
  retryDelay,
  useElapsedTimeout,
} from "@/lib/tasks/wait";
import { toast } from "sonner";

// ──────────────────────────────────────────────────────────────────────
// Reportes regulatorios — solo datos del backend (Semana 1, auditoría R4;
// vista /reports en la Semana 4).
//   GET  /reports/history?red_codigo=…   historial con SHA-256 e indicadores
//   POST /reports/weekly?red_codigo=…     generación asíncrona (Celery)
//   GET  /reports/download/{id}          PDF verificado contra su SHA-256
// Un indicador sin registros en el periodo llega como null: se muestra
// "Sin datos", nunca 0.
// ──────────────────────────────────────────────────────────────────────

export type Statistic = {
  records: number;
  mean: number;
  minimum: number;
  maximum: number;
  since: string | null;
  until: string | null;
  non_compliant_records?: number;
};

export type Indicators = {
  period_start: string;
  period_end: string;
  nrw_pct: Statistic | null;
  residual_chlorine_mg_l: Statistic | null;
};

export type ReportItem = {
  id: number;
  network: string;
  network_code: string;
  period_start: string;
  period_end: string;
  generated: string;
  status: "borrador" | "aprobado" | "bloqueado";
  sha256: string | null;
  /** Null en reportes anteriores a la Semana 4 (no guardaban indicadores) */
  indicators: Indicators | null;
  /** F27: documento firmable del reporte (null en reportes anteriores a F27) */
  signature?: { document_id: number; status: "pendiente_firma" | "firmado" | "anulado"; signature_hash: string | null } | null;
};

export type GenerationStatus = "idle" | "encolado" | "generando" | "error";

export function useReports(networkCode: string | null) {
  const queryClient = useQueryClient();
  const [activeTaskId, setActiveTaskId] = useState<string | null>(null);
  const [generationError, setGenerationError] = useState<string | null>(null);

  const history = useQuery<ReportItem[]>({
    queryKey: ["reports-history", networkCode],
    enabled: !!networkCode,
    queryFn: async () => {
      const { data } = await apiClient.get<{ total: number; data: ReportItem[] }>("/reports/history", {
        params: { network_code: networkCode },
      });
      return data?.data ?? [];
    },
    staleTime: 30000,
  });

  const generate = useMutation<{ taskId: string }, unknown, void>({
    mutationFn: async () => {
      if (!networkCode) throw new Error("Seleccione una red hidráulica");
      const { data } = await apiClient.post("/reports/weekly", null, { params: { network_code: networkCode } });
      if (!data?.task_id) throw new Error("El servidor no devolvió un identificador de tarea");
      return { taskId: data.task_id };
    },
    onMutate: () => setGenerationError(null),
    onSuccess: ({ taskId }) => setActiveTaskId(taskId),
    onError: (err) => setGenerationError(describeApiError(err)),
  });

  // Estado real de la tarea en Celery (GET /tasks/{id}). Paso 0 de F10a:
  // reintenta solo errores transitorios; si sigue fallando deja de consultar,
  // muestra el error y permite volver a consultar la misma tarea; tiene plazo.
  const timeout = useElapsedTimeout(activeTaskId, TIMEOUTS_MS.report);
  const task = useQuery<{ state: string; error?: string | null; progress?: number; message?: string | null } | null>({
    queryKey: ["report-task-status", activeTaskId],
    enabled: !!activeTaskId,
    queryFn: async () => {
      const { data } = await apiClient.get(`/tasks/${activeTaskId}`);
      if (data.state === "SUCCESS") {
        setActiveTaskId(null);
        await queryClient.invalidateQueries({ queryKey: ["reports-history"] });
        toast.success("Reporte generado y bloqueado con su huella SHA-256.");
      } else if (data.state === "FAILURE") {
        setActiveTaskId(null);
        setGenerationError(data.error ? `La generación falló en el servidor: ${data.error}` : "La generación falló en el servidor.");
      } else {
        timeout.check();
      }
      return data;
    },
    retry: retryIfTransient,
    retryDelay: retryDelay,
    refetchInterval: (q) => pollInterval(true, q.state.status, 2000),
    staleTime: 0,
  });
  const queryError = activeTaskId && task.isError ? describeWaitError(task.error) : null;
  const { refetch } = task;
  const refetchTask = useCallback(() => {
    timeout.restart();
    void refetch();
  }, [timeout, refetch]);

  /** Descarga el PDF y devuelve el SHA-256 verificado por el servidor. */
  const download = useCallback(async (r: ReportItem): Promise<string> => {
    const response = await apiClient.get(`/reports/download/${r.id}`, { responseType: "blob" });
    const blobUrl = window.URL.createObjectURL(new Blob([response.data], { type: "application/pdf" }));
    const link = document.createElement("a");
    link.href = blobUrl;
    // F11: el nombre lo da el servidor, con el identificador visible no secuencial (REP-…)
    link.download = downloadName(
      response.headers["content-disposition"],
      `reporte_regulatorio_${r.network_code}_${r.period_end}.pdf`,
    );
    document.body.appendChild(link);
    link.click();
    document.body.removeChild(link);
    window.URL.revokeObjectURL(blobUrl);
    return String(response.headers["x-content-sha256"] ?? "");
  }, []);

  const status: GenerationStatus = generate.isPending
    ? "encolado"
    : activeTaskId && !queryError
      ? "generando"
      : generationError || queryError
        ? "error"
        : "idle";

  return {
    reports: history.data ?? [],
    loading: history.isLoading,
    historyError: history.error ? describeApiError(history.error) : null,
    status,
    taskStatus: task.data?.state ?? null,
    /** F24b: progreso real que publica la tarea (etapa y porcentaje). */
    progress: {
      percentage: activeTaskId ? (task.data?.progress ?? 0) : 0,
      message: activeTaskId ? (task.data?.message ?? null) : null,
      queueName: generate.isPending || !task.data || task.data.state === "PENDING",
    },
    generationError: generationError ?? queryError,
    /** Vuelve a consultar la tarea cuyo seguimiento falló (no la repite). */
    refetch: queryError ? refetchTask : undefined,
    generate: () => generate.mutate(),
    download,
  };
}
