// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"use client";

import React from "react";
import { usePathname } from "next/navigation";
import { X } from "lucide-react";
import { useMapStore } from "@/store/mapStore";
import { useActiveNetworkId } from "@/hooks/useActiveNetworkId";
import { useResumenConfianza, type ConteoNiveles } from "@/hooks/useFieldMeasurements";
import { describeApiError } from "@/lib/api/errors";
import { CONFIANZA_ESTILO } from "@/lib/maplibre/styles";
import { useUmbralesValidacion } from "@/hooks/usePressureThresholds";
import { fmtInt, fmtNum, timeAgo } from "@/lib/format";

const CLAVES: Array<keyof ConteoNiveles> = ["topologia", "simulado", "calibrado_facturacion", "validado_campo"];
const DESCRIPCION: Record<number, string> = {
  0: "Importado, sin simulación reciente",
  1: "Calculado con demandas base del modelo",
  2: "Demandas ajustadas con facturación (calibración aprobada)",
  3: "Contrastado con manómetro o data-logger",
};

function Muestra({ nivel }: { nivel: 0 | 1 | 2 | 3 }) {
  const e = CONFIANZA_ESTILO[nivel];
  return (
    <span
      aria-hidden
      className="inline-block shrink-0 rounded-full"
      style={{
        width: e.radio * 2 + 2,
        height: e.radio * 2 + 2,
        background: e.fill,
        border: `${nivel === 0 ? 1.5 : nivel === 3 ? 2.5 : 0}px solid ${e.stroke}`,
        boxShadow: nivel === 3 ? `0 0 0 2px var(--color-surface-card, #1B1E21), 0 0 0 3.5px ${e.stroke}` : undefined,
      }}
    />
  );
}

/**
 * Leyenda y filtro de la capa de confianza: cuántos nodos están respaldados
 * por cada tipo de evidencia. Lo que el Ministerio necesita ver de un vistazo.
 */
export default function ConfianzaLegend() {
  const activa = useMapStore((s) => s.activeLayers.includes("confianza"));
  const toggleLayer = useMapStore((s) => s.toggleLayer);
  const niveles = useMapStore((s) => s.confianzaNiveles);
  const toggleNivel = useMapStore((s) => s.toggleConfianzaNivel);
  const redId = useActiveNetworkId();
  const { data, isLoading, error } = useResumenConfianza(redId);
  const { validacion } = useUmbralesValidacion(redId);
  const pathname = usePathname();

  // Solo en /mapa: el mapa y la capa viven en el cascarón y la capa sigue
  // activa al cambiar de ruta, pero el panel taparía los paneles de las otras
  // herramientas (en /auditoria cubría los resultados, F0.5).
  if (!activa || !(pathname === "/map" || pathname?.startsWith("/map/"))) return null;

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
          {data.total_nodos === 0 ? (
            <p className="text-[13px] text-fg-muted">
              Sin datos reales disponibles aún: los niveles se calculan tras la primera simulación de la red.
            </p>
          ) : (
            <>
              <p className="mb-3 text-[15px]">
                <span className="metric-value text-[26px] font-bold">{fmtNum(data.porcentaje_validado_campo, 1)} %</span>{" "}
                <span className="text-fg-muted">de los nodos validados en campo</span>
              </p>
              <ul className="flex flex-col gap-1">
                {CLAVES.map((clave, i) => {
                  const nivel = i as 0 | 1 | 2 | 3;
                  const visible = niveles.includes(nivel);
                  return (
                    <li key={clave}>
                      <label className="flex min-h-[44px] cursor-pointer items-center gap-3 rounded-md px-2 hover:bg-surface-raised">
                        <input
                          type="checkbox"
                          checked={visible}
                          onChange={() => toggleNivel(nivel)}
                          className="h-4 w-4 accent-[var(--color-steel)]"
                        />
                        <Muestra nivel={nivel} />
                        <span className="flex min-w-0 flex-1 flex-col">
                          <span className="text-[15px] font-semibold">{CONFIANZA_ESTILO[nivel].etiqueta}</span>
                          <span className="truncate text-[13px] text-fg-subtle">{DESCRIPCION[nivel]}</span>
                        </span>
                        <span className="metric-value text-[15px] tabular-nums">{fmtInt(data.conteo[clave])}</span>
                      </label>
                    </li>
                  );
                })}
              </ul>
              <p className="mt-3 border-t border-line pt-2 text-[13px] text-fg-subtle">
                {validacion.advertencia != null || validacion.alarma != null
                  ? `En N3, ámbar ▲ si |medido − simulado| supera ${
                      validacion.advertencia != null ? `${fmtNum(validacion.advertencia, 1)} mca` : "(sin regla)"
                    } y rojo ■ si supera ${validacion.alarma != null ? `${fmtNum(validacion.alarma, 1)} mca` : "(sin regla)"} (auditoria_reglas).`
                  : "Sin umbrales de validación de campo en auditoria_reglas: los nodos en N3 no se marcan."}
                {data.supuestos_banda && (
                  <>
                    {" "}Banda de incertidumbre: Monte Carlo de {data.supuestos_banda.muestras} corridas
                    (C ±{fmtNum(data.supuestos_banda.variacion_rugosidad_c * 100, 0)} %), hora{" "}
                    {data.supuestos_banda.hora_referencia}:00. Es sensibilidad del modelo, no una medición.
                  </>
                )}
                {data.calculado_en && <> Calculado {timeAgo(data.calculado_en)}.</>}
              </p>
            </>
          )}
        </>
      )}
    </section>
  );
}
