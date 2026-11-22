"use client";

import React, { useState } from "react";
import { Check, ShieldAlert, ShieldCheck, Play, Layers } from "lucide-react";
import { VirtualValve, AffectedNode, ShutdownMetrics } from "@/lib/watermain/shutdownAnalysis";
import { useSimulacion } from "@/hooks/useSimulacion";
import { useMapStore } from "@/store/mapStore";
import { useRedes } from "@/hooks/useRedes";
import { describeApiError } from "@/lib/api/errors";
import { toast } from "sonner";

type ShutdownResultsProps = {
  selectedPipeId: string | null;
  valves: VirtualValve[];
  onToggleValve: (valveId: string) => void;
  affectedNodes: AffectedNode[];
  metrics: ShutdownMetrics | null;
  isSimulating: boolean;
};

export default function ShutdownResults({
  selectedPipeId,
  valves,
  onToggleValve,
  affectedNodes,
  metrics,
  isSimulating,
}: ShutdownResultsProps) {
  const { crearEscenario, simularEscenario } = useSimulacion();
  const selectedNetworkId = useMapStore((s) => s.selectedNetworkId);
  const { data: redes } = useRedes();
  const red = redes?.find((r) => r.id === (selectedNetworkId ?? 1)) ?? null;
  const [isSubmitting, setIsSubmitting] = useState(false);

  // Filtrar nodos sin servicio (afectados) y críticos para mostrar en la tabla (R13)
  const criticalOrAffectedNodes = affectedNodes.filter(
    (n) => n.tipo === "afectado" || n.tipo === "critico"
  );

  // Manejar el envío de la simulación pesada al backend WNTR
  const handleBackendSimulation = async () => {
    if (!selectedPipeId) return;
    if (!red) {
      toast.error("No hay una red seleccionada (o la API de redes no responde).");
      return;
    }

    const confirmRun = window.confirm(
      `[BLUE360] ¿Desea iniciar una simulación WNTR completa en el backend para el cierre de la tubería ${selectedPipeId}?`
    );
    if (!confirmRun) return;

    setIsSubmitting(true);
    const toastId = toast.loading("[BLUE360] Enviando escenario de corte al backend...");

    try {
      // Registrar escenario en BD con la estructura exacta solicitada por el backend (R16, R23)
      const escenario = await crearEscenario({
        nombre: `Aislamiento y Mantenimiento de Tubería ${selectedPipeId}`,
        municipio_codigo: red.codigo,
        modificaciones: [
          {
            tipo: "PIPE_STATUS",
            elemento_id: selectedPipeId,
            parametros: { nuevo_estado: "closed" },
          },
        ],
      });

      // Lanzar simulación en Celery
      const task = await simularEscenario(escenario.id);
      
      toast.success(
        `¡Simulación encolada! ID de Tarea: ${task.task_id.substring(0, 8)}...`,
        { id: toastId }
      );
    } catch (err) {
      toast.error("Error al registrar simulación en el servidor.", {
        id: toastId,
        description: describeApiError(err),
      });
    } finally {
      setIsSubmitting(false);
    }
  };

  if (isSimulating) {
    return (
      <div className="flex flex-col items-center justify-center py-12 text-fg-muted">
        <div className="h-6 w-6 animate-spin rounded-full border-2 border-status-alarm border-t-transparent mb-3" />
        <span className="text-xs font-semibold">Resolviendo red hidráulica en WASM local...</span>
      </div>
    );
  }

  if (!selectedPipeId || !metrics) {
    return (
      <div className="flex flex-col items-center justify-center py-12 text-fg-muted text-center px-4">
        <Layers className="h-8 w-8 text-fg-muted/30 mb-2.5" />
        <span className="text-xs font-semibold">Ningún tramo de red seleccionado</span>
        <span className="text-xs text-fg-subtle mt-1">
          Haga clic en una tubería del mapa o use el buscador para analizar impactos.
        </span>
      </div>
    );
  }

  return (
    <div className="flex-1 flex flex-col overflow-hidden text-xs">
      {/* 1. MÓDULO DE MÉTRICAS OPERACIONALES (GRID SCADA) */}
      <div className="grid grid-cols-3 gap-2.5 mb-4">
        {/* Sin servicio */}
        <div className="p-2.5 rounded-lg border border-fg/5 bg-surface-raised/35 flex flex-col gap-1">
          <span className="text-xs text-fg-muted font-bold">Sin Servicio</span>
          <div className="flex items-baseline gap-1.5 mt-0.5">
            <span className="text-lg tabular-nums font-bold text-status-alarm">
              {metrics.nodosAfectados}
            </span>
            <span className="text-xs text-fg-muted">nodos</span>
          </div>
          <span className="text-xs text-status-alarm/80 flex items-center gap-1 font-semibold">
            <ShieldAlert className="h-3 w-3 shrink-0" />
            Corte total
          </span>
        </div>

        {/* Críticos */}
        <div className="p-2.5 rounded-lg border border-fg/5 bg-surface-raised/35 flex flex-col gap-1">
          <span className="text-xs text-fg-muted font-bold">Baja Presión</span>
          <div className="flex items-baseline gap-1.5 mt-0.5">
            <span className="text-lg tabular-nums font-bold text-status-warning">
              {metrics.nodosCriticos}
            </span>
            <span className="text-xs text-fg-muted">nodos</span>
          </div>
          <span className="text-xs text-status-warning/80 flex items-center gap-1 font-semibold">
            <ShieldAlert className="h-3 w-3 shrink-0" />
            &lt; 10 mca
          </span>
        </div>

        {/* Caída promedio */}
        <div className="p-2.5 rounded-lg border border-fg/5 bg-surface-raised/35 flex flex-col gap-1">
          <span className="text-xs text-fg-muted font-bold">Impacto Red</span>
          <div className="flex items-baseline gap-1.5 mt-0.5">
            <span className="text-lg tabular-nums font-bold text-status-alarm">
              {metrics.caidaPresionPromedio}
            </span>
            <span className="text-xs text-fg-muted">mca</span>
          </div>
          <span className="text-xs text-fg/80 flex items-center gap-1 font-semibold">
            <ShieldCheck className="h-3 w-3 shrink-0" />
            Delta prom
          </span>
        </div>
      </div>

      {/* 2. LISTA DE VÁLVULAS DE AISLAMIENTO (CHECKBOXES CONFIRMABLES - R13, R23) */}
      <div className="mb-4" data-testid="isolation-valves">
        <span className="block text-xs text-fg-muted font-bold mb-2">
          Válvulas de Aislamiento Requeridas ({valves.length})
        </span>
        <div className="flex flex-col gap-2">
          {valves.map((valve) => (
            <div
              key={valve.id}
              onClick={() => onToggleValve(valve.id)}
              className={`flex items-center justify-between p-2 rounded-lg border transition-all cursor-pointer select-none ${
                valve.confirmado
                  ? "bg-fg/10 border-line-strong text-fg"
                  : "bg-surface-base/40 border-fg/5 hover:border-fg/20 text-[#E5E7EB]"
              }`}
            >
              <div className="flex flex-col gap-0.5 truncate pr-2">
                <span className="tabular-nums font-bold text-xs truncate">
                  {valve.id}
                </span>
                <span className={`text-xs truncate ${valve.confirmado ? "text-fg/80" : "text-fg-muted"}`}>
                  Ubicación: Extremo conectado a {valve.nodoId}
                </span>
              </div>
              <button
                type="button"
                className={`h-4.5 w-4.5 rounded flex items-center justify-center border shrink-0 transition-all ${
                  valve.confirmado
                    ? "bg-fg border-fg text-surface-base"
                    : "border-fg/20 hover:border-fg/40 bg-transparent text-transparent"
                }`}
              >
                <Check className="h-3.5 w-3.5 stroke-[3px]" />
              </button>
            </div>
          ))}
        </div>
      </div>

      {/* 3. TABLA DE NODOS AFECTADOS (VIRTUALIZADA / ALTA DENSIDAD) */}
      <div className="flex-1 flex flex-col overflow-hidden min-h-[140px] mb-4" data-testid="affected-nodes">
        <span className="block text-xs text-fg-muted font-bold mb-2">
          Puntos Críticos / Suspensión de Servicio ({criticalOrAffectedNodes.length})
        </span>

        {criticalOrAffectedNodes.length === 0 ? (
          <div className="flex-1 flex items-center justify-center rounded-lg border border-fg/5 bg-surface-base/20 p-4 text-fg-muted">
            <span className="text-xs text-center font-semibold text-fg/90 flex items-center gap-1.5">
              <ShieldCheck className="h-4 w-4 text-fg" />
              ¡Excelente! Ningún cliente pierde el suministro de agua para este corte.
            </span>
          </div>
        ) : (
          <div className="flex-1 border border-fg/5 bg-surface-base/20 rounded-lg overflow-y-auto max-h-48 scrollbar-thin">
            <table className="w-full text-xs text-[#E5E7EB] border-collapse">
              <thead className="sticky top-0 bg-surface-card text-fg-muted font-bold text-xs border-b border-fg/10 z-10">
                <tr>
                  <th className="px-2.5 py-1.5 text-left">Nodo afectado</th>
                  <th className="px-2.5 py-1.5 text-center">Base (mca)</th>
                  <th className="px-2.5 py-1.5 text-center">Post (mca)</th>
                  <th className="px-2.5 py-1.5 text-right">Estado</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-fg/5 tabular-nums">
                {criticalOrAffectedNodes.map((node) => (
                  <tr key={node.id} className="hover:bg-fg/5 transition-colors">
                    <td className="px-2.5 py-1.5 font-bold text-left">{node.id}</td>
                    <td className="px-2.5 py-1.5 text-center text-fg-muted">{node.presionBase}</td>
                    <td className="px-2.5 py-1.5 text-center text-fg">{node.presionShutdown}</td>
                    <td className="px-2.5 py-1.5 text-right font-bold">
                      <span
                        className={
                          node.tipo === "afectado"
                            ? "text-status-alarm bg-status-alarm/10 px-1 py-0.5 rounded text-xs"
                            : "text-status-warning bg-status-warning/10 px-1 py-0.5 rounded text-xs"
                        }
                      >
                        {node.tipo === "afectado" ? "SIN SERVICIO" : "CRÍTICO"}
                      </span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {/* 4. BOTÓN SIMULAR IMPACTO COMPLETO (WNTR BACKEND) */}
      <button
        type="button"
        disabled={isSubmitting}
        onClick={handleBackendSimulation}
        className="w-full py-2.5 rounded-lg font-bold text-xs text-fg bg-status-alarm hover:bg-status-alarm active:scale-[0.98] transition-all flex items-center justify-center gap-2 cursor-pointer disabled:opacity-50 disabled:pointer-events-none"
      >
        <Play className="h-3.5 w-3.5 stroke-[2.5px]" />
        {isSubmitting ? "Encolando tarea en backend..." : "Simular Impacto Completo (WNTR)"}
      </button>
    </div>
  );
}
