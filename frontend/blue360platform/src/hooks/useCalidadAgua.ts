import { useQuery } from "@tanstack/react-query";
import { apiClient } from "@/lib/api/client";
import { toast } from "sonner";

// ──────────────────────────────────────────────────────────────────────
// TIPOS DE DATOS PARA LA CALIDAD DEL AGUA (R23: Comentarios en español, R4: TS Strict)
// ──────────────────────────────────────────────────────────────────────

export type CalidadNodo = {
  nodo: string;
  timestamp: string;
  cloro_mg: number;
  edad_h: number;
  cumple: boolean;
  alerta: "cloro_bajo" | "cloro_alto" | "edad_alta" | null;
};

export type CalidadCompleta = {
  total: number;
  datos: CalidadNodo[];
  resumen: {
    muestrasTotales: number;
    muestrasCumplen: number;
    muestrasNoCumplen: number;
    porcentajeCumplimiento: number;
    cloroPromedio: number;
    edadPromedio: number;
  };
};

// Coordenadas geográficas estimadas de los 9 nodos clave de Cereté
export const CALIDAD_NODO_COORDENADAS: Record<string, { lat: number; lon: number }> = {
  "N-101": { lat: 8.8852, lon: -75.7924 },
  "N-120": { lat: 8.8890, lon: -75.7890 },
  "N-145": { lat: 8.8820, lon: -75.7960 },
  "N-180": { lat: 8.8805, lon: -75.7885 },
  "N-210": { lat: 8.8920, lon: -75.7950 },
  "N-250": { lat: 8.8860, lon: -75.7990 },
  "N-300": { lat: 8.8950, lon: -75.7860 },
  "N-340": { lat: 8.8780, lon: -75.7915 },
  "N-400": { lat: 8.8905, lon: -75.7985 },
};

// ──────────────────────────────────────────────────────────────────────
// MOCK DATA DE CALIDAD DE AGUA DE CONTINGENCIA (Resiliencia Offline - R19)
// ──────────────────────────────────────────────────────────────────────

const MOCKS_CALIDAD: CalidadNodo[] = [
  {
    nodo: "N-101",
    timestamp: new Date().toISOString(),
    cloro_mg: 1.85,
    edad_h: 4.2,
    cumple: true,
    alerta: null,
  },
  {
    nodo: "N-120",
    timestamp: new Date().toISOString(),
    cloro_mg: 1.25,
    edad_h: 12.8,
    cumple: true,
    alerta: null,
  },
  {
    nodo: "N-145",
    timestamp: new Date().toISOString(),
    cloro_mg: 0.85,
    edad_h: 24.5,
    cumple: true,
    alerta: null,
  },
  {
    nodo: "N-180",
    timestamp: new Date().toISOString(),
    cloro_mg: 0.42,
    edad_h: 48.0,
    cumple: true,
    alerta: null,
  },
  {
    nodo: "N-210",
    timestamp: new Date().toISOString(),
    cloro_mg: 0.15,
    edad_h: 74.5,
    cumple: false,
    alerta: "cloro_bajo",
  },
  {
    nodo: "N-250",
    timestamp: new Date().toISOString(),
    cloro_mg: 0.18,
    edad_h: 78.2,
    cumple: false,
    alerta: "edad_alta",
  },
  {
    nodo: "N-300",
    timestamp: new Date().toISOString(),
    cloro_mg: 0.75,
    edad_h: 32.0,
    cumple: true,
    alerta: null,
  },
  {
    nodo: "N-340",
    timestamp: new Date().toISOString(),
    cloro_mg: 0.38,
    edad_h: 55.4,
    cumple: true,
    alerta: null,
  },
  {
    nodo: "N-400",
    timestamp: new Date().toISOString(),
    cloro_mg: 2.15,
    cumple: false,
    edad_h: 8.5,
    alerta: "cloro_alto",
  },
];

// ──────────────────────────────────────────────────────────────────────
// CÁLCULO DE RESUMEN MÉTRICO ESTADÍSTICO (R23)
// ──────────────────────────────────────────────────────────────────────

function calcularResumenCalidad(datos: CalidadNodo[]) {
  const total = datos.length;
  if (total === 0) {
    return {
      muestrasTotales: 0,
      muestrasCumplen: 0,
      muestrasNoCumplen: 0,
      porcentajeCumplimiento: 0,
      cloroPromedio: 0,
      edadPromedio: 0,
    };
  }

  const cumplen = datos.filter((d) => d.cumple).length;
  const noCumplen = total - cumplen;
  const porcentaje = (cumplen / total) * 100;
  
  const sumCloro = datos.reduce((sum, d) => sum + d.cloro_mg, 0);
  const sumEdad = datos.reduce((sum, d) => sum + d.edad_h, 0);

  return {
    muestrasTotales: total,
    muestrasCumplen: cumplen,
    muestrasNoCumplen: noCumplen,
    porcentajeCumplimiento: Number(porcentaje.toFixed(1)),
    cloroPromedio: Number((sumCloro / total).toFixed(2)),
    edadPromedio: Number((sumEdad / total).toFixed(1)),
  };
}

// ──────────────────────────────────────────────────────────────────────
// HOOK PERSONALIZADO useCalidadAgua (R7, R12, R19, R23)
// ──────────────────────────────────────────────────────────────────────

export function useCalidadAgua(municipioId: number = 1) {
  // Traducir ID a código para API
  const municipioCodigo = municipioId === 1 ? "cerete" : "cerete";

  return useQuery<CalidadCompleta>({
    queryKey: ["calidad-agua", municipioId],
    queryFn: async () => {
      try {
        console.log(`[BLUE360] Consultando calidad de agua para municipio: ${municipioCodigo}...`);
        
        // Consumir el endpoint de cloro y calidad
        // eslint-disable-next-line @typescript-eslint/no-explicit-any
        const response = await apiClient.get<{ total: number; datos: any[] }>("/calidad/cloro", {
          params: { municipio: municipioCodigo },
        });

        const rawDatos = response.data?.datos ?? [];

        if (rawDatos.length === 0) {
          throw new Error("No hay registros de calidad en el servidor");
        }

        // Mapear registros de API a tipo CalidadNodo
        // eslint-disable-next-line @typescript-eslint/no-explicit-any
        const mappedDatos: CalidadNodo[] = rawDatos.map((d: any) => {
          // Normalizar tipos de alerta si vienen
          let alerta: "cloro_bajo" | "cloro_alto" | "edad_alta" | null = null;
          if (d.alerta === "cloro_bajo") alerta = "cloro_bajo";
          else if (d.alerta === "cloro_alto") alerta = "cloro_alto";
          else if (d.alerta === "edad_alta") alerta = "edad_alta";

          return {
            nodo: d.nodo,
            timestamp: d.timestamp,
            cloro_mg: d.cloro_mg,
            edad_h: d.edad_h,
            cumple: d.cumple,
            alerta,
          };
        });

        const resumen = calcularResumenCalidad(mappedDatos);

        console.log(`[BLUE360] Calidad de agua obtenida exitosamente. Porcentaje de potabilidad: ${resumen.porcentajeCumplimiento}%`);
        
        return {
          total: mappedDatos.length,
          datos: mappedDatos,
          resumen,
        };
      } catch (error) {
        console.warn(`[BLUE360] Fallo al cargar calidad desde servidor. Activando fallback local:`, error);
        
        toast.info("Cargando simulaciones de calidad química local (contingencia).");

        const resumen = calcularResumenCalidad(MOCKS_CALIDAD);

        return {
          total: MOCKS_CALIDAD.length,
          datos: MOCKS_CALIDAD,
          resumen,
        };
      }
    },
    refetchInterval: 14400000, // Refrescar cada 4 horas (Regla R12: La cinética de decaimiento químico es muy lenta)
    staleTime: 7200000, // 2 horas
  });
}
