// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
import React from "react";
import type { OverviewData, SeriesSimulacion } from "@/hooks/useOverviewDashboard";
import Serie from "@/components/graficas/Serie";
import type { SectorBalance } from "@/hooks/useBalanceHidrico";
import { fmtHour, fmtNum } from "@/lib/format";
import RangeIndicator from "@/components/scada/RangeIndicator";

// Límite regulatorio de agua no contabilizada (SSPD).
const LIMITE_IANC_PCT = 30;
// Presión mínima considerada normal en la red (misma referencia que la leyenda del mapa).
const PRESION_NORMAL_MCA = 20;

const TENDENCIA: Record<NonNullable<OverviewData["demanda_tendencia"]>, string> = {
  up: "Tendencia al alza",
  down: "Tendencia a la baja",
  stable: "Estable",
};

/** Variables de red con su banda normal. Solo lo que sale de la banda toma color. */
/** Rótulo de origen de una serie del modelo: nunca se confunde con una medición. */
function RotuloSimulacion({ horas }: { horas: string[] }) {
  return (
    <div className="mt-1 flex justify-between text-[12px] text-fg-subtle">
      <span>{horas[0] ? fmtHour(horas[0]) : ""}</span>
      <span>simulación · últimas 24 h</span>
      <span>{horas.length ? fmtHour(horas[horas.length - 1]) : ""}</span>
    </div>
  );
}

export function NetworkVariables({ data, series }: { data: OverviewData; series?: SeriesSimulacion }) {
  const m = data.modelo_epanet;
  const { min: pMin, max: pMax } = m.rango_presion;
  const rango = pMin != null && pMax != null ? { from: pMin, to: pMax } : null;
  const conSerie = series && !series.sin_datos && series.horas.length > 1;
  return (
    <section aria-label="Variables de red" className="rounded-lg bg-surface-card px-4 pt-3 pb-4">
      <h2 className="mb-1 text-lg font-bold">Variables de red</h2>

      <RangeIndicator
        label="IANC global"
        display={data.ianc_pct == null ? "Sin datos" : `${fmtNum(data.ianc_pct, 2)} %`}
        value={data.ianc_pct}
        min={0}
        max={50}
        bandFrom={0}
        bandTo={LIMITE_IANC_PCT}
        outOfBand="alarm"
        outLabel="sobre el límite"
        caption={`banda normal hasta ${LIMITE_IANC_PCT} % (SSPD)`}
      />

      <RangeIndicator
        label="Presión media"
        display={m.presion_media_mca == null ? "Sin datos" : fmtNum(m.presion_media_mca)}
        unit={m.presion_media_mca == null ? undefined : "mca"}
        value={m.presion_media_mca}
        min={0}
        max={60}
        bandFrom={PRESION_NORMAL_MCA}
        bandTo={60}
        observed={rango ?? undefined}
        outOfBand="warning"
        outLabel="baja"
        caption={
          rango
            ? `red entre ${fmtNum(rango.from)} y ${fmtNum(rango.to)} · normal desde ${PRESION_NORMAL_MCA}`
            : `sin simulación en las últimas 24 h · normal desde ${PRESION_NORMAL_MCA}`
        }
      />
      {conSerie && (
        <div className="border-b border-surface-raised pb-2.5">
          <div className="text-[13px] text-fg-muted">Presión mínima de la red por hora</div>
          <Serie
            valores={series.presion_min_mca}
            comparacion={series.presion_media_mca}
            banda={{ min: PRESION_NORMAL_MCA, max: null }}
            fueraDeBanda={{ bajo: "warning", alto: "warning" }}
            alto={56}
            etiqueta={`Presión mínima (línea continua) y media (discontinua) por hora en la última simulación; normal desde ${PRESION_NORMAL_MCA} mca`}
          />
          <RotuloSimulacion horas={series.horas} />
        </div>
      )}

      <div className="border-b border-surface-raised py-2.5">
        <div className="flex items-baseline justify-between gap-2.5">
          <span>Demanda actual</span>
          <span className="whitespace-nowrap">
            <span className="metric-value text-[26px] font-bold">
              {data.demanda_actual_lps == null ? "Sin datos" : fmtNum(data.demanda_actual_lps)}
            </span>
            {data.demanda_actual_lps != null && <span className="ml-1 text-fg-muted">L/s</span>}
          </span>
        </div>
        <div className="mt-0.5 text-right text-[13px] text-fg-muted">
          {data.demanda_tendencia == null ? "Sin tendencia: faltan horas simuladas" : TENDENCIA[data.demanda_tendencia]}
        </div>
        {conSerie && (
          <>
            <Serie
              className="mt-1"
              valores={series.demanda_lps}
              alto={48}
              etiqueta={`Demanda total por hora en la última simulación, entre ${fmtNum(
                Math.min(...series.demanda_lps.filter((v): v is number => v != null))
              )} y ${fmtNum(Math.max(...series.demanda_lps.filter((v): v is number => v != null)))} L/s`}
            />
            <RotuloSimulacion horas={series.horas} />
          </>
        )}
      </div>

      <div className="pt-2.5">
        <div className="flex items-baseline justify-between gap-2.5">
          <span>Error del pronóstico</span>
          <span className="whitespace-nowrap">
            <span className="metric-value text-[26px] font-bold">
              {data.ia.ia_sin_datos || data.ia_precision_mape == null ? "—" : `${fmtNum(data.ia_precision_mape)} %`}
            </span>
          </span>
        </div>
        <div className="mt-0.5 text-right text-[13px] text-fg-muted">
          {data.ia.ia_sin_datos ? "Sin pronósticos evaluados todavía" : "MAPE de N-HiTS, últimos 7 días"}
        </div>
      </div>
    </section>
  );
}

/** Pérdidas por sector. Los sectores sobre el límite SSPD van primero y en rojo. */
export function SectorLosses({ sectores }: { sectores: SectorBalance[] | undefined }) {
  const ordenados = sectores ? [...sectores].sort((a, b) => b.ianc_pct - a.ianc_pct) : [];

  return (
    <section aria-label="Pérdidas por sector" className="flex-1 rounded-lg bg-surface-card px-4 py-3">
      <h2 className="mb-1 text-lg font-bold">Pérdidas por sector</h2>
      {!sectores ? (
        <div className="space-y-2 pt-2" aria-hidden>
          {[0, 1, 2, 3].map((i) => (
            <div key={i} className="esqueleto h-8 rounded" />
          ))}
        </div>
      ) : ordenados.length === 0 ? (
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
              {ordenados.map((s) => {
                const alarma = s.alerta_sspd || s.ianc_pct > LIMITE_IANC_PCT;
                return (
                  <tr key={s.id} className={`border-t border-surface-raised text-right ${alarma ? "" : "text-fg-muted"}`}>
                    <th scope="row" className={`py-2 text-left ${alarma ? "font-bold text-status-alarm" : "font-normal"}`}>
                      {alarma && <span aria-hidden>■ </span>}
                      {s.nombre.replace(/^Sector\s+/i, "")}
                    </th>
                    <td>{fmtNum(s.caudal_entrada_ls)}</td>
                    <td>{fmtNum(s.caudal_perdido_ls)}</td>
                    <td className={alarma ? "font-bold text-status-alarm" : ""}>{fmtNum(s.ianc_pct)} %</td>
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
