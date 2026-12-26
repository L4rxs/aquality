// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"use client";

import { useActiveNetworkId } from "@/hooks/useActiveNetworkId";
import React, { useMemo, useState } from "react";
import ModulePanel, { ModulePanelMessage, ModulePanelSkeleton } from "@/components/layout/ModulePanel";
import RangeIndicator from "@/components/scada/RangeIndicator";
import Histogram from "@/components/charts/Histogram";
import { useWaterQuality, type NodeQuality } from "@/hooks/useWaterQuality";
import { useNetworkCode, useNetworks } from "@/hooks/useNetworks";
import { describeApiError } from "@/lib/api/errors";
import { fmtFullDateTime, fmtInt, fmtNum } from "@/lib/format";
import { useUIStore } from "@/store/uiStore";

type Filter = "fuera" | "todos";

const REASON: Record<NonNullable<NodeQuality["alert"]>, { text: string; marker: string; class: string }> = {
  cloro_bajo: { text: "Cloro bajo", marker: "■", class: "text-status-alarm" },
  cloro_alto: { text: "Cloro alto", marker: "▲", class: "text-status-warning" },
  edad_alta: { text: "Agua estancada", marker: "▲", class: "text-status-warning" },
};

const PRIORITY: Record<string, number> = { cloro_bajo: 0, cloro_alto: 1, edad_alta: 2 };

/**
 * Water quality and age (F24b): residual chlorine and age per node according to the quality
 * simulation of the model, with their normal band and distribution. They are results of the model,
 * not laboratory samples, and they are labelled so.
 */
export default function QualityDashboard() {
  const activeNetworkId = useActiveNetworkId();
  const setMapFocusTarget = useUIStore((s) => s.setMapFocusTarget);
  const networkCode = useNetworkCode(activeNetworkId);
  const { data: networks } = useNetworks();
  const networkName = networks?.find((r) => r.code === networkCode)?.name ?? networkCode ?? "";
  const { data, isLoading, error } = useWaterQuality(networkCode);
  const [filter, setFilter] = useState<Filter>("fuera");

  const rows = useMemo(() => {
    const everyone = [...(data?.data ?? [])].sort(
      (a, b) =>
        (PRIORITY[a.alert ?? ""] ?? 9) - (PRIORITY[b.alert ?? ""] ?? 9) || a.chlorine_mg - b.chlorine_mg
    );
    return filter === "fuera" ? everyone.filter((d) => d.alert) : everyone;
  }, [data, filter]);

  if (isLoading) return <ModulePanelSkeleton width={880} />;
  if (error || !data) {
    return (
      <ModulePanelMessage
        width={880}
        title="No se pudo cargar la calidad del agua"
        message={error ? describeApiError(error) : "No hay una red seleccionada."}
      />
    );
  }
  if (data.total === 0) {
    return (
      <ModulePanelMessage
        width={880}
        title="Sin resultados de calidad todavía"
        message="La simulación de cloro residual y edad del agua aún no ha corrido para esta red. Se ejecuta de forma periódica."
      />
    );
  }

  const { band, summary } = data;
  // Without configured limits no band is drawn: a regulatory value is not assumed
  const { chlorine_min: minChlorine, chlorine_max: maxChlorine, max_age_h: maxAge } = band;
  const chlorines = data.data.map((d) => d.chlorine_mg);
  const ages = data.data.map((d) => d.age_h);
  const worstChlorine = Math.min(...chlorines);
  const worstAge = Math.max(...ages);
  const outside = data.data.filter((d) => d.alert).length;

  return (
    <ModulePanel title={`Calidad y edad del agua · ${networkName}`} width={880}>
      <div className="flex flex-col gap-4 text-fg">
        <p className="rounded-md border border-line-strong px-3 py-2 text-[13px] text-fg-muted">
          Resultados de la simulación de calidad del modelo (dosis en las fuentes y decaimiento en tuberías), no muestras
          de laboratorio. Hora evaluada: {fmtFullDateTime(data.data[0].timestamp)}.
        </p>

        <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
          <section aria-label="Cloro residual mínimo" className="rounded-lg bg-surface-base px-4 pb-1">
            <RangeIndicator
              label="Cloro residual mínimo"
              display={fmtNum(worstChlorine, 2)}
              unit="mg/L"
              value={worstChlorine}
              min={0}
              max={Math.ceil(Math.max(maxChlorine != null ? maxChlorine + 0.5 : 1, Math.max(...chlorines)))}
              bandFrom={minChlorine}
              bandTo={maxChlorine}
              observed={{ from: worstChlorine, to: Math.max(...chlorines) }}
              outOfBand="alarm"
              outLabel={minChlorine != null && worstChlorine < minChlorine ? "bajo" : "alto"}
              caption={
                minChlorine != null && maxChlorine != null
                  ? `banda ${fmtNum(minChlorine)}–${fmtNum(maxChlorine)} mg/L`
                  : "Sin límites configurados"
              }
            />
          </section>
          <section aria-label="Edad máxima del agua" className="rounded-lg bg-surface-base px-4 pb-1">
            <RangeIndicator
              label="Edad máxima del agua"
              display={fmtNum(worstAge)}
              unit="h"
              value={worstAge}
              min={0}
              max={Math.ceil(Math.max(maxAge != null ? maxAge * 1.25 : 1, worstAge))}
              bandFrom={0}
              bandTo={maxAge}
              outOfBand="warning"
              outLabel="estancada"
              caption={maxAge != null ? `normal hasta ${fmtInt(maxAge)} h` : "Sin límite configurado"}
            />
          </section>
          <section aria-label="Nudos fuera de banda" className="flex flex-col justify-center rounded-lg bg-surface-base px-4 py-3">
            <span>Nudos fuera de banda</span>
            <span className={`metric-value text-[32px] font-bold ${outside > 0 ? "text-status-alarm" : "text-fg"}`}>
              {outside > 0 && <span aria-hidden>■ </span>}
              {fmtInt(outside)}
              <span className="ml-1 text-[15px] font-normal text-fg-muted">de {fmtInt(data.total)}</span>
            </span>
            <span className="text-[13px] text-fg-muted">{fmtNum(summary.compliancePercentage)} % dentro de la banda de cloro</span>
          </section>
        </div>

        <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
          <section aria-label="Distribución del cloro residual" className="rounded-lg bg-surface-base px-4 py-3">
            <h3 className="mb-2 font-bold">Cloro residual por nudo</h3>
            <Histogram
              values={chlorines}
              step={minChlorine != null && maxChlorine != null && maxChlorine - minChlorine <= 1 ? 0.05 : 0.1}
              band={{ min: minChlorine, max: maxChlorine }}
              unit="mg/L"
              decimals={2}
              tag={`Distribución del cloro residual en ${fmtInt(data.total)} nudos, entre ${fmtNum(worstChlorine, 2)} y ${fmtNum(Math.max(...chlorines), 2)} mg/L`}
            />
          </section>
          <section aria-label="Distribución de la edad del agua" className="rounded-lg bg-surface-base px-4 py-3">
            <h3 className="mb-2 font-bold">Edad del agua por nudo</h3>
            <Histogram
              values={ages}
              step={Math.max(1, Math.ceil(worstAge / 24))}
              band={{ min: null, max: maxAge }}
              unit="h"
              decimals={0}
              tag={`Distribución de la edad del agua en ${fmtInt(data.total)} nudos, hasta ${fmtNum(worstAge)} horas`}
            />
          </section>
        </div>

        <section aria-label="Nudos" className="rounded-lg bg-surface-base px-4 py-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h3 className="font-bold">Nudos</h3>
            <div role="group" aria-label="Filtro de nudos" className="flex gap-1">
              {(
                [
                  ["fuera", `Fuera de banda (${fmtInt(outside)})`],
                  ["todos", `Todos (${fmtInt(data.total)})`],
                ] as const
              ).map(([value, text]) => (
                <button
                  key={value}
                  type="button"
                  aria-pressed={filter === value}
                  onClick={() => setFilter(value)}
                  className={`h-11 rounded-md px-3 transition-colors ${
                    filter === value ? "bg-surface-raised font-bold text-fg" : "text-fg-muted hover:bg-surface-raised"
                  }`}
                >
                  {text}
                </button>
              ))}
            </div>
          </div>
          {rows.length === 0 ? (
            <p className="py-3 text-fg-muted">Todos los nudos están dentro de la banda de cloro y de edad.</p>
          ) : (
            <div className="mt-2 max-h-[320px] overflow-auto" tabIndex={0} role="region" aria-label="Tabla de nudos">
              <table className="metric-value w-full border-collapse text-right">
                <thead className="sticky top-0 bg-surface-base">
                  <tr className="text-[13px] text-fg-subtle">
                    <th scope="col" className="py-1.5 text-left font-medium">Nudo</th>
                    <th scope="col" className="py-1.5 font-medium">Cloro mg/L</th>
                    <th scope="col" className="py-1.5 font-medium">Edad h</th>
                    <th scope="col" className="py-1.5 text-left font-medium pl-4">Estado</th>
                    <th scope="col" className="py-1.5"><span className="sr-only">Acción</span></th>
                  </tr>
                </thead>
                <tbody>
                  {rows.slice(0, 300).map((d) => {
                    const m = d.alert ? REASON[d.alert] : null;
                    return (
                      <tr key={d.node} className="border-t border-line">
                        <th scope="row" className="py-1.5 text-left font-mono text-[13px] font-normal">{d.node}</th>
                        <td className={d.alert?.startsWith("cloro") && m ? `font-bold ${m.class}` : ""}>{fmtNum(d.chlorine_mg, 2)}</td>
                        <td className={d.alert === "edad_alta" && m ? `font-bold ${m.class}` : ""}>{fmtNum(d.age_h)}</td>
                        <td className={`pl-4 text-left ${m ? `font-bold ${m.class}` : "text-fg-muted"}`}>
                          {m ? (
                            <>
                              <span aria-hidden>{m.marker} </span>
                              {m.text}
                            </>
                          ) : (
                            "Normal"
                          )}
                        </td>
                        <td className="text-right">
                          {d.lon != null && d.lat != null && (
                            <button
                              type="button"
                              onClick={() => setMapFocusTarget({ center: [d.lon as number, d.lat as number], zoom: 17 })}
                              className="h-11 rounded-md px-2 font-sans font-semibold text-fg transition-colors hover:bg-surface-raised"
                              aria-label={`Ir al nudo ${d.node}`}
                            >
                              Ir al nudo
                            </button>
                          )}
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          )}
        </section>
      </div>
    </ModulePanel>
  );
}
