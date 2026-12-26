// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"use client";

import { useActiveNetworkId } from "@/hooks/useActiveNetworkId";
import React from "react";
import ModulePanel, { ModulePanelSkeleton } from "@/components/layout/ModulePanel";
import RangeIndicator from "@/components/scada/RangeIndicator";
import Series from "@/components/charts/Series";
import { useWaterBalance, type NetworkBalance } from "@/hooks/useWaterBalance";
import { useNetworkCode, useNetworks } from "@/hooks/useNetworks";
import FlowZones from "./FlowZones";
import { describeApiError } from "@/lib/api/errors";
import { fmtDayMonth, fmtFullDateTime, fmtNum } from "@/lib/format";

// Regulatory limit of non-revenue water (SSPD), the same as in the operations centre.
const NRW_LIMIT_PCT = 30;

/**
 * Composition of the inflow: authorised consumption plus loss. Neutral; the loss only takes colour
 * if the non-revenue water exceeds the limit.
 */
function BalanceBar({ record }: { record: NetworkBalance }) {
  const total = Math.max(record.inflow_ls, 1e-9);
  const consumptionPct = Math.min(100, Math.max(0, (record.billed_ls / total) * 100));
  const alarm = record.nrw_pct > NRW_LIMIT_PCT;
  return (
    <section aria-label="Composición del caudal de entrada" className="rounded-lg bg-surface-base px-4 py-3">
      <div className="flex items-baseline justify-between gap-2">
        <h3 className="font-bold">Caudal de entrada</h3>
        <span className="whitespace-nowrap">
          <span className="metric-value text-[26px] font-bold">{fmtNum(record.inflow_ls, 2)}</span>
          <span className="ml-1 text-fg-muted">L/s</span>
        </span>
      </div>
      <div className="mt-2 flex h-3 w-full overflow-hidden rounded-sm" role="img" aria-label={`Consumo ${fmtNum(consumptionPct)} %, pérdida ${fmtNum(100 - consumptionPct)} %`}>
        <div className="h-full bg-fg/80" style={{ width: `${consumptionPct}%` }} />
        <div
          className={`h-full ${alarm ? "bg-status-alarm" : "bg-[repeating-linear-gradient(135deg,var(--line-strong)_0_4px,transparent_4px_8px)]"}`}
          style={{ width: `${100 - consumptionPct}%` }}
        />
      </div>
      <dl className="mt-2 grid grid-cols-2 gap-2 text-[13px]">
        <div>
          <dt className="flex items-center gap-1.5 text-fg-muted">
            <span className="inline-block h-2.5 w-2.5 rounded-[2px] bg-fg/80" aria-hidden /> Consumo en el modelo
          </dt>
          <dd className="metric-value text-[15px] font-bold">{fmtNum(record.billed_ls, 2)} L/s</dd>
        </div>
        <div className="text-right">
          <dt className="flex items-center justify-end gap-1.5 text-fg-muted">
            <span
              className={`inline-block h-2.5 w-2.5 rounded-[2px] ${alarm ? "bg-status-alarm" : "border border-line-strong"}`}
              aria-hidden
            />{" "}
            Pérdida
          </dt>
          <dd className={`metric-value text-[15px] font-bold ${alarm ? "text-status-alarm" : ""}`}>
            {alarm && <span aria-hidden>■ </span>}
            {fmtNum(record.lost_ls, 2)} L/s
          </dd>
        </div>
      </dl>
    </section>
  );
}

/**
 * Water balance (F24b): non-revenue water with its normal band, composition of the inflow, trend
 * and losses per stretch. Today the non-revenue water is estimated from the simulation (no bulk
 * metering or billing is connected) and it is labelled so.
 */
export default function BalanceDashboard() {
  const activeNetworkId = useActiveNetworkId();
  const networkCode = useNetworkCode(activeNetworkId);
  const { data: networks } = useNetworks();
  const networkName = networks?.find((r) => r.code === networkCode)?.name ?? networkCode ?? "";
  const { data: balance, isLoading, error } = useWaterBalance(networkCode);

  if (isLoading) return <ModulePanelSkeleton width={880} />;

  const last = balance?.lastRecord;
  const history = [...(balance?.history ?? [])].reverse();

  return (
    <ModulePanel title={`Balance hídrico · ${networkName}`} width={880}>
      <div className="flex flex-col gap-4 text-fg">
        {!last ? (
          <p role="status" className="rounded-md border border-line-strong px-3 py-2 text-[13px] text-fg-muted">
            {error
              ? `No se pudo cargar el balance de toda la red. ${describeApiError(error)}`
              : "Sin balance de toda la red todavía: se calcula después de cada simulación."}
          </p>
        ) : (
          <>
            <p className="rounded-md border border-line-strong px-3 py-2 text-[13px] text-fg-muted">
              El balance de toda la red es una estimación desde la simulación, no de medidores ni facturación. Último
              cálculo: {fmtFullDateTime(last.timestamp)}.
            </p>

            <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
              <section aria-label="IANC global" className="rounded-lg bg-surface-base px-4 pb-1">
                <RangeIndicator
                  label="IANC global"
                  display={`${fmtNum(last.nrw_pct, 2)} %`}
                  value={last.nrw_pct}
                  min={0}
                  max={Math.max(50, Math.ceil(last.nrw_pct / 10) * 10)}
                  bandFrom={0}
                  bandTo={NRW_LIMIT_PCT}
                  outOfBand="alarm"
                  outLabel="sobre el límite"
                  caption={`banda normal hasta ${NRW_LIMIT_PCT} % (SSPD)`}
                />
              </section>
              <BalanceBar record={last} />
            </div>

            <section aria-label="Tendencia del IANC" className="rounded-lg bg-surface-base px-4 py-3">
              <div className="flex items-baseline justify-between gap-2">
                <h3 className="font-bold">Tendencia del IANC</h3>
                <span className="text-[13px] text-fg-muted">últimos {history.length} cálculos</span>
              </div>
              {history.length < 2 ? (
                <p className="py-3 text-fg-muted">
                  Hay un solo cálculo. La tendencia aparece desde el segundo, tras la próxima simulación.
                </p>
              ) : (
                <Series
                  className="mt-2"
                  values={history.map((h) => h.nrw_pct)}
                  band={{ min: null, max: NRW_LIMIT_PCT }}
                  outOfBand={{ low: "alarm", high: "alarm" }}
                  reference={{ value: NRW_LIMIT_PCT, label: `Límite SSPD ${NRW_LIMIT_PCT} %` }}
                  domain={[0, Math.max(50, ...history.map((h) => h.nrw_pct + 5))]}
                  height={170}
                  axes={{ labelsX: history.map((h) => fmtDayMonth(h.timestamp)), unit: "%" }}
                  tag={`IANC de los últimos ${history.length} cálculos, entre ${fmtNum(
                    Math.min(...history.map((h) => h.nrw_pct))
                  )} y ${fmtNum(Math.max(...history.map((h) => h.nrw_pct)))} %`}
                />
              )}
            </section>

          </>
        )}

        <FlowZones networkId={activeNetworkId} />
      </div>
    </ModulePanel>
  );
}
