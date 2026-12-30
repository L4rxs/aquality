// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"use client";

import React, { useState } from "react";
import ModulePanel from "@/components/layout/ModulePanel";
import { useForecast } from "@/hooks/useForecast";
import { classifyAnalyticsError } from "@/hooks/useAnalytics";
import { NO_DATA, fmtNum } from "@/lib/format";
import NodeSelector from "./NodeSelector";
import ForecastChart from "./ForecastChart";
import MetricTile from "@/components/scada/MetricTile";
import { Brain, ShieldAlert } from "lucide-react";
import { BusyInline } from "@/components/status/Busy";

// ForecastPanel — Flow forecast on measured telemetry (E1a / E1c2)
export default function ForecastPanel() {
  // The selector chooses the first real node of the network on load
  const [selectedNodeId, setSelectedNodeId] = useState<string>("");
  const { data, isLoading, isError, error } = useForecast(selectedNodeId);
  const noTelemetry = !!data && data.without_telemetry;
  const noModel = !!data && !data.model_trained && !noTelemetry;
  const errInfo = isError ? classifyAnalyticsError(error) : null;
  const fmt = (v: number | null | undefined, unit = "") =>
    v == null ? NO_DATA : `${fmtNum(v, 2)}${unit}`;

  const handleNodeChange = (nodeId: string) => {
    setSelectedNodeId(nodeId);
  };

  const wapeText = data?.validation_wape_pct == null ? NO_DATA : `${fmtNum(data.validation_wape_pct, 1)} %`;
  const smapeText = data?.validation_smape_pct == null ? NO_DATA : `${fmtNum(data.validation_smape_pct, 1)} %`;
  const wapeSmapeValue =
    isLoading
      ? "..."
      : data?.validation_wape_pct == null && data?.validation_smape_pct == null
      ? NO_DATA
      : `${wapeText} / ${smapeText}`;

  return (
    <ModulePanel
      title="Pronóstico de caudal"
      width={1020}
      height={620}
      initialPosition={{ x: 50, y: 65 }}
      className="border-fg/10"
    >
      <div className="flex flex-col gap-4 h-full">
        {/* Panel header: NodeSelector + model information */}
        <div className="flex flex-col sm:flex-row justify-between items-start sm:items-center gap-3 border-b border-fg/5 pb-3.5 select-none">
          <div className="flex flex-col gap-1.5">
            <span className="text-xs font-bold text-fg-muted block">
              Punto de Inspección Predictivo
            </span>
            <NodeSelector
              selectedNodeId={selectedNodeId}
              onNodeChange={handleNodeChange}
            />
          </div>

          <div className="flex items-center gap-2.5 bg-surface-base border border-line p-2 rounded-lg text-right">
            <Brain className="h-4.5 w-4.5 text-fg-muted" />
            <div className="flex flex-col">
              <span className="text-xs font-bold text-fg-muted">Modelo del pronóstico</span>
              <span className="text-xs text-fg tabular-nums font-bold">
                {noTelemetry
                  ? "Sin datos de sensores"
                  : data?.modelVersion ?? (noModel ? "Sin pronóstico vigente" : NO_DATA)}
              </span>
            </div>
          </div>
        </div>

        {data && !data.analytics_enabled && (
          <p role="status" className="rounded-md border border-line-strong px-3 py-2 text-xs text-fg-muted">
            El cálculo automático del pronóstico está apagado en esta instalación.
          </p>
        )}

        {!isLoading && !isError && data?.beats_baseline === false && (
          <div
            data-testid="forecast-baseline-notice"
            role="status"
            className="rounded-md border border-status-warning/50 bg-status-warning/5 px-3 py-2 text-xs text-fg"
          >
            <span className="font-bold text-status-warning" aria-hidden>▲ </span>
            {data.message ?? "El pronóstico no supera repetir la semana anterior."}
            {data.baseline_mae != null && data.validation_mae != null && (
              <span className="text-fg-muted tabular-nums">
                {" "}
                (MAE modelo: {fmtNum(data.validation_mae, 2)} L/s vs referencia: {fmtNum(data.baseline_mae, 2)} L/s)
              </span>
            )}
          </div>
        )}

        {/* Central block: chart canvas */}
        <div className="flex-1 min-h-[220px] bg-surface-base/20 border border-fg/5 rounded-lg p-3 overflow-hidden relative">
          {isLoading && (
            <div className="absolute inset-0 flex flex-col justify-center items-center gap-3 bg-surface-base/40 z-10">
              <BusyInline className="w-10 text-fg-muted" />
              <span className="text-xs text-fg-muted tabular-nums">
                Consultando el pronóstico de 24 horas...
              </span>
            </div>
          )}

          {isError && errInfo?.kind === "forbidden" && (
            <div className="absolute inset-0 flex flex-col justify-center items-center gap-2 bg-surface-base/80 z-10 px-6 text-center" role="status">
              <span className="text-xs text-fg font-bold">Sin permiso para consultar el pronóstico</span>
              <p className="text-xs text-fg-muted max-w-sm">{errInfo.message}</p>
            </div>
          )}

          {isError && errInfo?.kind !== "forbidden" && (
            <div className="absolute inset-0 flex flex-col justify-center items-center gap-2.5 bg-status-alarm/5 z-10 px-6 text-center" role="alert">
              <ShieldAlert className="h-8 w-8 text-status-alarm" />
              <span className="text-xs text-fg font-bold">■ No se pudo consultar el pronóstico</span>
              <p className="text-xs text-fg-muted text-center max-w-sm">
                {errInfo?.message ?? "Error al consultar el pronóstico."}
              </p>
            </div>
          )}

          {!isLoading && !isError && noTelemetry && (
            <div
              data-testid="ia-sin-sensores"
              role="status"
              className={
                data && data.history.length > 0
                  ? "absolute top-2 left-1/2 -translate-x-1/2 z-10 flex flex-col items-center gap-0.5 rounded-md border border-line-strong bg-surface-card/95 px-3 py-1.5 text-center"
                  : "absolute inset-0 flex flex-col justify-center items-center gap-2 z-10 px-6 text-center"
              }
            >
              <span className="text-xs text-fg font-bold">
                {data?.message ?? "Sin datos de sensores: el pronóstico requiere telemetría real"}
              </span>
              <p className="text-xs text-fg-muted max-w-md">
                El pronóstico solo usa caudal medido por sensores, nunca resultados de la simulación.
                {data && data.history.length > 0 ? " La curva es la demanda simulada por el modelo, solo como referencia." : ""}
              </p>
            </div>
          )}

          {!isLoading && !isError && noModel && (
            <div
              className={
                data && data.history.length > 0
                  ? "absolute top-2 left-1/2 -translate-x-1/2 z-10 flex flex-col items-center gap-0.5 rounded-md border border-status-warning/30 bg-surface-card/95 px-3 py-1.5 text-center"
                  : "absolute inset-0 flex flex-col justify-center items-center gap-2 z-10 px-6 text-center"
              }
              role="status"
            >
              <span className="text-xs text-fg font-bold">Sin datos reales disponibles aún</span>
              <p className="text-xs text-fg-muted max-w-md">
                {data?.message ?? "No hay un pronóstico vigente para este nodo."}
                {data && data.history.length > 0
                  ? " Se muestra solo la demanda simulada de las últimas horas."
                  : ""}
              </p>
            </div>
          )}

          {!isLoading && !isError && data && (data.history.length > 0 || data.prediction.length > 0) && (
            <ForecastChart
              history={data.history}
              prediction={data.prediction}
              nodeId={selectedNodeId}
            />
          )}
        </div>

        {/* Bottom block: real validation metrics from E1a */}
        <div className="grid grid-cols-1 sm:grid-cols-3 gap-4 select-none">
          <MetricTile
            title="Error Absoluto Medio (MAE)"
            value={isLoading ? "..." : fmt(data?.validation_mae)}
            unit={data?.validation_mae != null ? "L/s" : ""}
            deltaType="negative"
            iconName="Activity"
            className="w-full"
          />

          <MetricTile
            title="Error WAPE / sMAPE"
            value={wapeSmapeValue}
            unit=""
            deltaType="negative"
            iconName="Cpu"
            className="w-full"
          />

          <MetricTile
            title="Error relativo (MASE)"
            value={isLoading ? "..." : fmt(data?.validation_mase)}
            unit=""
            deltaType="negative"
            iconName="Brain"
            className="w-full"
          />
        </div>

        <p className="text-xs text-fg-muted tabular-nums">
          Referencia ({data?.baselineModel ?? "repetir la semana anterior"}): MAE{" "}
          {fmt(data?.baseline_mae, " L/s")} · Ventanas de validación:{" "}
          {data?.validation_windows != null ? data.validation_windows : NO_DATA} · MASE menor a 1 indica mejora frente a la referencia.
        </p>
      </div>
    </ModulePanel>
  );
}
