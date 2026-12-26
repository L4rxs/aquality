// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
import { useMemo } from "react";
import { useQuery } from "@tanstack/react-query";
import { apiClient } from "@/lib/api/client";
import { DEMO_MODE } from "@/lib/demo";
import type { UmbralesPresion, UmbralesValidacion } from "@/lib/maplibre/styles";

// F5: los umbrales de presión del mapa salen de auditoria_reglas (mínima del
// Art. 61 según la población de la red y máxima estática del Art. 62).
// Sin regla, el valor llega null y no se marca ningún nodo.

type Umbral = { valor: number | null; regla: string | null; nota: string; estado: string | null };
export type RespuestaUmbrales = {
  red_id: number;
  minima: Umbral;
  maxima: Umbral;
  /** F6: |medido − simulado| de la validación de campo (▲ advertencia, ■ alarma) */
  validacion?: { advertencia: Umbral; alarma: Umbral };
};

// En la demostración no hay API: se usan los valores de la Res. 0330 rotulados como demo.
const DEMO: RespuestaUmbrales = {
  red_id: 0,
  minima: { valor: 15, regla: "P_MIN_DIN_MAS_12500 (demo)", nota: "Res. 0330 de 2017 Art. 61", estado: "confirmado" },
  maxima: { valor: 50, regla: "P_MAX_EST (demo)", nota: "Res. 0330 de 2017 Art. 62", estado: "confirmado" },
  validacion: {
    advertencia: { valor: 2, regla: "VALIDACION_DELTA_ADVERTENCIA (demo)", nota: "Criterio de operación", estado: "pendiente_revision_ingeniero" },
    alarma: { valor: 5, regla: "VALIDACION_DELTA_ALARMA (demo)", nota: "Criterio de operación", estado: "pendiente_revision_ingeniero" },
  },
};

export function useUmbralesPresion(redId: number | null | undefined) {
  const q = useQuery<RespuestaUmbrales>({
    queryKey: ["umbrales-presion", redId],
    queryFn: async () =>
      DEMO_MODE
        ? DEMO
        : (await apiClient.get<RespuestaUmbrales>("/red/umbrales-presion", { params: { red_id: redId } })).data,
    enabled: redId != null,
    staleTime: 300000,
  });
  const minima = q.data?.minima.valor ?? null;
  const maxima = q.data?.maxima.valor ?? null;
  // Objeto estable mientras no cambien los valores (dependencia de efectos)
  const umbrales: UmbralesPresion = useMemo(() => ({ minima, maxima }), [minima, maxima]);
  return { ...q, umbrales };
}

/** Umbrales de validación de campo de auditoria_reglas (F6), con el mismo pedido que los de presión. */
export function useUmbralesValidacion(redId: number | null | undefined) {
  const q = useUmbralesPresion(redId);
  const advertencia = q.data?.validacion?.advertencia.valor ?? null;
  const alarma = q.data?.validacion?.alarma.valor ?? null;
  const validacion: UmbralesValidacion = useMemo(() => ({ advertencia, alarma }), [advertencia, alarma]);
  return { ...q, validacion };
}
