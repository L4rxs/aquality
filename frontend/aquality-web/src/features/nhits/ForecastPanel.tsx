// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"use client";

import React, { useState } from "react";
import ModulePanel from "@/components/layout/ModulePanel";
import { useForecast } from "@/hooks/useForecast";
import { describeApiError } from "@/lib/api/errors";
import NodeSelector from "./NodeSelector";
import ForecastChart from "./ForecastChart";
import MetricTile from "@/components/scada/MetricTile";
// eslint-disable-next-line @typescript-eslint/no-unused-vars
import { Activity, Brain, ShieldAlert, Cpu } from "lucide-react";
import { OcupadoEnLinea } from "@/components/estado/Ocupado";

// ForecastPanel — Fase 5 (R13, R23)
export default function ForecastPanel() {
  // El selector elige el primer nodo real de la red al cargar
  const [selectedNodeId, setSelectedNodeId] = useState<string>("");
  const { data, isLoading, isError, error } = useForecast(selectedNodeId);
  // F5: sin telemetría de caudal no hay pronóstico (ni con modelo entrenado)
  const sinTelemetria = !!data && data.sin_telemetria;
  const sinModelo = !!data && !data.modelo_entrenado && !sinTelemetria;
  const fmt = (v: number | null | undefined, unidad = "") =>
    v == null ? "—" : `${v}${unidad}`;

  // Manejar el cambio de nodo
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
        {/* Cabecera del Panel: NodeSelector + Info del Modelo */}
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

          {/* Información Técnica N-HiTS */}
          <div className="flex items-center gap-2.5 bg-status-info/5 border border-status-info/15 p-2 rounded-lg text-right">
            <Brain className="h-4.5 w-4.5 text-fg-muted" />
            <div className="flex flex-col">
              <span className="text-xs font-bold text-fg-muted">Modelo IA Predictivo</span>
              <span className="text-xs text-fg tabular-nums font-bold">
                {sinTelemetria ? "Sin datos de sensores" : data?.modelo_version ?? (sinModelo ? "Sin modelo entrenado" : "—")}
              </span>
            </div>
          </div>
        </div>

        {/* Bloque Central: Lienzo del Gráfico */}
        <div className="flex-1 min-h-[220px] bg-surface-base/20 border border-fg/5 rounded-lg p-3 overflow-hidden relative">
          {isLoading && (
            <div className="absolute inset-0 flex flex-col justify-center items-center gap-3 bg-surface-base/40 z-10">
              <OcupadoEnLinea className=" w-10 text-fg-muted" />
              <span className="text-xs text-fg-muted tabular-nums">
                Ejecutando inferencia neural N-HiTS a 24 horas...
              </span>
            </div>
          )}

          {isError && (
            <div className="absolute inset-0 flex flex-col justify-center items-center gap-2.5 bg-status-alarm/5 z-10">
              <ShieldAlert className="h-8 w-8 text-status-alarm" />
              <span className="text-xs text-fg font-bold">Error de inferencia de modelo</span>
              <p className="text-xs text-fg-muted text-center max-w-sm">
                {describeApiError(error)}
              </p>
            </div>
          )}

          {!isLoading && !isError && sinTelemetria && (
            <div
              data-testid="ia-sin-sensores"
              role="status"
              className={
                data && data.historico.length > 0
                  ? "absolute top-2 left-1/2 -translate-x-1/2 z-10 flex flex-col items-center gap-0.5 rounded-md border border-line-strong bg-surface-card/95 px-3 py-1.5 text-center"
                  : "absolute inset-0 flex flex-col justify-center items-center gap-2 z-10 px-6 text-center"
              }
            >
              <span className="text-xs text-fg font-bold">{data?.mensaje ?? "Sin datos de sensores: el pronóstico requiere telemetría real"}</span>
              <p className="text-xs text-fg-muted max-w-md">
                El pronóstico solo usa caudal medido por sensores, nunca resultados de la simulación.
                {data && data.historico.length > 0 ? " La curva es la demanda simulada por el modelo, solo como referencia." : ""}
              </p>
            </div>
          )}

          {/* Gráfico Canvas */}
          {!isLoading && !isError && sinModelo && (
            <div
              className={
                data && data.historico.length > 0
                  // Con histórico: aviso como franja superior, sin tapar la curva
                  ? "absolute top-2 left-1/2 -translate-x-1/2 z-10 flex flex-col items-center gap-0.5 rounded-md border border-status-warning/30 bg-surface-card/95 px-3 py-1.5 text-center"
                  : "absolute inset-0 flex flex-col justify-center items-center gap-2 z-10 px-6 text-center"
              }
              role="status"
            >
              <span className="text-xs text-fg font-bold">Sin datos reales disponibles aún</span>
              <p className="text-xs text-fg-muted max-w-md">
                No hay un modelo N-HiTS entrenado en el servidor, por lo que no hay predicciones.
                {data && data.historico.length > 0
                  ? " Se muestra solo la demanda simulada de las últimas horas."
                  : ""}
              </p>
            </div>
          )}

          {!isLoading && !isError && data && (data.historico.length > 0 || data.prediccion.length > 0) && (
            <ForecastChart
              historico={data.historico}
              prediccion={data.prediccion}
              nodoId={selectedNodeId}
            />
          )}
        </div>

        {/* Bloque Inferior: Tarjetas de Métricas de Calidad (MAE, RMSE, Cobertura IC) */}
        <div className="grid grid-cols-1 sm:grid-cols-3 gap-4 select-none">
          {/* Métrica 1: MAE */}
          <MetricTile
            title="Error Absoluto Medio (MAE)"
            value={isLoading ? "..." : fmt(data?.mae_validacion)}
            unit="L/s"
            deltaType="negative" // Error más bajo es mejor
            iconName="Activity"
            className="w-full"
          />

          {/* Métrica 2: RMSE */}
          <MetricTile
            title="Error Cuadrático Medio (RMSE)"
            value={isLoading ? "..." : fmt(data?.rmse_validacion)}
            unit="L/s"
            deltaType="negative" // Error más bajo es mejor
            iconName="Cpu"
            className="w-full"
          />

          {/* Métrica 3: Cobertura IC 95% */}
          <MetricTile
            title="Cobertura Intervalo 95%"
            value={isLoading ? "..." : fmt(data?.cobertura_ic, "%")}
            unit=""
            deltaType="positive" // Cobertura más alta es mejor
            iconName="Brain"
            className="w-full"
          />
        </div>
      </div>
    </ModulePanel>
  );
}
