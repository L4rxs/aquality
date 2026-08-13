"use client";

import React, { useState, useEffect } from "react";
import { Dispositivo, EstadoDispositivo, SimulacionImpacto } from "@/hooks/useTelecontrol";
import StatusIndicator from "@/components/scada/StatusIndicator";
import { Power, ShieldCheck, ShieldAlert, ShieldX, Loader2, X, AlertTriangle } from "lucide-react";

type ValveControlProps = {
  dispositivo: Dispositivo;
  telecontrolState: "idle" | "simulando" | "completado" | "error";
  isOperando: boolean;
  impacto: SimulacionImpacto | null;
  onOperar: (params: { dispositivoId: string; nuevoEstado: EstadoDispositivo }) => void;
  onAplicar: (dispositivoId: string, nuevoEstado: EstadoDispositivo) => void;
  onCancelar: () => void;
};

// ──────────────────────────────────────────────────────────────────────
// Control de operación individual de válvula/bomba con simulación previa (R13, R16, R23)
// ──────────────────────────────────────────────────────────────────────

export default function ValveControl({
  dispositivo,
  telecontrolState,
  isOperando,
  impacto,
  onOperar,
  onAplicar,
  onCancelar,
}: ValveControlProps) {
  // Estado propuesto (toggle) — inverso del actual
  const [proposedState, setProposedState] = useState<EstadoDispositivo>(
    dispositivo.estado === "open" ? "closed" : "open"
  );

  // Sincronizar el estado propuesto cuando cambia el dispositivo
  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect
    setProposedState(dispositivo.estado === "open" ? "closed" : "open");
  }, [dispositivo.id, dispositivo.estado]);

  const isOpen = dispositivo.estado === "open";
  const isProposedOpen = proposedState === "open";
  const tipoLabel = dispositivo.tipo === "pump" ? "Bomba" : "Válvula";
  const accionLabel = isProposedOpen ? "Abrir" : "Cerrar";

  // Disparar simulación previa al activar el toggle
  const handleToggle = () => {
    const nuevoEstado: EstadoDispositivo = isOpen ? "closed" : "open";
    setProposedState(nuevoEstado);

    console.log(`[BLUE360] Tele-control: Iniciando simulación previa para ${dispositivo.id} → ${nuevoEstado}`);
    onOperar({ dispositivoId: dispositivo.id, nuevoEstado });
  };

  // Confirmar aplicación del cambio (R16: doble confirmación)
  const handleConfirm = () => {
    const confirmado = window.confirm(
      `[BLUE360] ¿Confirma ${accionLabel.toLowerCase()} ${tipoLabel.toLowerCase()} ${dispositivo.id}?\n\n` +
      `Nodos afectados: ${impacto?.nodosAfectados ?? 0}\n` +
      `Delta máximo de presión: ${impacto?.deltaPresionMax ?? 0} mca\n` +
      `Riesgo: ${impacto?.riesgo?.toUpperCase() ?? "DESCONOCIDO"}\n\n` +
      `Esta acción modifica el MODELO del gemelo digital.`
    );

    if (!confirmado) return;

    console.log(`[BLUE360] Tele-control: Cambio confirmado para ${dispositivo.id} → ${proposedState}`);
    onAplicar(dispositivo.id, proposedState);
  };

  // Colores según riesgo
  const riesgoConfig = {
    bajo: { color: "text-[#10B981]", bg: "bg-[#10B981]/10", border: "border-[#10B981]/30", icon: ShieldCheck, label: "BAJO" },
    medio: { color: "text-[#F59E0B]", bg: "bg-[#F59E0B]/10", border: "border-[#F59E0B]/30", icon: ShieldAlert, label: "MEDIO" },
    alto: { color: "text-[#EF4444]", bg: "bg-[#EF4444]/10", border: "border-[#EF4444]/30", icon: ShieldX, label: "ALTO" },
  };

  return (
    <div className="flex flex-col gap-3 px-1" data-testid="valve-control">
      {/* ─── Encabezado del dispositivo seleccionado ─── */}
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-2.5">
          <div className={`p-1.5 rounded-lg ${isOpen ? "bg-[#10B981]/10" : "bg-[#EF4444]/10"}`}>
            <Power className={`h-4 w-4 ${isOpen ? "text-[#10B981]" : "text-[#EF4444]"}`} />
          </div>
          <div className="flex flex-col">
            <span className="text-[11px] font-bold text-[#F9FAFB]">
              {tipoLabel} {dispositivo.id}
            </span>
            <span className="text-[9px] text-[#6B7280]">{dispositivo.zona}</span>
          </div>
        </div>

        {/* LED de estado actual */}
        <StatusIndicator
          status={isOpen ? "normal" : "alarm"}
          label={isOpen ? "Abierta" : "Cerrada"}
          tooltipText={`Presión actual: ${dispositivo.presion_mca.toFixed(1)} mca`}
        />
      </div>

      {/* ─── Toggle de operación ─── */}
      <div className="flex items-center justify-between px-3 py-2.5 rounded-xl bg-[#0A0E1A]/60 border border-white/5">
        <div className="flex flex-col gap-0.5">
          <span className="text-[9px] uppercase tracking-wider text-[#6B7280] font-bold">
            Acción Propuesta
          </span>
          <span className={`text-xs font-bold ${isProposedOpen ? "text-[#10B981]" : "text-[#EF4444]"}`}>
            {accionLabel} {tipoLabel.toLowerCase()}
          </span>
        </div>

        {/* Switch Toggle con animación */}
        <button
          type="button"
          onClick={handleToggle}
          data-testid="valve-toggle"
          disabled={isOperando || telecontrolState === "simulando"}
          className={`relative w-12 h-6 rounded-full transition-all duration-300 cursor-pointer border ${
            isOpen
              ? "bg-[#10B981]/20 border-[#10B981]/40"
              : "bg-[#EF4444]/20 border-[#EF4444]/40"
          } ${(isOperando || telecontrolState === "simulando") ? "opacity-50 cursor-not-allowed" : ""}`}
        >
          <span
            className={`absolute top-0.5 h-5 w-5 rounded-full shadow-md transition-all duration-300 ${
              isOpen
                ? "left-[calc(100%-1.375rem)] bg-[#10B981]"
                : "left-0.5 bg-[#EF4444]"
            }`}
          />
        </button>
      </div>

      {/* ─── Estado de simulación ─── */}
      {telecontrolState === "simulando" && (
        <div className="flex items-center justify-center gap-2 py-3 rounded-xl bg-[#F59E0B]/5 border border-[#F59E0B]/20 animate-pulse">
          <Loader2 className="h-4 w-4 text-[#F59E0B] animate-spin" />
          <span className="text-[10px] text-[#F59E0B] font-bold uppercase tracking-wide">
            Simulando impacto en red hidráulica...
          </span>
        </div>
      )}

      {/* ─── Resultados de la simulación ─── */}
      {telecontrolState === "completado" && impacto && (
        <div className="flex flex-col gap-2.5" data-testid="simulation-results">
          {/* Métricas de impacto */}
          <div className="grid grid-cols-3 gap-1.5">
            {/* Nodos afectados */}
            <div className="flex flex-col items-center gap-1 p-2 rounded-lg bg-[#0A0E1A]/60 border border-white/5">
              <span className="text-[15px] font-bold text-[#F9FAFB] tabular-nums">{impacto.nodosAfectados}</span>
              <span className="text-[8px] uppercase tracking-wider text-[#6B7280] font-bold text-center leading-tight">Nodos Afectados</span>
            </div>

            {/* Delta de presión */}
            <div className="flex flex-col items-center gap-1 p-2 rounded-lg bg-[#0A0E1A]/60 border border-white/5">
              <span className="text-[15px] font-bold text-[#F9FAFB] tabular-nums">{impacto.deltaPresionMax}</span>
              <span className="text-[8px] uppercase tracking-wider text-[#6B7280] font-bold text-center leading-tight">Delta Máx (mca)</span>
            </div>

            {/* Riesgo */}
            {(() => {
              const rc = riesgoConfig[impacto.riesgo];
              const RiesgoIcon = rc.icon;
              return (
                <div className={`flex flex-col items-center gap-1 p-2 rounded-lg ${rc.bg} border ${rc.border}`}>
                  <RiesgoIcon className={`h-4 w-4 ${rc.color}`} />
                  <span className={`text-[9px] font-bold uppercase tracking-wider ${rc.color}`}>{rc.label}</span>
                </div>
              );
            })()}
          </div>

          {/* Advertencia si riesgo alto */}
          {impacto.riesgo === "alto" && (
            <div className="flex items-center gap-2 px-3 py-2 rounded-lg bg-[#EF4444]/10 border border-[#EF4444]/20">
              <AlertTriangle className="h-3.5 w-3.5 text-[#EF4444] shrink-0" />
              <span className="text-[10px] text-[#EF4444] font-semibold leading-tight">
                Impacto crítico detectado. Confirmación bloqueada por seguridad.
              </span>
            </div>
          )}

          {/* Botones de acción */}
          <div className="flex items-center gap-2">
            {/* Botón Confirmar (solo si riesgo bajo o medio) */}
            <button
              type="button"
              onClick={handleConfirm}
              disabled={impacto.riesgo === "alto"}
              className={`flex-1 py-2 rounded-lg font-bold text-[10px] uppercase tracking-wide transition-all flex items-center justify-center gap-1.5 cursor-pointer ${
                impacto.riesgo === "alto"
                  ? "bg-[#374151] text-[#6B7280] cursor-not-allowed opacity-50"
                  : "bg-[#10B981]/20 text-[#10B981] border border-[#10B981]/30 hover:bg-[#10B981]/30 active:scale-[0.98]"
              }`}
            >
              <ShieldCheck className="h-3.5 w-3.5" />
              Confirmar Cambio
            </button>

            {/* Botón Cancelar */}
            <button
              type="button"
              onClick={onCancelar}
              className="flex-1 py-2 rounded-lg font-bold text-[10px] uppercase tracking-wide bg-[#EF4444]/10 text-[#EF4444] border border-[#EF4444]/20 hover:bg-[#EF4444]/20 transition-all flex items-center justify-center gap-1.5 cursor-pointer active:scale-[0.98]"
            >
              <X className="h-3.5 w-3.5" />
              Cancelar
            </button>
          </div>
        </div>
      )}

      {/* ─── Estado idle (sin simulación activa) ─── */}
      {telecontrolState === "idle" && (
        <div className="text-center text-[10px] text-[#6B7280] py-2">
          Cambie el toggle para iniciar simulación previa automática
        </div>
      )}
    </div>
  );
}
