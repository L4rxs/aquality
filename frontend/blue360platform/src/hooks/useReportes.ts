import { useState, useCallback } from "react";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { apiClient } from "@/lib/api/client";
import { describeApiError } from "@/lib/api/errors";
import { toast } from "sonner";

// ──────────────────────────────────────────────────────────────────────
// Reportes PDF — solo datos del backend (Semana 1, auditoría R4).
// Antes, ante un fallo se listaba un historial de ejemplo, se simulaban
// tareas en memoria y hasta se descargaba un PDF "SSPD" sintético.
// Ahora cualquier fallo se informa y no se genera ningún documento.
// ──────────────────────────────────────────────────────────────────────

/** El backend solo implementa el reporte semanal (POST /reportes/semanal). */
export type TipoReporte = "semanal";
export type EstadoReporte = "completado";

export type ReporteItem = {
  id: number;
  tipo: TipoReporte;
  periodo_inicio: string | null;
  periodo_fin: string | null;
  generado_en: string;
  /** El backend no expone el tamaño del archivo */
  tamaño_kb: number | null;
  estado: EstadoReporte;
};

export function useReportes(municipioCodigo: string | null) {
  const queryClient = useQueryClient();
  const [activeTaskId, setActiveTaskId] = useState<string | null>(null);
  const [activeReporteId, setActiveReporteId] = useState<number | null>(null);

  const reportesQuery = useQuery<ReporteItem[]>({
    queryKey: ["reportes-historial", municipioCodigo],
    enabled: !!municipioCodigo,
    queryFn: async () => {
      // eslint-disable-next-line @typescript-eslint/no-explicit-any
      const { data } = await apiClient.get<{ total: number; datos: any[] }>("/reportes/historial", {
        params: { municipio: municipioCodigo },
      });
      // eslint-disable-next-line @typescript-eslint/no-explicit-any
      return (data?.datos ?? []).map((d: any) => {
        const [inicio, fin] = typeof d.periodo === "string" && d.periodo.includes(" a ")
          ? d.periodo.split(" a ")
          : [null, null];
        return {
          id: d.id,
          tipo: "semanal" as const,
          periodo_inicio: inicio,
          periodo_fin: fin,
          generado_en: d.generado,
          tamaño_kb: null,
          estado: "completado" as const,
        };
      });
    },
    staleTime: 60000,
  });

  const generarReporteMutation = useMutation<{ taskId: string }, unknown, void>({
    mutationFn: async () => {
      if (!municipioCodigo) throw new Error("No hay una red seleccionada");
      const { data } = await apiClient.post("/reportes/semanal", null, {
        params: { municipio: municipioCodigo },
      });
      if (!data?.task_id) throw new Error("El servidor no devolvió un task_id");
      return { taskId: data.task_id };
    },
    onSuccess: ({ taskId }) => {
      setActiveTaskId(taskId);
      toast.info("Generación de reporte encolada. Esperando al servidor…");
    },
    onError: (err) => toast.error("No se pudo solicitar el reporte", { description: describeApiError(err) }),
  });

  // Polling del estado real de la tarea en Celery
  useQuery({
    queryKey: ["reporte-task-status", activeTaskId],
    enabled: !!activeTaskId,
    queryFn: async () => {
      try {
        const { data } = await apiClient.get(`/tareas/${activeTaskId}`);
        if (data.state === "SUCCESS") {
          setActiveTaskId(null);
          queryClient.invalidateQueries({ queryKey: ["reportes-historial"] });
          toast.success("Reporte generado en el servidor.");
        } else if (data.state === "FAILURE") {
          setActiveTaskId(null);
          toast.error("La generación del PDF falló en el servidor.", { description: data.error ?? undefined });
        }
        return data;
      } catch (err) {
        setActiveTaskId(null);
        toast.error("No se pudo consultar el estado del reporte", { description: describeApiError(err) });
        return null;
      }
    },
    refetchInterval: 2000,
    staleTime: 0,
  });

  const descargarReporte = useCallback(async (reporteId: number) => {
    try {
      const response = await apiClient.get(`/reportes/descargar/${reporteId}`, { responseType: "blob" });
      const blobUrl = window.URL.createObjectURL(new Blob([response.data], { type: "application/pdf" }));
      const link = document.createElement("a");
      link.href = blobUrl;
      link.download = `reporte_${reporteId}.pdf`;
      document.body.appendChild(link);
      link.click();
      document.body.removeChild(link);
      window.URL.revokeObjectURL(blobUrl);
    } catch (err) {
      toast.error("No se pudo descargar el reporte", { description: describeApiError(err) });
    }
  }, []);

  return {
    reportes: reportesQuery.data ?? [],
    isLoadingHistorial: reportesQuery.isLoading,
    errorHistorial: reportesQuery.error ? describeApiError(reportesQuery.error) : null,
    isGenerando: !!activeTaskId,
    generacionState: activeTaskId ? "generando" : "idle",
    activeReporteId,
    setActiveReporteId,
    generarReporte: generarReporteMutation.mutateAsync,
    descargarReporte,
    cancelarGeneracion: () => setActiveTaskId(null),
  };
}
