// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"use client";

import { NO_DATA } from "@/lib/format";
import React, { useState, useEffect } from "react";
import { Device, DeviceStatus, SimulationImpact } from "@/hooks/useRemoteControl";
import StatusIndicator from "@/components/scada/StatusIndicator";
import { Power, ShieldCheck, ShieldAlert, ShieldX, X, AlertTriangle } from "lucide-react";
import { BusyInline } from "@/components/status/Busy";

type ValveControlProps = {
  device: Device;
  remoteControlState: "idle" | "simulando" | "completado" | "error";
  isOperating: boolean;
  impact: SimulationImpact | null;
  errorMessage: string | null;
  onOperate: (params: { deviceId: string; newStatus: DeviceStatus }) => void;
  onApply: (deviceId: string, newStatus: DeviceStatus) => void;
  onCancel: () => void;
};

// ──────────────────────────────────────────────────────────────────────
// Control de operación individual de válvula/bomba con simulación previa (R13, R16, R23)
// ──────────────────────────────────────────────────────────────────────

export default function ValveControl({
  device,
  remoteControlState,
  isOperating,
  impact,
  errorMessage,
  onOperate,
  onApply,
  onCancel,
}: ValveControlProps) {
  // Estado propuesto (toggle) — inverso del actual
  const [proposedState, setProposedState] = useState<DeviceStatus>(
    device.status === "open" ? "closed" : "open"
  );

  // Sincronizar el estado propuesto cuando cambia el dispositivo
  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect
    setProposedState(device.status === "open" ? "closed" : "open");
  }, [device.id, device.status]);

  const isOpen = device.status === "open";
  const isProposedOpen = proposedState === "open";
  const typeLabel = device.type === "pump" ? "Bomba" : "Válvula";
  const actionLabel = isProposedOpen ? "Abrir" : "Cerrar";

  // Disparar simulación previa al activar el toggle
  const handleToggle = () => {
    const newStatus: DeviceStatus = isOpen ? "closed" : "open";
    setProposedState(newStatus);

    console.log(`[AQUALITY] Tele-control: Iniciando simulación previa para ${device.id} → ${newStatus}`);
    onOperate({ deviceId: device.id, newStatus });
  };

  // Confirmar aplicación del cambio (R16: doble confirmación)
  const handleConfirm = () => {
    const confirmed = window.confirm(
      `[AQUALITY] ¿Confirma ${actionLabel.toLowerCase()} ${typeLabel.toLowerCase()} ${device.id}?\n\n` +
      `Nodos afectados: ${impact?.affectedNodes ?? NO_DATA}\n` +
      `Delta máximo de presión: ${impact?.maxPressureDelta != null ? `${impact.maxPressureDelta} mca` : NO_DATA}\n` +
      `Riesgo: ${impact?.risk?.toUpperCase() ?? "DESCONOCIDO"}\n\n` +
      `Telecontrol virtual: el comando queda registrado y auditado; no actúa sobre equipos físicos.`
    );

    if (!confirmed) return;

    console.log(`[AQUALITY] Tele-control: Cambio confirmado para ${device.id} → ${proposedState}`);
    onApply(device.id, proposedState);
  };

  // Colores según riesgo
  const riskConfig = {
    bajo: { color: "text-fg", bg: "bg-fg/10", border: "border-line-strong", icon: ShieldCheck, label: "BAJO" },
    desconocido: { color: "text-fg-muted", bg: "bg-fg/10", border: "border-line-strong", icon: ShieldAlert, label: "SIN DATOS" },
    medio: { color: "text-status-warning", bg: "bg-status-warning/10", border: "border-status-warning/30", icon: ShieldAlert, label: "MEDIO" },
    alto: { color: "text-status-alarm", bg: "bg-status-alarm/10", border: "border-status-alarm/30", icon: ShieldX, label: "ALTO" },
  };

  return (
    <div className="flex flex-col gap-3 px-1" data-testid="valve-control">
      {/* ─── Encabezado del dispositivo seleccionado ─── */}
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-2.5">
          <div className={`p-1.5 rounded-lg ${isOpen ? "bg-fg/10" : "bg-status-alarm/10"}`}>
            <Power className={`h-4 w-4 ${isOpen ? "text-fg" : "text-status-alarm"}`} />
          </div>
          <div className="flex flex-col">
            <span className="text-xs font-bold text-fg">
              {typeLabel} {device.id}
            </span>
            <span className="text-xs text-fg-subtle">{device.zone}</span>
          </div>
        </div>

        {/* LED de estado actual */}
        <StatusIndicator
          status={isOpen ? "normal" : "alarm"}
          label={isOpen ? "Abierta" : "Cerrada"}
          tooltipText={
            device.statusSource === "comando"
              ? "Estado según el último comando ejecutado (telecontrol virtual)"
              : "Estado inicial según el modelo EPANET activo"
          }
        />
      </div>

      {/* ─── Toggle de operación ─── */}
      <div className="flex items-center justify-between px-3 py-2.5 rounded-lg bg-surface-base/60 border border-fg/5">
        <div className="flex flex-col gap-0.5">
          <span className="text-xs text-fg-subtle font-bold">
            Acción Propuesta
          </span>
          <span className={`text-xs font-bold ${isProposedOpen ? "text-fg" : "text-status-alarm"}`}>
            {actionLabel} {typeLabel.toLowerCase()}
          </span>
        </div>

        {/* Switch Toggle con animación */}
        <button
          type="button"
          onClick={handleToggle}
          data-testid="valve-toggle"
          disabled={isOperating || remoteControlState === "simulando"}
          className={`relative w-12 h-6 rounded-full transition-all duration-300 cursor-pointer border ${
            isOpen
              ? "bg-fg/20 border-line-strong"
              : "bg-status-alarm/20 border-status-alarm/40"
          } ${(isOperating || remoteControlState === "simulando") ? "opacity-50 cursor-not-allowed" : ""}`}
        >
          <span
            className={`absolute top-0.5 h-5 w-5 rounded-full  transition-all duration-300 ${
              isOpen
                ? "left-[calc(100%-1.375rem)] bg-fg"
                : "left-0.5 bg-status-alarm"
            }`}
          />
        </button>
      </div>

      {/* ─── Estado de simulación ─── */}
      {remoteControlState === "simulando" && (
        <div className="flex items-center justify-center gap-2 py-3 rounded-lg bg-status-warning/5 border border-status-warning/20">
          <BusyInline className="text-status-warning" />
          <span className="text-xs text-status-warning font-bold">
            Simulando impacto en red hidráulica...
          </span>
        </div>
      )}

      {/* ─── Resultados de la simulación ─── */}
      {remoteControlState === "completado" && impact && (
        <div className="flex flex-col gap-2.5" data-testid="simulation-results">
          {/* Métricas de impacto */}
          <div className="grid grid-cols-3 gap-1.5">
            {/* Nodos afectados */}
            <div className="flex flex-col items-center gap-1 p-2 rounded-lg bg-surface-base/60 border border-fg/5">
              <span className="text-[15px] font-bold text-fg tabular-nums">{impact.affectedNodes ?? NO_DATA}</span>
              <span className="text-xs text-fg-subtle font-bold text-center leading-tight">Nodos Afectados</span>
            </div>

            {/* Delta de presión */}
            <div className="flex flex-col items-center gap-1 p-2 rounded-lg bg-surface-base/60 border border-fg/5">
              <span className="text-[15px] font-bold text-fg tabular-nums">{impact.maxPressureDelta ?? NO_DATA}</span>
              <span className="text-xs text-fg-subtle font-bold text-center leading-tight">Delta Máx (mca)</span>
            </div>

            {/* Riesgo */}
            {(() => {
              const rc = riskConfig[impact.risk];
              const RiskIcon = rc.icon;
              return (
                <div className={`flex flex-col items-center gap-1 p-2 rounded-lg ${rc.bg} border ${rc.border}`}>
                  <RiskIcon className={`h-4 w-4 ${rc.color}`} />
                  <span className={`text-xs font-bold   ${rc.color}`}>{rc.label}</span>
                </div>
              );
            })()}
          </div>

          {/* Advertencia si riesgo alto */}
          {impact.risk === "alto" && (
            <div className="flex items-center gap-2 px-3 py-2 rounded-lg bg-status-alarm/10 border border-status-alarm/20">
              <AlertTriangle className="h-3.5 w-3.5 text-status-alarm shrink-0" />
              <span className="text-xs text-status-alarm font-semibold leading-tight">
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
              disabled={impact.risk === "alto" || impact.risk === "desconocido"}
              className={`flex-1 py-2 rounded-lg font-bold text-xs   transition-all flex items-center justify-center gap-1.5 cursor-pointer ${
                impact.risk === "alto" || impact.risk === "desconocido"
                  ? "bg-line text-fg-subtle cursor-not-allowed opacity-50"
                  : "bg-fg/20 text-fg border border-line-strong hover:bg-fg/90 active:scale-[0.98]"
              }`}
            >
              <ShieldCheck className="h-3.5 w-3.5" />
              Aprobar comando
            </button>

            {/* Botón Cancelar */}
            <button
              type="button"
              onClick={onCancel}
              className="flex-1 py-2 rounded-lg font-bold text-xs bg-status-alarm/10 text-status-alarm border border-status-alarm/20 hover:bg-status-alarm/20 transition-all flex items-center justify-center gap-1.5 cursor-pointer active:scale-[0.98]"
            >
              <X className="h-3.5 w-3.5" />
              Cancelar
            </button>
          </div>
        </div>
      )}

      {/* ─── Error real (sin resultados inventados) ─── */}
      {remoteControlState === "error" && (
        <div className="flex flex-col gap-2 px-3 py-2 rounded-lg bg-status-alarm/10 border border-status-alarm/20" role="alert">
          <div className="flex items-center gap-2">
            <AlertTriangle className="h-3.5 w-3.5 text-status-alarm shrink-0" />
            <span className="text-xs text-status-alarm font-semibold leading-tight">
              {errorMessage ?? "La operación no pudo completarse."}
            </span>
          </div>
          <span className="text-xs text-fg-subtle">No se muestran resultados de impacto.</span>
          <button
            type="button"
            onClick={onCancel}
            className="self-start px-2 py-1 rounded-md text-xs font-bold border border-fg/10 hover:bg-fg/5 cursor-pointer"
          >
            Cerrar
          </button>
        </div>
      )}

      {/* ─── Estado idle (sin simulación activa) ─── */}
      {remoteControlState === "idle" && (
        <div className="text-center text-xs text-fg-subtle py-2">
          Cambie el toggle para iniciar simulación previa automática
        </div>
      )}
    </div>
  );
}
