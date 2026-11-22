import { useQuery } from "@tanstack/react-query";
import { apiClient } from "@/lib/api/client";

// Alertas operativas reales (GET /alertas). Semana 1: sin catálogo de
// ejemplo; si la API falla, la consulta queda en error y la UI lo muestra.

export type Anomalia = {
  id: number;
  nodo_id: string;
  tipo: "presion_baja" | "rotura_probable" | "demanda_anomala";
  severidad: "critical" | "warning" | "info";
  descripcion: string;
  /** Puntaje de discordancia STUMPY si el backend lo provee (hoy no lo persiste) */
  discord_score: number | null;
  creada_en: string;
  /** Coordenadas del nodo (null si el nodo no tiene geometría) */
  lat: number | null;
  lon: number | null;
};

// Hook personalizado useAnomalias para consultar y gestionar las alertas de STUMPY (Matrix Profile)
export function useAnomalias(municipioId: number = 1) {
  return useQuery<Anomalia[]>({
    queryKey: ["anomalias", municipioId],
    queryFn: async () => {
      // eslint-disable-next-line @typescript-eslint/no-explicit-any
      const response = await apiClient.get<{ alertas: any[] }>("/alertas", {
        params: { atendida: false, activa: true, limit: 100, municipio_id: municipioId },
      });
      return (response.data.alertas ?? [])
        .filter((a) => ["presion_baja", "rotura_probable", "demanda_anomala"].includes(a.tipo))
        .map((a) => ({
          id: a.id,
          nodo_id: a.nodo_id,
          tipo: a.tipo as Anomalia["tipo"],
          severidad:
            a.severidad === "critical" || a.severidad === "alta"
              ? "critical"
              : a.severidad === "warning"
              ? "warning"
              : "info",
          descripcion: a.descripcion,
          discord_score: typeof a.discord_score === "number" ? a.discord_score : null,
          creada_en: a.created_at,
          lat: typeof a.lat === "number" ? a.lat : null,
          lon: typeof a.lon === "number" ? a.lon : null,
        }));
    },
    refetchInterval: 60000, // Refrescar automáticamente cada minuto (Regla R12 / Polling inteligente)
    staleTime: 45000,
  });
}
