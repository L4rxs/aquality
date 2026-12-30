// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
import React from "react";
import type { OverviewData, SimulationSeries } from "@/hooks/useOverviewDashboard";
import Series from "@/components/charts/Series";
import type { SectorBalance } from "@/hooks/useWaterBalance";
import { fmtHour, fmtNum } from "@/lib/format";
import RangeIndicator from "@/components/scada/RangeIndicator";

// Minimum pressure considered normal in the network (same reference as the map legend).
const NORMAL_PRESSURE_MWC = 20;

const TREND: Record<NonNullable<OverviewData["demand_trend"]>, string> = {
  up: "Tendencia al alza",
  down: "Tendencia a la baja",
  stable: "Estable",
};

/** Network variables with their normal band. Only what leaves the band takes colour. */
/** Origin label of a series of the model: it is never confused with a measurement. */
function SimulationLabel({ hours }: { hours: string[] }) {
  return (
    <div className="mt-1 flex justify-between text-[12px] text-fg-subtle">
      <span>{hours[0] ? fmtHour(hours[0]) : ""}</span>
      <span>simulación · últimas 24 h</span>
      <span>{hours.length ? fmtHour(hours[hours.length - 1]) : ""}</span>
    </div>
  );
}

export function NetworkVariables({ data, series }: { data: OverviewData; series?: SimulationSeries }) {
  const m = data.epanet_model;
  const { min: pMin, max: pMax } = m.pressure_range;
  const range = pMin != null && pMax != null ? { from: pMin, to: pMax } : null;
  const withSeries = series && !series.no_data && series.hours.length > 1;
  const nrwLimit = data.nrw_limit_pct;
  return (
    <section aria-label="Variables de red" className="rounded-lg bg-surface-card px-4 pt-3 pb-4">
      <h2 className="mb-1 text-lg font-bold">Variables de red</h2>

      {nrwLimit != null ? (
        <RangeIndicator
          label="IANC global"
          display={data.nrw_pct == null ? "Sin datos" : `${fmtNum(data.nrw_pct, 2)} %`}
          value={data.nrw_pct}
          min={0}
          max={Math.max(50, Math.ceil(nrwLimit / 10) * 10 + 10)}
          bandFrom={0}
          bandTo={nrwLimit}
          outOfBand="alarm"
          outLabel="sobre umbral técnico"
          caption={`umbral técnico hasta ${fmtNum(nrwLimit, 0)} %`}
        />
      ) : (
        <div className="border-b border-surface-raised py-2.5">
          <div className="flex items-baseline justify-between gap-2.5">
            <span>IANC global</span>
            <span className="metric-value text-[26px] font-bold">
              {data.nrw_pct == null ? "Sin datos" : `${fmtNum(data.nrw_pct, 2)} %`}
            </span>
          </div>
          <div className="mt-0.5 text-right text-[13px] text-fg-muted">Sin umbral técnico configurado</div>
        </div>
      )}
      <p className="mt-1.5 mb-2 text-xs text-fg-muted">
        {data.nrw_pct == null
          ? "El modelo no puede medir pérdidas: el IANC necesita macromedición y facturación."
          : "Medido con macromedición y facturación."}
      </p>

      <RangeIndicator
        label="Presión media"
        display={m.mean_pressure_mwc == null ? "Sin datos" : fmtNum(m.mean_pressure_mwc)}
        unit={m.mean_pressure_mwc == null ? undefined : "mca"}
        value={m.mean_pressure_mwc}
        min={0}
        max={60}
        bandFrom={NORMAL_PRESSURE_MWC}
        bandTo={60}
        observed={range ?? undefined}
        outOfBand="warning"
        outLabel="baja"
        caption={
          range
            ? `red entre ${fmtNum(range.from)} y ${fmtNum(range.to)} · normal desde ${NORMAL_PRESSURE_MWC}`
            : `sin simulación en las últimas 24 h · normal desde ${NORMAL_PRESSURE_MWC}`
        }
      />
      {withSeries && (
        <div className="border-b border-surface-raised pb-2.5">
          <div className="text-[13px] text-fg-muted">Presión mínima de la red por hora</div>
          <Series
            values={series.min_pressure_mwc}
            comparison={series.mean_pressure_mwc}
            band={{ min: NORMAL_PRESSURE_MWC, max: null }}
            outOfBand={{ low: "warning", high: "warning" }}
            height={56}
            tag={`Presión mínima (línea continua) y media (discontinua) por hora en la última simulación; normal desde ${NORMAL_PRESSURE_MWC} mca`}
          />
          <SimulationLabel hours={series.hours} />
        </div>
      )}

      <div className="border-b border-surface-raised py-2.5">
        <div className="flex items-baseline justify-between gap-2.5">
          <span>Demanda actual</span>
          <span className="whitespace-nowrap">
            <span className="metric-value text-[26px] font-bold">
              {data.current_demand_lps == null ? "Sin datos" : fmtNum(data.current_demand_lps)}
            </span>
            {data.current_demand_lps != null && <span className="ml-1 text-fg-muted">L/s</span>}
          </span>
        </div>
        <div className="mt-0.5 text-right text-[13px] text-fg-muted">
          {data.demand_trend == null ? "Sin tendencia: faltan horas simuladas" : TREND[data.demand_trend]}
        </div>
        {withSeries && (
          <>
            <Series
              className="mt-1"
              values={series.demand_lps}
              height={48}
              tag={`Demanda total por hora en la última simulación, entre ${fmtNum(
                Math.min(...series.demand_lps.filter((v): v is number => v != null))
              )} y ${fmtNum(Math.max(...series.demand_lps.filter((v): v is number => v != null)))} L/s`}
            />
            <SimulationLabel hours={series.hours} />
          </>
        )}
      </div>

      <div className="pt-2.5">
        <div className="flex items-baseline justify-between gap-2.5">
          <span>Error del pronóstico</span>
          <span className="whitespace-nowrap">
            <span className="metric-value text-[26px] font-bold">
              {data.ai.ai_without_data || data.ai_mape == null ? "—" : `${fmtNum(data.ai_mape)} %`}
            </span>
          </span>
        </div>
        <div className="mt-0.5 text-right text-[13px] text-fg-muted">
          {data.ai.ai_without_data ? "Sin pronósticos evaluados todavía" : "Error medio (WAPE) en la validación"}
        </div>
      </div>
    </section>
  );
}

/** Losses per sector. Sectors flagged by the backend technical threshold go first. */
export function SectorLosses({
  sectors,
  nrwLimitPct,
}: {
  sectors: SectorBalance[] | undefined;
  nrwLimitPct?: number | null;
}) {
  const sorted = sectors ? [...sectors].sort((a, b) => b.nrw_pct - a.nrw_pct) : [];

  return (
    <section aria-label="Pérdidas por sector" className="flex-1 rounded-lg bg-surface-card px-4 py-3">
      <h2 className="mb-1 text-lg font-bold">Pérdidas por sector</h2>
      {!sectors ? (
        <div className="space-y-2 pt-2" aria-hidden>
          {[0, 1, 2, 3].map((i) => (
            <div key={i} className="esqueleto h-8 rounded" />
          ))}
        </div>
      ) : sorted.length === 0 ? (
        <p className="py-4 text-fg-muted">
          Aún no hay balance por sector. Se calcula cuando la red tiene sectores hidráulicos y mediciones de entrada.
        </p>
      ) : (
        <div className="overflow-x-auto">
          <table className="metric-value w-full min-w-[340px] border-collapse">
            <thead>
              <tr className="text-right text-[13px] text-fg-subtle">
                <th scope="col" className="py-1.5 text-left font-medium">Sector</th>
                <th scope="col" className="py-1.5 font-medium">Entrada L/s</th>
                <th scope="col" className="py-1.5 font-medium">Pérdida L/s</th>
                <th scope="col" className="py-1.5 font-medium">IANC</th>
              </tr>
            </thead>
            <tbody>
              {sorted.map((s) => {
                const alarm = s.technical_alert || (nrwLimitPct != null && s.nrw_pct > nrwLimitPct);
                return (
                  <tr key={s.id} className={`border-t border-surface-raised text-right ${alarm ? "" : "text-fg-muted"}`}>
                    <th scope="row" className={`py-2 text-left ${alarm ? "font-bold text-status-alarm" : "font-normal"}`}>
                      {alarm && <span aria-hidden>■ </span>}
                      {s.name.replace(/^Sector\s+/i, "")}
                    </th>
                    <td>{fmtNum(s.inflow_ls)}</td>
                    <td>{fmtNum(s.lost_flow_ls)}</td>
                    <td className={alarm ? "font-bold text-status-alarm" : ""}>{fmtNum(s.nrw_pct)} %</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}
