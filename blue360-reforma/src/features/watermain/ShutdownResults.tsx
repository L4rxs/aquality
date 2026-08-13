"use client";

import React, { useState } from "react";
import { Check, ShieldAlert, ShieldCheck, Play, Layers } from "lucide-react";
import { VirtualValve, AffectedNode, ShutdownMetrics } from "@/lib/watermain/shutdownAnalysis";
import { useSimulacion } from "@/hooks/useSimulacion";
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
  const [isSubmitting, setIsSubmitting] = useState(false);

  // Filtrar nodos sin servicio (afectados) y críticos para mostrar en la tabla (R13)
  const criticalOrAffectedNodes = affectedNodes.filter(
    (n) => n.tipo === "afectado" || n.tipo === "critico"
  );

  // Manejar el envío de la simulación pesada al backend WNTR
  const handleBackendSimulation = async () => {
    if (!selectedPipeId) return;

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
        municipio_id: 1, // Cereté
        modificaciones: [
          {
            tipo: "PIPE_STATUS",
            elemento_id: selectedPipeId,
            parametros: { nuevo_estado: "closed" },
          },
        ],
      });

      console.log(`[BLUE360] Escenario de corte registrado ID: ${escenario.id}`);
      
      // Lanzar simulación en Celery
      const task = await simularEscenario(escenario.id);
      
      toast.success(
        `¡Simulación encolada! ID de Tarea: ${task.task_id.substring(0, 8)}...`,
        { id: toastId }
      );
    } catch (err) {
      console.error("[BLUE360] Error creando simulación en backend:", err);
      toast.error("Error al registrar simulación en el servidor.", { id: toastId });
    } finally {
      setIsSubmitting(false);
    }
  };

  if (isSimulating) {
    return (
      <div className="flex flex-col items-center justify-center py-12 text-[#9CA3AF]">
        <div className="h-6 w-6 animate-spin rounded-full border-2 border-[#EF4444] border-t-transparent mb-3" />
        <span className="text-xs font-semibold">Resolviendo red hidráulica en WASM local...</span>
      </div>
    );
  }

  if (!selectedPipeId || !metrics) {
    return (
      <div className="flex flex-col items-center justify-center py-12 text-[#9CA3AF] text-center px-4">
        <Layers className="h-8 w-8 text-[#9CA3AF]/30 mb-2.5" />
        <span className="text-xs font-semibold">Ningún tramo de red seleccionado</span>
        <span className="text-[10px] text-[#6B7280] mt-1">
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
        <div className="p-2.5 rounded-lg border border-white/5 bg-[#1F2937]/35 flex flex-col gap-1">
          <span className="text-[10px] uppercase text-[#9CA3AF] font-bold">Sin Servicio</span>
          <div className="flex items-baseline gap-1.5 mt-0.5">
            <span className="text-lg font-mono font-bold text-[#EF4444]">
              {metrics.nodosAfectados}
            </span>
            <span className="text-[9px] text-[#9CA3AF]">nodos</span>
          </div>
          <span className="text-[9px] text-[#EF4444]/80 flex items-center gap-1 font-semibold">
            <ShieldAlert className="h-3 w-3 shrink-0" />
            Corte total
          </span>
        </div>

        {/* Críticos */}
        <div className="p-2.5 rounded-lg border border-white/5 bg-[#1F2937]/35 flex flex-col gap-1">
          <span className="text-[10px] uppercase text-[#9CA3AF] font-bold">Baja Presión</span>
          <div className="flex items-baseline gap-1.5 mt-0.5">
            <span className="text-lg font-mono font-bold text-[#F59E0B]">
              {metrics.nodosCriticos}
            </span>
            <span className="text-[9px] text-[#9CA3AF]">nodos</span>
          </div>
          <span className="text-[9px] text-[#F59E0B]/80 flex items-center gap-1 font-semibold">
            <ShieldAlert className="h-3 w-3 shrink-0" />
            &lt; 10 mca
          </span>
        </div>

        {/* Caída promedio */}
        <div className="p-2.5 rounded-lg border border-white/5 bg-[#1F2937]/35 flex flex-col gap-1">
          <span className="text-[10px] uppercase text-[#9CA3AF] font-bold">Impacto Red</span>
          <div className="flex items-baseline gap-1.5 mt-0.5">
            <span className="text-lg font-mono font-bold text-[#EF4444]">
              {metrics.caidaPresionPromedio}
            </span>
            <span className="text-[9px] text-[#9CA3AF]">mca</span>
          </div>
          <span className="text-[9px] text-[#10B981]/80 flex items-center gap-1 font-semibold">
            <ShieldCheck className="h-3 w-3 shrink-0" />
            Delta prom
          </span>
        </div>
      </div>

      {/* 2. LISTA DE VÁLVULAS DE AISLAMIENTO (CHECKBOXES CONFIRMABLES - R13, R23) */}
      <div className="mb-4" data-testid="isolation-valves">
        <span className="block text-[10px] uppercase tracking-wider text-[#9CA3AF] font-bold mb-2">
          Válvulas de Aislamiento Requeridas ({valves.length})
        </span>
        <div className="flex flex-col gap-2">
          {valves.map((valve) => (
            <div
              key={valve.id}
              onClick={() => onToggleValve(valve.id)}
              className={`flex items-center justify-between p-2 rounded-lg border transition-all cursor-pointer select-none ${
                valve.confirmado
                  ? "bg-[#10B981]/10 border-[#10B981]/40 text-[#10B981]"
                  : "bg-[#0A0E1A]/40 border-white/5 hover:border-white/20 text-[#E5E7EB]"
              }`}
            >
              <div className="flex flex-col gap-0.5 truncate pr-2">
                <span className="font-mono font-bold text-xs truncate">
                  {valve.id}
                </span>
                <span className={`text-[9px] truncate ${valve.confirmado ? "text-[#10B981]/80" : "text-[#9CA3AF]"}`}>
                  Ubicación: Extremo conectado a {valve.nodoId}
                </span>
              </div>
              <button
                type="button"
                className={`h-4.5 w-4.5 rounded flex items-center justify-center border shrink-0 transition-all ${
                  valve.confirmado
                    ? "bg-[#10B981] border-[#10B981] text-white"
                    : "border-white/20 hover:border-white/40 bg-transparent text-transparent"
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
        <span className="block text-[10px] uppercase tracking-wider text-[#9CA3AF] font-bold mb-2">
          Puntos Críticos / Suspensión de Servicio ({criticalOrAffectedNodes.length})
        </span>

        {criticalOrAffectedNodes.length === 0 ? (
          <div className="flex-1 flex items-center justify-center rounded-lg border border-white/5 bg-[#0A0E1A]/20 p-4 text-[#9CA3AF]">
            <span className="text-[10px] text-center font-semibold text-[#10B981]/90 flex items-center gap-1.5">
              <ShieldCheck className="h-4 w-4 text-[#10B981]" />
              ¡Excelente! Ningún cliente pierde el suministro de agua para este corte.
            </span>
          </div>
        ) : (
          <div className="flex-1 border border-white/5 bg-[#0A0E1A]/20 rounded-lg overflow-y-auto max-h-48 scrollbar-thin">
            <table className="w-full text-[10px] text-[#E5E7EB] border-collapse">
              <thead className="sticky top-0 bg-[#111827] text-[#9CA3AF] font-bold uppercase text-[9px] border-b border-white/10 z-10">
                <tr>
                  <th className="px-2.5 py-1.5 text-left">Nodo afectado</th>
                  <th className="px-2.5 py-1.5 text-center">Base (mca)</th>
                  <th className="px-2.5 py-1.5 text-center">Post (mca)</th>
                  <th className="px-2.5 py-1.5 text-right">Estado</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-white/5 font-mono">
                {criticalOrAffectedNodes.map((node) => (
                  <tr key={node.id} className="hover:bg-white/5 transition-colors">
                    <td className="px-2.5 py-1.5 font-bold text-left">{node.id}</td>
                    <td className="px-2.5 py-1.5 text-center text-[#9CA3AF]">{node.presionBase}</td>
                    <td className="px-2.5 py-1.5 text-center text-white">{node.presionShutdown}</td>
                    <td className="px-2.5 py-1.5 text-right font-bold">
                      <span
                        className={
                          node.tipo === "afectado"
                            ? "text-[#EF4444] bg-[#EF4444]/10 px-1 py-0.5 rounded text-[9px]"
                            : "text-[#F59E0B] bg-[#F59E0B]/10 px-1 py-0.5 rounded text-[9px]"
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
        className="w-full py-2.5 rounded-lg font-bold text-xs uppercase text-[#F9FAFB] bg-[#E11D48] hover:bg-[#F43F5E] active:scale-[0.98] transition-all flex items-center justify-center gap-2 cursor-pointer shadow-lg disabled:opacity-50 disabled:pointer-events-none"
      >
        <Play className="h-3.5 w-3.5 stroke-[2.5px]" />
        {isSubmitting ? "Encolando tarea en backend..." : "Simular Impacto Completo (WNTR)"}
      </button>
    </div>
  );
}
