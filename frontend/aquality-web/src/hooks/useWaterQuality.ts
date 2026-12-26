// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
import { useQuery } from "@tanstack/react-query";
import { apiClient } from "@/lib/api/client";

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
  /** Coordenadas reales del nodo (null si no tiene geometría) */
  lat: number | null;
  lon: number | null;
};

/** Fila de GET /calidad/cloro tal como la envía la API. */
type QualitySampleDto = {
  nodo: string;
  timestamp: string;
  cloro_mg: number | null;
  edad_h: number | null;
  cumple: boolean;
  alerta: string | null;
  lat: number | null;
  lon: number | null;
};

/** Banda normal de la red (configuracion_calidad); null = sin configurar. */
export type BandaCalidad = { cloro_min: number | null; cloro_max: number | null; edad_max_h: number | null };

export type CalidadCompleta = {
  total: number;
  banda: BandaCalidad;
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

// Solo datos de GET /calidad/cloro (Semana 1, R4): sin muestras de contingencia.
// Registros sin cloro o sin edad se descartan del resumen (no se asume 0).
export function useCalidadAgua(redCodigo: string | null) {
  return useQuery<CalidadCompleta>({
    queryKey: ["calidad-agua", redCodigo],
    enabled: !!redCodigo,
    queryFn: async () => {
      const response = await apiClient.get<{ total: number; datos: QualitySampleDto[]; banda?: BandaCalidad }>("/calidad/cloro", {
        params: { red_codigo: redCodigo },
      });
      const datos: CalidadNodo[] = (response.data?.datos ?? [])
        .filter(
          (d): d is QualitySampleDto & { cloro_mg: number; edad_h: number } =>
            typeof d.cloro_mg === "number" && typeof d.edad_h === "number"
        )
        .map((d) => ({
          nodo: d.nodo,
          timestamp: d.timestamp,
          cloro_mg: d.cloro_mg,
          edad_h: d.edad_h,
          cumple: d.cumple,
          alerta:
            d.alerta === "cloro_bajo" || d.alerta === "cloro_alto"
              ? d.alerta
              : d.alerta === "edad_alta" || d.alerta === "edad_excesiva"
                ? "edad_alta"
                : null,
          lat: typeof d.lat === "number" ? d.lat : null,
          lon: typeof d.lon === "number" ? d.lon : null,
        }));
      const banda = response.data?.banda ?? { cloro_min: null, cloro_max: null, edad_max_h: null };
      return { total: datos.length, banda, datos, resumen: calcularResumenCalidad(datos) };
    },
    refetchInterval: 14400000, // cada 4 h (la cinética de decaimiento es lenta)
    staleTime: 7200000,
  });
}
