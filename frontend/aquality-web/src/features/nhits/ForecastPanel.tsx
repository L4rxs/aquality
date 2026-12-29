// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"use client";

import React, { useState } from "react";
import ModulePanel from "@/components/layout/ModulePanel";
import { useForecast } from "@/hooks/useForecast";
import { describeApiError } from "@/lib/api/errors";
import { fmtNum } from "@/lib/format";
import NodeSelector from "./NodeSelector";
import ForecastChart from "./ForecastChart";
import MetricTile from "@/components/scada/MetricTile";
// eslint-disable-next-line @typescript-eslint/no-unused-vars
import { Activity, Brain, ShieldAlert, Cpu } from "lucide-react";
import { BusyInline } from "@/components/status/Busy";

// ForecastPanel — Phase 5 (R13, R23)
export default function ForecastPanel() {
  // The selector chooses the first real node of the network on load
  const [selectedNodeId, setSelectedNodeId] = useState<string>("");
  const { data, isLoading, isError, error } = useForecast(selectedNodeId);
  // F5: without flow telemetry there is no forecast
  const noTelemetry = !!data && data.without_telemetry;
  const noModel = !!data && !data.model_trained && !noTelemetry;
  const fmt = (v: number | null | undefined, unit = "") =>
    v == null ? "—" : `${fmtNum(v, 2)}${unit}`;

  // Handle the change of node
  const handleNodeChange = (nodeId: string) => {
    setSelectedNodeId(nodeId);
  };


  return (
    <ModulePanel
      title="Pronóstico de demanda"
      width={1020}
      height={580}
      initialPosition={{ x: 50, y: 70 }}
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

          {/* Model of the forecast */}
          <div className="flex items-center gap-2.5 bg-status-info/5 border border-status-info/15 p-2 rounded-lg text-right">
            <Brain className="h-4.5 w-4.5 text-fg-muted" />
            <div className="flex flex-col">
              <span className="text-xs font-bold text-fg-muted">Modelo del pronóstico</span>
              <span className="text-xs text-fg tabular-nums font-bold">
                {noTelemetry ? "Sin datos de sensores" : data?.modelVersion ?? (noModel ? "Sin pronóstico vigente" : "—")}
              </span>
            </div>
          </div>
        </div>

        {/* Central block: chart canvas */}
        <div className="flex-1 min-h-[220px] bg-surface-base/20 border border-fg/5 rounded-lg p-3 overflow-hidden relative">
          {isLoading && (
            <div className="absolute inset-0 flex flex-col justify-center items-center gap-3 bg-surface-base/40 z-10">
              <BusyInline className=" w-10 text-fg-muted" />
              <span className="text-xs text-fg-muted tabular-nums">
                Consultando el pronóstico de 24 horas...
              </span>
            </div>
          )}

          {isError && (
            <div className="absolute inset-0 flex flex-col justify-center items-center gap-2.5 bg-status-alarm/5 z-10">
              <ShieldAlert className="h-8 w-8 text-status-alarm" />
              <span className="text-xs text-fg font-bold">No se pudo consultar el pronóstico</span>
              <p className="text-xs text-fg-muted text-center max-w-sm">
                {describeApiError(error)}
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
              <span className="text-xs text-fg font-bold">{data?.message ?? "Sin datos de sensores: el pronóstico requiere telemetría real"}</span>
              <p className="text-xs text-fg-muted max-w-md">
                El pronóstico solo usa caudal medido por sensores, nunca resultados de la simulación.
                {data && data.history.length > 0 ? " La curva es la demanda simulada por el modelo, solo como referencia." : ""}
              </p>
            </div>
          )}

          {/* Canvas chart */}
          {!isLoading && !isError && noModel && (
            <div
              className={
                data && data.history.length > 0
                  // With history: notice as a top strip, without covering the curve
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

          {!isLoading && !isError && data?.beats_baseline === false && (
            <div
              data-testid="forecast-baseline-notice"
              role="status"
              className="absolute top-2 left-1/2 -translate-x-1/2 z-10 rounded-md border border-status-warning/30 bg-surface-card/95 px-3 py-1.5 text-center text-xs text-fg"
            >
              {data.message ?? "El pronóstico no supera repetir la semana anterior."}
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

        {/* Bottom block: quality metric cards (MAE, RMSE, CI coverage) */}
        <div className="grid grid-cols-1 sm:grid-cols-3 gap-4 select-none">
          {/* Metric 1: MAE */}
          <MetricTile
            title="Error Absoluto Medio (MAE)"
            value={isLoading ? "..." : fmt(data?.validation_mae)}
            unit="L/s"
            deltaType="negative" // A lower error is better
            iconName="Activity"
            className="w-full"
          />

          {/* Metric 2: RMSE */}
          <MetricTile
            title="Error Cuadrático Medio (RMSE)"
            value={isLoading ? "..." : fmt(data?.validation_rmse)}
            unit="L/s"
            deltaType="negative" // A lower error is better
            iconName="Cpu"
            className="w-full"
          />

          {/* Metric 3: 95% CI coverage */}
          <MetricTile
            title="Cobertura Intervalo 95%"
            value={isLoading ? "..." : fmt(data?.interval_coverage, "%")}
            unit=""
            deltaType="positive" // A higher coverage is better
            iconName="Brain"
            className="w-full"
          />
        </div>
      </div>
    </ModulePanel>
  );
}
