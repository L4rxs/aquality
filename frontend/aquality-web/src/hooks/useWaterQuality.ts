// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
import { useQuery } from "@tanstack/react-query";
import { apiClient } from "@/lib/api/client";

// ──────────────────────────────────────────────────────────────────────
// TIPOS DE DATOS PARA LA CALIDAD DEL AGUA (R23: Comentarios en español, R4: TS Strict)
// ──────────────────────────────────────────────────────────────────────

export type NodeQuality = {
  node: string;
  timestamp: string;
  chlorine_mg: number;
  age_h: number;
  is_compliant: boolean;
  alert: "cloro_bajo" | "cloro_alto" | "edad_alta" | null;
  /** Coordenadas reales del nodo (null si no tiene geometría) */
  lat: number | null;
  lon: number | null;
};

/** Fila de GET /quality/chlorine tal como la envía la API. */
type QualitySampleDto = {
  node: string;
  timestamp: string;
  chlorine_mg: number | null;
  age_h: number | null;
  is_compliant: boolean;
  alert: string | null;
  lat: number | null;
  lon: number | null;
};

/** Banda normal de la red (configuracion_calidad); null = sin configurar. */
export type QualityBand = { chlorine_min: number | null; chlorine_max: number | null; max_age_h: number | null };

export type FullQuality = {
  total: number;
  band: QualityBand;
  data: NodeQuality[];
  summary: {
    totalSamples: number;
    samplesCompliant: number;
    samplesNonCompliant: number;
    compliancePercentage: number;
    averageChlorine: number;
    averageAge: number;
  };
};

// ──────────────────────────────────────────────────────────────────────
// CÁLCULO DE RESUMEN MÉTRICO ESTADÍSTICO (R23)
// ──────────────────────────────────────────────────────────────────────

function computeQualitySummary(data: NodeQuality[]) {
  const total = data.length;
  if (total === 0) {
    return {
      totalSamples: 0,
      samplesCompliant: 0,
      samplesNonCompliant: 0,
      compliancePercentage: 0,
      averageChlorine: 0,
      averageAge: 0,
    };
  }

  const compliant = data.filter((d) => d.is_compliant).length;
  const nonCompliant = total - compliant;
  const percentage = (compliant / total) * 100;
  
  const chlorineSum = data.reduce((sum, d) => sum + d.chlorine_mg, 0);
  const ageSum = data.reduce((sum, d) => sum + d.age_h, 0);

  return {
    totalSamples: total,
    samplesCompliant: compliant,
    samplesNonCompliant: nonCompliant,
    compliancePercentage: Number(percentage.toFixed(1)),
    averageChlorine: Number((chlorineSum / total).toFixed(2)),
    averageAge: Number((ageSum / total).toFixed(1)),
  };
}

// ──────────────────────────────────────────────────────────────────────
// HOOK PERSONALIZADO useCalidadAgua (R7, R12, R19, R23)
// ──────────────────────────────────────────────────────────────────────

// Solo datos de GET /quality/chlorine (Semana 1, R4): sin muestras de contingencia.
// Registros sin cloro o sin edad se descartan del resumen (no se asume 0).
export function useWaterQuality(networkCode: string | null) {
  return useQuery<FullQuality>({
    queryKey: ["water-quality", networkCode],
    enabled: !!networkCode,
    queryFn: async () => {
      const response = await apiClient.get<{ total: number; data: QualitySampleDto[]; band?: QualityBand }>("/quality/chlorine", {
        params: { network_code: networkCode },
      });
      const data: NodeQuality[] = (response.data?.data ?? [])
        .filter(
          (d): d is QualitySampleDto & { chlorine_mg: number; age_h: number } =>
            typeof d.chlorine_mg === "number" && typeof d.age_h === "number"
        )
        .map((d) => ({
          node: d.node,
          timestamp: d.timestamp,
          chlorine_mg: d.chlorine_mg,
          age_h: d.age_h,
          is_compliant: d.is_compliant,
          alert:
            d.alert === "cloro_bajo" || d.alert === "cloro_alto"
              ? d.alert
              : d.alert === "edad_alta" || d.alert === "edad_excesiva"
                ? "edad_alta"
                : null,
          lat: typeof d.lat === "number" ? d.lat : null,
          lon: typeof d.lon === "number" ? d.lon : null,
        }));
      const band = response.data?.band ?? { chlorine_min: null, chlorine_max: null, max_age_h: null };
      return { total: data.length, band, data, summary: computeQualitySummary(data) };
    },
    refetchInterval: 14400000, // cada 4 h (la cinética de decaimiento es lenta)
    staleTime: 7200000,
  });
}
