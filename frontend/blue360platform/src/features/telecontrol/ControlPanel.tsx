"use client";

import React from "react";
import FloatingPanel from "@/components/scada/FloatingPanel";
import DeviceList from "./DeviceList";
import ValveControl from "./ValveControl";
import { useTelecontrol } from "@/hooks/useTelecontrol";
import { RotateCcw, History, ArrowRightLeft, Droplet, Zap } from "lucide-react";

// ──────────────────────────────────────────────────────────────────────
// Panel principal de Tele-Control Virtual (R7, R13, R16, R23)
// Integra DeviceList + ValveControl + Historial en FloatingPanel
// ──────────────────────────────────────────────────────────────────────

export default function ControlPanel() {
  const {
    dispositivos,
    isLoadingDispositivos,
    historial,
    impacto,
    telecontrolState,
    isOperando,
    selectedDeviceId,
    setSelectedDeviceId,
    operarDispositivo,
    aplicarCambio,
    revertirUltimo,
    cancelarOperacion,
  } = useTelecontrol();

  // Encontrar dispositivo seleccionado
  const selectedDevice = dispositivos.find((d) => d.id === selectedDeviceId) ?? null;

  return (
    <FloatingPanel
      title="Tele-Control Virtual"
      initialPosition={{ x: 60, y: 70 }}
      width={420}
      height={640}
    >
      <div className="flex flex-col h-full gap-0 overflow-hidden">

        {/* ═══════ SECCIÓN SUPERIOR: Lista de Dispositivos (60%) ═══════ */}
        <div className="flex-[0.6] min-h-0 flex flex-col overflow-hidden border-b border-white/5 pb-2">
          <div className="flex items-center justify-between px-1 mb-1.5 shrink-0">
            <span className="text-[9px] uppercase tracking-widest text-[#6B7280] font-bold">
              Dispositivos de Red
            </span>
            <span className="text-[9px] text-[#4B5563] font-mono">
              {dispositivos.filter((d) => d.estado === "open").length} activos / {dispositivos.length} total
            </span>
          </div>

          <DeviceList
            dispositivos={dispositivos}
            isLoading={isLoadingDispositivos}
            selectedDeviceId={selectedDeviceId}
            onSelectDevice={setSelectedDeviceId}
          />
        </div>

        {/* ═══════ SECCIÓN INFERIOR: Control + Historial (40%) ═══════ */}
        <div className="flex-[0.4] min-h-0 flex flex-col overflow-y-auto pt-2 scrollbar-thin scrollbar-thumb-white/10">
          
          {/* Panel de Control del Dispositivo Seleccionado */}
          {selectedDevice ? (
            <ValveControl
              dispositivo={selectedDevice}
              telecontrolState={telecontrolState}
              isOperando={isOperando}
              impacto={impacto}
              onOperar={operarDispositivo}
              onAplicar={aplicarCambio}
              onCancelar={cancelarOperacion}
            />
          ) : (
            <div className="flex flex-col items-center justify-center py-6 text-[#6B7280] gap-2">
              <ArrowRightLeft className="h-5 w-5 opacity-40" />
              <span className="text-[10px] text-center leading-relaxed">
                Seleccione un dispositivo de la lista<br />
                o haga clic en el mapa para operar
              </span>
            </div>
          )}

          {/* ─── Historial de Cambios ─── */}
          {historial.length > 0 && (
            <div className="mt-3 pt-2 border-t border-white/5">
              <div className="flex items-center justify-between px-1 mb-1.5">
                <div className="flex items-center gap-1.5">
                  <History className="h-3 w-3 text-[#6B7280]" />
                  <span className="text-[9px] uppercase tracking-widest text-[#6B7280] font-bold">
                    Historial Reciente
                  </span>
                </div>

                {/* Botón Revertir */}
                <button
                  type="button"
                  onClick={revertirUltimo}
                  className="flex items-center gap-1 px-2 py-1 rounded-md text-[8px] font-bold uppercase tracking-wide text-[#F59E0B] bg-[#F59E0B]/10 border border-[#F59E0B]/20 hover:bg-[#F59E0B]/20 transition-all cursor-pointer"
                >
                  <RotateCcw className="h-2.5 w-2.5" />
                  Revertir
                </button>
              </div>

              <div className="flex flex-col gap-0.5 max-h-[120px] overflow-y-auto scrollbar-thin scrollbar-thumb-white/10">
                {historial.map((entry) => (
                  <div
                    key={entry.id}
                    className="flex items-center justify-between px-2 py-1.5 rounded-lg bg-[#0A0E1A]/40 border border-white/[0.03] text-[9px]"
                  >
                    <div className="flex items-center gap-2">
                      {/* Icono de tipo */}
                      {entry.tipoDispositivo === "valve" ? (
                        <Droplet className="h-3 w-3 text-[#60A5FA] shrink-0" />
                      ) : (
                        <Zap className="h-3 w-3 text-[#A78BFA] shrink-0" />
                      )}

                      <div className="flex flex-col gap-0">
                        <span className="font-mono font-bold text-[#E5E7EB]">
                          {entry.dispositivoId}
                        </span>
                        <span className="text-[8px] text-[#6B7280]">
                          {entry.timestamp}
                        </span>
                      </div>
                    </div>

                    {/* Transición de estado */}
                    <div className="flex items-center gap-1.5 shrink-0">
                      <span className={`px-1 py-0.5 rounded text-[7px] font-bold uppercase ${
                        entry.estadoAnterior === "open"
                          ? "bg-[#10B981]/10 text-[#10B981]"
                          : "bg-[#EF4444]/10 text-[#EF4444]"
                      }`}>
                        {entry.estadoAnterior === "open" ? "ABR" : "CER"}
                      </span>
                      <span className="text-[#6B7280]">→</span>
                      <span className={`px-1 py-0.5 rounded text-[7px] font-bold uppercase ${
                        entry.estadoNuevo === "open"
                          ? "bg-[#10B981]/10 text-[#10B981]"
                          : "bg-[#EF4444]/10 text-[#EF4444]"
                      }`}>
                        {entry.estadoNuevo === "open" ? "ABR" : "CER"}
                      </span>

                      {/* Delta de presión */}
                      {entry.deltaPMax > 0 && (
                        <span className="text-[8px] font-mono text-[#9CA3AF] ml-1">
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
    </FloatingPanel>
  );
}
