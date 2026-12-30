// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"use client";

import { useActiveNetworkId } from "@/hooks/useActiveNetworkId";
import React from "react";
import ModulePanel, { ModulePanelSkeleton } from "@/components/layout/ModulePanel";
import RangeIndicator from "@/components/scada/RangeIndicator";
import Series from "@/components/charts/Series";
import { useWaterBalance, type NetworkBalance } from "@/hooks/useWaterBalance";
import { useNetworkCode, useNetworks } from "@/hooks/useNetworks";
import IpufBalancePanel from "@/features/analytics/IpufBalancePanel";
import FlowZones from "./FlowZones";
import { asApiError, describeApiError } from "@/lib/api/errors";
import { NO_DATA, fmtDayMonth, fmtFullDateTime, fmtNum } from "@/lib/format";

/**
 * Composition of the inflow: authorised consumption plus loss. Neutral; the loss only takes colour
 * if the backend flags it against the operational threshold rule. Without a measured loss there is no bar.
 */
function BalanceBar({ record, nrwLimitPct }: { record: NetworkBalance; nrwLimitPct: number | null }) {
  const total = Math.max(record.inflow_ls, 1e-9);
  const consumptionPct = Math.min(100, Math.max(0, (record.billed_ls / total) * 100));
  const alarm = record.technical_alert || (nrwLimitPct != null && record.nrw_pct != null && record.nrw_pct > nrwLimitPct);
  return (
    <section aria-label="Composición del caudal de entrada" className="rounded-lg bg-surface-base px-4 py-3">
      <div className="flex items-baseline justify-between gap-2">
        <h3 className="font-bold">Caudal de entrada</h3>
        <span className="whitespace-nowrap">
          <span className="metric-value text-[26px] font-bold">{fmtNum(record.inflow_ls, 2)}</span>
          <span className="ml-1 text-fg-muted">L/s</span>
        </span>
      </div>
      {record.lost_ls != null && (
      <div className="mt-2 flex h-3 w-full overflow-hidden rounded-sm" role="img" aria-label={`Consumo ${fmtNum(consumptionPct)} %, pérdida ${fmtNum(100 - consumptionPct)} %`}>
        <div className="h-full bg-fg/80" style={{ width: `${consumptionPct}%` }} />
        <div
          className={`h-full ${alarm ? "bg-status-alarm" : "bg-[repeating-linear-gradient(135deg,var(--line-strong)_0_4px,transparent_4px_8px)]"}`}
          style={{ width: `${100 - consumptionPct}%` }}
        />
      </div>
      )}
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
            {record.lost_ls == null ? NO_DATA : `${fmtNum(record.lost_ls, 2)} L/s`}
          </dd>
        </div>
      </dl>
      <p className="mt-2 text-xs text-fg-muted">
        Demanda mínima simulada:{" "}
        <span className="tabular-nums font-semibold text-fg">
          {record.simulated_min_demand_lps == null ? NO_DATA : `${fmtNum(record.simulated_min_demand_lps, 2)} L/s`}
        </span>{" "}
        (no es caudal nocturno medido por sensores).
      </p>
    </section>
  );
}

/**
 * Water balance: flows of the model, measured NRW (threshold from audit_rules), aggregate IPUF
 * balances (formula pending official confirmation), and flow losses per stretch.
 */
export default function BalanceDashboard() {
  const activeNetworkId = useActiveNetworkId();
  const networkCode = useNetworkCode(activeNetworkId);
  const { data: networks } = useNetworks();
  const networkName = networks?.find((r) => r.code === networkCode)?.name ?? networkCode ?? "";
  const { data: balance, isLoading, error } = useWaterBalance(networkCode);

  if (isLoading) return <ModulePanelSkeleton width={880} />;

  const last = balance?.lastRecord;
  const nrwLimit = balance?.nrw_limit_pct ?? null;
  // Only measured values: the balances of the model come without NRW
  const history = [...(balance?.history ?? [])]
    .reverse()
    .flatMap((h) => (h.nrw_pct == null ? [] : [{ timestamp: h.timestamp, nrw_pct: h.nrw_pct }]));
  const forbidden = asApiError(error).response?.status === 403;

  return (
    <ModulePanel title={`Balance hídrico · ${networkName}`} width={880}>
      <div className="flex flex-col gap-4 text-fg">
        {!last ? (
          <p role="status" className="rounded-md border border-line-strong px-3 py-2 text-[13px] text-fg-muted">
            {forbidden
              ? "No tienes permiso para consultar el balance hídrico global. Solo administración, gerencia e ingeniería pueden verlo."
              : error
              ? `No se pudo cargar el balance de toda la red. ${describeApiError(error)}`
              : "Sin balance de toda la red todavía: se calcula después de cada simulación."}
          </p>
        ) : (
          <>
            <p className="rounded-md border border-line-strong px-3 py-2 text-[13px] text-fg-muted">
              {last.nrw_pct == null
                ? "Caudales del modelo (simulados). El modelo no puede medir pérdidas: todo lo que entra a la red simulada sale en los nudos. El IANC necesita macromedición y facturación."
                : "IANC medido con macromedición y facturación."}{" "}
              Último cálculo: {fmtFullDateTime(last.timestamp)}.
            </p>

            <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
              <section aria-label="IANC global" className="rounded-lg bg-surface-base px-4 pb-1">
                {last.nrw_pct == null ? (
                  <div className="py-3">
                    <div className="text-[13px] text-fg-muted">IANC global</div>
                    <div className="metric-value text-[26px] font-bold">{NO_DATA}</div>
                    <p className="text-xs text-fg-muted">Falta macromedición y facturación del mismo periodo.</p>
                  </div>
                ) : nrwLimit != null ? (
                  <RangeIndicator
                    label="IANC global"
                    display={`${fmtNum(last.nrw_pct, 2)} %`}
                    value={last.nrw_pct}
                    min={0}
                    max={Math.max(50, Math.ceil(Math.max(last.nrw_pct, nrwLimit) / 10) * 10)}
                    bandFrom={0}
                    bandTo={nrwLimit}
                    outOfBand="alarm"
                    outLabel="sobre umbral técnico"
                    caption={`umbral técnico hasta ${fmtNum(nrwLimit, 0)} %`}
                  />
                ) : (
                  <div className="py-3">
                    <div className="text-[13px] text-fg-muted">IANC global</div>
                    <div className="metric-value text-[26px] font-bold">{fmtNum(last.nrw_pct, 2)} %</div>
                    <p className="text-xs text-fg-muted">Sin umbral técnico configurado en las reglas.</p>
                  </div>
                )}
              </section>
              <BalanceBar record={last} nrwLimitPct={nrwLimit} />
            </div>

            {history.length > 0 && (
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
                  band={nrwLimit != null ? { min: null, max: nrwLimit } : undefined}
                  outOfBand={{ low: "alarm", high: "alarm" }}
                  reference={nrwLimit != null ? { value: nrwLimit, label: `Umbral técnico ${fmtNum(nrwLimit, 0)} %` } : undefined}
                  domain={[0, Math.max(50, ...history.map((h) => h.nrw_pct + 5))]}
                  height={170}
                  axes={{ labelsX: history.map((h) => fmtDayMonth(h.timestamp)), unit: "%" }}
                  tag={`IANC de los últimos ${history.length} cálculos, entre ${fmtNum(
                    Math.min(...history.map((h) => h.nrw_pct))
                  )} y ${fmtNum(Math.max(...history.map((h) => h.nrw_pct)))} %`}
                />
              )}
            </section>
            )}
          </>
        )}

        <IpufBalancePanel key={activeNetworkId ?? "none"} networkId={activeNetworkId} />

        <FlowZones networkId={activeNetworkId} />
      </div>
    </ModulePanel>
  );
}
