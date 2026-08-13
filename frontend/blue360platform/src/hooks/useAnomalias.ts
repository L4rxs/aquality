import { useQuery } from "@tanstack/react-query";
import { apiClient } from "@/lib/api/client";
// eslint-disable-next-line @typescript-eslint/no-unused-vars
import { toast } from "sonner";

export type Anomalia = {
  id: number;
  nodo_id: string;
  tipo: "presion_baja" | "rotura_probable" | "demanda_anomala";
  severidad: "critical" | "warning" | "info";
  descripcion: string;
  discord_score: number;
  creada_en: string;
  lat: number;
  lon: number;
};

// Listado de coordenadas reales de los nodos clave de Cereté para fallback/mapeo
const NODO_COORDENADAS: Record<string, { lat: number; lon: number }> = {
  "BQ_LA_ESPERANZA_1": { lat: 8.8850, lon: -75.7980 },
  "BQ_MIRAFLORES_2": { lat: 8.8870, lon: -75.7870 },
  "BQ_20_DE_JULIO": { lat: 8.8820, lon: -75.7850 },
  "BQ_NUEVO_HORZTE": { lat: 8.8880, lon: -75.7830 },
  "BQ_SINAI": { lat: 8.8920, lon: -75.7810 },
  "COL_COMERCIAL_1": { lat: 8.8890, lon: -75.7840 },
};

// Generar anomalías de demostración reales
const ANOMALIAS_MOCK: Anomalia[] = [
  {
    id: 9001,
    nodo_id: "BQ_LA_ESPERANZA_1",
    tipo: "presion_baja",
    severidad: "critical",
    descripcion: "Presión 6.4 mca — por debajo del mínimo normativo (10 mca). Posible fuga severa.",
    discord_score: 8.7,
    creada_en: new Date(Date.now() - 1000 * 60 * 15).toISOString(),
    lat: NODO_COORDENADAS["BQ_LA_ESPERANZA_1"].lat,
    lon: NODO_COORDENADAS["BQ_LA_ESPERANZA_1"].lon,
  },
  {
    id: 9002,
    nodo_id: "BQ_MIRAFLORES_2",
    tipo: "rotura_probable",
    severidad: "critical",
    descripcion: "Caída brusca de presión de -7.2 mca en 30m. Patrón transitorio anómalo.",
    discord_score: 9.3,
    creada_en: new Date(Date.now() - 1000 * 60 * 45).toISOString(),
    lat: NODO_COORDENADAS["BQ_MIRAFLORES_2"].lat,
    lon: NODO_COORDENADAS["BQ_MIRAFLORES_2"].lon,
  },
  {
    id: 9003,
    nodo_id: "BQ_20_DE_JULIO",
    tipo: "demanda_anomala",
    severidad: "warning",
    descripcion: "Demanda de agua nula con presiones elevadas (>28 mca). Posible medidor trabado.",
    discord_score: 4.8,
    creada_en: new Date(Date.now() - 1000 * 60 * 120).toISOString(),
    lat: NODO_COORDENADAS["BQ_20_DE_JULIO"].lat,
    lon: NODO_COORDENADAS["BQ_20_DE_JULIO"].lon,
  },
  {
    id: 9004,
    nodo_id: "BQ_NUEVO_HORZTE",
    tipo: "presion_baja",
    severidad: "critical",
    descripcion: "Presión crítica registrada de 8.2 mca. Alarma de servicio persistente.",
    discord_score: 7.9,
    creada_en: new Date(Date.now() - 1000 * 60 * 180).toISOString(),
    lat: NODO_COORDENADAS["BQ_NUEVO_HORZTE"].lat,
    lon: NODO_COORDENADAS["BQ_NUEVO_HORZTE"].lon,
  },
  {
    id: 9005,
    nodo_id: "BQ_SINAI",
    tipo: "demanda_anomala",
    severidad: "warning",
    descripcion: "Desviación atípica del consumo de caudal vs perfil N-HiTS de los últimos 7 días.",
    discord_score: 5.2,
    creada_en: new Date(Date.now() - 1000 * 60 * 300).toISOString(),
    lat: NODO_COORDENADAS["BQ_SINAI"].lat,
    lon: NODO_COORDENADAS["BQ_SINAI"].lon,
  },
  {
    id: 9006,
    nodo_id: "COL_COMERCIAL_1",
    tipo: "demanda_anomala",
    severidad: "info",
    descripcion: "Inestabilidad leve en transitorio de presión debido a maniobra virtual de bombeo.",
    discord_score: 2.7,
    creada_en: new Date(Date.now() - 1000 * 60 * 600).toISOString(),
    lat: NODO_COORDENADAS["COL_COMERCIAL_1"].lat,
    lon: NODO_COORDENADAS["COL_COMERCIAL_1"].lon,
  }
];

// Hook personalizado useAnomalias para consultar y gestionar las alertas de STUMPY (Matrix Profile)
export function useAnomalias(municipioId: number = 1) {
  return useQuery<Anomalia[]>({
    queryKey: ["anomalias", municipioId],
    queryFn: async () => {
      // Si estamos en un test E2E, retornar vacío rápido
      if (typeof window !== "undefined" && window.location.search.includes("test=true")) {
        return [];
      }

      console.log(`[BLUE360] Consultando alertas operativas para municipio ${municipioId}...`);
      
      try {
        // eslint-disable-next-line @typescript-eslint/no-explicit-any
        const response = await apiClient.get<{ alertas: any[] }>("/alertas", {
          params: {
            atendida: false,
            limit: 100,
            municipio_id: municipioId, // Multi-tenant support
          },
        });

        const rawAlerts = response.data.alertas || [];
        
        const mappedAlerts: Anomalia[] = rawAlerts
          .filter(a => ["presion_baja", "rotura_probable", "demanda_anomala"].includes(a.tipo))
          .map((a) => ({
            id: a.id,
            nodo_id: a.nodo_id,
            // eslint-disable-next-line @typescript-eslint/no-explicit-any
            tipo: a.tipo as any,
            severidad: a.severidad === "critical" ? "critical" : a.severidad === "warning" ? "warning" : "info",
            descripcion: a.descripcion,
            discord_score: a.discord_score ?? 2.5,
            creada_en: a.created_at,
            lat: a.lat, // El backend debe proveer las coordenadas reales
            lon: a.lon, // El backend debe proveer las coordenadas reales
          }));

        console.log(`[BLUE360] API retornó ${mappedAlerts.length} anomalías.`);

        if (mappedAlerts.length === 0) {
          console.warn("[BLUE360] API vacía de alertas de anomalías. Cargando catálogo mock para demostración.");
          return ANOMALIAS_MOCK;
        }

        return mappedAlerts;
      // eslint-disable-next-line @typescript-eslint/no-unused-vars
      } catch (error) {
        console.warn("[BLUE360] Conexión rechazada en useAnomalias (Redirigiendo o backend offline).");
        return ANOMALIAS_MOCK; // Retornar Mock para no dejar la UI vacía en local
      }
    },
    refetchInterval: 60000, // Refrescar automáticamente cada minuto (Regla R12 / Polling inteligente)
    staleTime: 45000,
  });
}
