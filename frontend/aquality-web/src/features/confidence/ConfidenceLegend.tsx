// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"use client";

import React from "react";
import { usePathname } from "next/navigation";
import { X } from "lucide-react";
import { useMapStore } from "@/store/mapStore";
import { useActiveNetworkId } from "@/hooks/useActiveNetworkId";
import { useConfidenceSummary, type LevelCount } from "@/hooks/useFieldMeasurements";
import { describeApiError } from "@/lib/api/errors";
import { CONFIDENCE_STYLE } from "@/lib/maplibre/styles";
import { useValidationThresholds } from "@/hooks/usePressureThresholds";
import { fmtInt, fmtNum, timeAgo } from "@/lib/format";

const KEYS: Array<keyof LevelCount> = ["topologia", "simulado", "calibrado_facturacion", "validado_campo"];
const DESCRIPTION: Record<number, string> = {
  0: "Importado, sin simulación reciente",
  1: "Calculado con demandas base del modelo",
  2: "Demandas ajustadas con facturación (calibración aprobada)",
  3: "Contrastado con manómetro o data-logger",
};

function Sample({ level }: { level: 0 | 1 | 2 | 3 }) {
  const e = CONFIDENCE_STYLE[level];
  return (
    <span
      aria-hidden
      className="inline-block shrink-0 rounded-full"
      style={{
        width: e.radius * 2 + 2,
        height: e.radius * 2 + 2,
        background: e.fill,
        border: `${level === 0 ? 1.5 : level === 3 ? 2.5 : 0}px solid ${e.stroke}`,
        boxShadow: level === 3 ? `0 0 0 2px var(--color-surface-card, #1B1E21), 0 0 0 3.5px ${e.stroke}` : undefined,
      }}
    />
  );
}

/**
 * Leyenda y filtro de la capa de confianza: cuántos nodos están respaldados
 * por cada tipo de evidencia. Lo que el Ministerio necesita ver de un vistazo.
 */
export default function ConfidenceLegend() {
  const isActive = useMapStore((s) => s.activeLayers.includes("confianza"));
  const toggleLayer = useMapStore((s) => s.toggleLayer);
  const levels = useMapStore((s) => s.confidenceLevels);
  const toggleLevel = useMapStore((s) => s.toggleConfidenceLevel);
  const networkId = useActiveNetworkId();
  const { data, isLoading, error } = useConfidenceSummary(networkId);
  const { validation } = useValidationThresholds(networkId);
  const pathname = usePathname();

  // Solo en /mapa: el mapa y la capa viven en el cascarón y la capa sigue
  // activa al cambiar de ruta, pero el panel taparía los paneles de las otras
  // herramientas (en /audits cubría los resultados, F0.5).
  if (!isActive || !(pathname === "/map" || pathname?.startsWith("/map/"))) return null;

  return (
    <section
      aria-label="Confianza del modelo"
      className="absolute bottom-24 left-4 z-20 w-[320px] max-w-[calc(100vw-2rem)] rounded-lg border border-line bg-surface-card p-4 text-fg md:left-[336px]"
    >
      <div className="mb-2 flex items-start justify-between gap-2">
        <div>
          <h2 className="text-[17px] font-bold tracking-[-0.01em]">Confianza del modelo</h2>
          <p className="text-[13px] text-fg-muted">Qué respalda la presión de cada nodo</p>
        </div>
        <button
          type="button"
          onClick={() => toggleLayer("confianza")}
          aria-label="Cerrar capa de confianza"
          className="flex h-9 w-9 items-center justify-center rounded-md text-fg-muted hover:bg-surface-raised focus-visible:outline-2 focus-visible:outline-steel"
        >
          <X className="h-4 w-4" aria-hidden />
        </button>
      </div>

      {isLoading && <p className="text-[13px] text-fg-muted">Cargando niveles…</p>}
      {error && (
        <p role="alert" className="rounded-md bg-status-alarm px-3 py-2 text-[13px] font-bold text-surface-base">
          ■ {describeApiError(error)}
        </p>
      )}

      {data && (
        <>
          {data.total_nodes === 0 ? (
            <p className="text-[13px] text-fg-muted">
              Sin datos reales disponibles aún: los niveles se calculan tras la primera simulación de la red.
            </p>
          ) : (
            <>
              <p className="mb-3 text-[15px]">
                <span className="metric-value text-[26px] font-bold">{fmtNum(data.field_validated_percentage, 1)} %</span>{" "}
                <span className="text-fg-muted">de los nodos validados en campo</span>
              </p>
              <ul className="flex flex-col gap-1">
                {KEYS.map((key, i) => {
                  const level = i as 0 | 1 | 2 | 3;
                  const visible = levels.includes(level);
                  return (
                    <li key={key}>
                      <label className="flex min-h-[44px] cursor-pointer items-center gap-3 rounded-md px-2 hover:bg-surface-raised">
                        <input
                          type="checkbox"
                          checked={visible}
                          onChange={() => toggleLevel(level)}
                          className="h-4 w-4 accent-[var(--color-steel)]"
                        />
                        <Sample level={level} />
                        <span className="flex min-w-0 flex-1 flex-col">
                          <span className="text-[15px] font-semibold">{CONFIDENCE_STYLE[level].tag}</span>
                          <span className="truncate text-[13px] text-fg-subtle">{DESCRIPTION[level]}</span>
                        </span>
                        <span className="metric-value text-[15px] tabular-nums">{fmtInt(data.count[key])}</span>
                      </label>
                    </li>
                  );
                })}
              </ul>
              <p className="mt-3 border-t border-line pt-2 text-[13px] text-fg-subtle">
                {validation.warning != null || validation.alarm != null
                  ? `En N3, ámbar ▲ si |medido − simulado| supera ${
                      validation.warning != null ? `${fmtNum(validation.warning, 1)} mca` : "(sin regla)"
                    } y rojo ■ si supera ${validation.alarm != null ? `${fmtNum(validation.alarm, 1)} mca` : "(sin regla)"} (auditoria_reglas).`
                  : "Sin umbrales de validación de campo en auditoria_reglas: los nodos en N3 no se marcan."}
                {data.band_assumptions && (
                  <>
                    {" "}Banda de incertidumbre: Monte Carlo de {data.band_assumptions.samples} corridas
                    (C ±{fmtNum(data.band_assumptions.roughness_variation_c * 100, 0)} %), hora{" "}
                    {data.band_assumptions.reference_hour}:00. Es sensibilidad del modelo, no una medición.
                  </>
                )}
                {data.computed_at && <> Calculado {timeAgo(data.computed_at)}.</>}
              </p>
            </>
          )}
        </>
      )}
    </section>
  );
}
