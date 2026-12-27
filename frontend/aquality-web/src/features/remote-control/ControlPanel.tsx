// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"use client";

import React from "react";
import ModulePanel from "@/components/layout/ModulePanel";
import DeviceList from "./DeviceList";
import ValveControl from "./ValveControl";
import { useRemoteControl } from "@/hooks/useRemoteControl";
import { useActiveNetworkId } from "@/hooks/useActiveNetworkId";
import { useNetworks } from "@/hooks/useNetworks";
import { RotateCcw, History, ArrowRightLeft, Droplet, Zap } from "lucide-react";

// ──────────────────────────────────────────────────────────────────────
// Main panel of the virtual remote control (R7, R13, R16, R23)
// Puts together DeviceList + ValveControl + history in ModulePanel
// ──────────────────────────────────────────────────────────────────────

const COMMAND_LABEL: Record<string, string> = {
  pendiente_simulacion: "SIMULANDO",
  simulacion_exitosa: "LISTO",
  orden_registrada: "ORDEN REGISTRADA",
  rechazado: "RECHAZADO",
  simulacion_fallida: "FALLÓ",
};

export default function ControlPanel() {
  const networkId = useActiveNetworkId();
  const { data: networks } = useNetworks();
  const network = networks?.find((r) => r.id === networkId) ?? null;

  const {
    devices,
    isLoadingDevices,
    history,
    cancelCommand,
    impact,
    errorMessage,
    loadError,
    remoteControlState,
    isOperating,
    selectedDeviceId,
    setSelectedDeviceId,
    operateDevice,
    simulatedOrder,
    approval,
    revertLast,
    cancelOperation,
  } = useRemoteControl(network?.id ?? null, network?.code ?? null);

  // Find the selected device
  const selectedDevice = devices.find((d) => d.id === selectedDeviceId) ?? null;

  return (
    <ModulePanel
      title="Telecontrol"
      initialPosition={{ x: 60, y: 70 }}
      width={420}
      height={640}
    >
      <div className="flex flex-col h-full gap-0 overflow-hidden">

        {/* ═══════ TOP SECTION: device list (60%) ═══════ */}
        <div className="flex-[0.6] min-h-0 flex flex-col overflow-hidden border-b border-fg/5 pb-2">
          <div className="flex items-center justify-between px-1 mb-1.5 shrink-0">
            <span className="text-xs text-fg-subtle font-bold">
              Dispositivos de Red
            </span>
            <span className="text-xs text-fg-subtle tabular-nums">
              {devices.filter((d) => d.status === "open").length} activos / {devices.length} total
            </span>
          </div>

          {!network && (
            <div className="px-2 py-3 text-xs text-fg-subtle">Seleccione una red para ver sus dispositivos.</div>
          )}
          {loadError && (
            <div className="mx-1 mb-1.5 px-2 py-1.5 rounded-md text-xs text-status-alarm bg-status-alarm/10 border border-status-alarm/20" role="alert">
              {loadError}
            </div>
          )}

          <DeviceList
            devices={devices}
            isLoading={isLoadingDevices}
            selectedDeviceId={selectedDeviceId}
            onSelectDevice={setSelectedDeviceId}
          />
        </div>

        {/* ═══════ BOTTOM SECTION: control + history (40%) ═══════ */}
        <div className="flex-[0.4] min-h-0 flex flex-col overflow-y-auto pt-2 scrollbar-thin scrollbar-thumb-white/10">
          
          {/* Control panel of the selected device */}
          {selectedDevice ? (
            <ValveControl
              device={selectedDevice}
              remoteControlState={remoteControlState}
              isOperating={isOperating}
              impact={impact}
              errorMessage={errorMessage}
              onOperate={operateDevice}
              simulatedOrder={simulatedOrder}
              approval={approval}
              onCancel={cancelOperation}
            />
          ) : (
            <div className="flex flex-col items-center justify-center py-6 text-fg-subtle gap-2">
              <ArrowRightLeft className="h-5 w-5 opacity-40" />
              <span className="text-xs text-center leading-relaxed">
                Seleccione un dispositivo de la lista<br />
                o haga clic en el mapa para operar
              </span>
            </div>
          )}

          {/* ─── Change history ─── */}
          {history.length > 0 && (
            <div className="mt-3 pt-2 border-t border-fg/5">
              <div className="flex items-center justify-between px-1 mb-1.5">
                <div className="flex items-center gap-1.5">
                  <History className="h-3 w-3 text-fg-subtle" />
                  <span className="text-xs text-fg-subtle font-bold">
                    Comandos registrados
                  </span>
                </div>

                {/* Revert button */}
                <button
                  type="button"
                  onClick={revertLast}
                  className="flex items-center gap-1 px-2 py-1 rounded-md text-xs font-bold text-fg-muted border border-line-strong hover:bg-surface-raised hover:text-fg transition-all cursor-pointer"
                >
                  <RotateCcw className="h-2.5 w-2.5" />
                  Revertir
                </button>
              </div>

              <div
                // Scrollable list: reachable with the keyboard (axe: scrollable-region-focusable)
                role="region"
                aria-label="Comandos registrados"
                tabIndex={0}
                className="flex flex-col gap-0.5 max-h-[120px] overflow-y-auto scrollbar-thin scrollbar-thumb-white/10 rounded-md focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring"
              >
                {history.map((entry) => (
                  <div
                    key={entry.id}
                    className="flex items-center justify-between px-2 py-1.5 rounded-lg bg-surface-base/40 border border-fg/[0.03] text-xs"
                  >
                    <div className="flex items-center gap-2">
                      {/* Type icon */}
                      {entry.typeOfDevice !== "pump" ? (
                        <Droplet className="h-3 w-3 text-status-info shrink-0" />
                      ) : (
                        <Zap className="h-3 w-3 text-data-alt shrink-0" />
                      )}

                      <div className="flex flex-col gap-0">
                        <span className="tabular-nums font-bold text-fg">
                          {entry.deviceId}
                        </span>
                        <span className="text-xs text-fg-subtle">
                          {entry.timestamp}
                        </span>
                      </div>
                    </div>

                    {/* State transition */}
                    <div className="flex items-center gap-1.5 shrink-0">
                      <span className="text-fg-subtle">→</span>
                      <span className={`px-1 py-0.5 rounded text-xs font-bold  ${
                        entry.requestedStatus === "open"
                          ? "bg-fg/10 text-fg"
                          : "border border-line-strong text-fg-muted"
                      }`}>
                        {entry.requestedStatus === "open" ? "ABR" : "CER"}
                      </span>
                      <span className="text-xs text-fg-subtle">
                        {COMMAND_LABEL[entry.commandStatus] ?? entry.commandStatus.toUpperCase()}
                      </span>

                      {/* F24c (D-M2-10): an unfinished command can be cancelled from here */}
                      {(entry.commandStatus === "pendiente_simulacion" || entry.commandStatus === "simulacion_exitosa") && (
                        <button
                          type="button"
                          onClick={() => cancelCommand(entry.commandId, entry.deviceId)}
                          aria-label={`Cancelar la orden de ${entry.deviceId}`}
                          className="ml-1 min-h-6 rounded border border-line-strong px-1.5 text-xs font-bold text-fg-muted hover:bg-surface-raised hover:text-fg"
                        >
                          Cancelar
                        </button>
                      )}

                      {/* Pressure delta (mca, real prior simulation) */}
                      {entry.deltaPMax != null && entry.deltaPMax < 0 && (
                        <span className="text-xs tabular-nums text-fg-muted ml-1">
                          Δ{entry.deltaPMax.toFixed(1)}
                        </span>
                      )}
                    </div>
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>
      </div>
    </ModulePanel>
  );
}
