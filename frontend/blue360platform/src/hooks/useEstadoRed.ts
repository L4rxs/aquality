import { useQuery } from "@tanstack/react-query";
import { apiClient } from "@/lib/api/client";

export type EstadoNodo = {
  nodo_id: string;
  presion: number | null;
  demanda: number | null;
};

export type EstadoRed = {
  modo: "historico" | "pronostico";
  solicitado: string;
  timestamp: string | null;
  generado_en: string | null;
  pronostico_hasta: string | null;
  sin_datos: boolean;
  resumen: {
    presion_media: number;
    presion_min: number;
    nodos_presion_baja: number;
    demanda_total_lps: number;
    nodos_con_nhits: number;
  } | null;
  nodos: EstadoNodo[];
};

// Fecha del calendario (YYYY-MM-DD local) + minutos desde medianoche -> ISO UTC
export function calendarioAIso(simulationDate: string, simulationMinutes: number): string {
  const fecha = new Date(`${simulationDate}T00:00:00`);
  fecha.setMinutes(fecha.getMinutes() + simulationMinutes);
  return fecha.toISOString();
}

// Estado de la red en la fecha/hora del calendario: histórico si ya pasó,
// pronóstico (EPANET + demanda N-HiTS) si es futura.
export function useEstadoRed(municipioId: number, simulationDate: string, simulationMinutes: number) {
  // El backend resuelve por hora: redondear evita una consulta por minuto del slider
  const fechaHora = calendarioAIso(simulationDate, Math.floor(simulationMinutes / 60) * 60);

  return useQuery<EstadoRed | null>({
    queryKey: ["estado-red", municipioId, fechaHora],
    queryFn: async () => {
      try {
        const { data } = await apiClient.get<EstadoRed>("/pronostico/estado-red", {
          params: { municipio_id: municipioId, fecha_hora: fechaHora },
        });
        return data;
      // eslint-disable-next-line @typescript-eslint/no-unused-vars
      } catch (error) {
        console.warn("[BLUE360] Error cargando estado de red para el calendario (API offline).");
        return null;
      }
    },
    staleTime: 5 * 60 * 1000,
    refetchInterval: 15 * 60 * 1000,
  });
}
