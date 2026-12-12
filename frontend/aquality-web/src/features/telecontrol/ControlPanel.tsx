// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"use client";

import React from "react";
import ModulePanel from "@/components/layout/ModulePanel";
import DeviceList from "./DeviceList";
import ValveControl from "./ValveControl";
import { useTelecontrol } from "@/hooks/useTelecontrol";
import { useMapStore } from "@/store/mapStore";
import { useRedes } from "@/hooks/useRedes";
import { RotateCcw, History, ArrowRightLeft, Droplet, Zap } from "lucide-react";

// ──────────────────────────────────────────────────────────────────────
// Panel principal de Tele-Control Virtual (R7, R13, R16, R23)
// Integra DeviceList + ValveControl + Historial en ModulePanel
// ──────────────────────────────────────────────────────────────────────

const ETIQUETA_COMANDO: Record<string, string> = {
  pendiente_simulacion: "SIMULANDO",
  simulacion_exitosa: "LISTO",
  ejecutado: "EJECUTADO",
  rechazado: "RECHAZADO",
  simulacion_fallida: "FALLÓ",
};

export default function ControlPanel() {
  const networkId = useMapStore((s) => s.selectedNetworkId);
  const { data: redes } = useRedes();
  // Mismo criterio que la TopBar: sin selección explícita se muestra la red 1
  const red = redes?.find((r) => r.id === (networkId ?? 1)) ?? null;

  const {
    dispositivos,
    isLoadingDispositivos,
    historial,
    cancelarComando,
    impacto,
    errorMensaje,
    errorCarga,
    telecontrolState,
    isOperando,
    selectedDeviceId,
    setSelectedDeviceId,
    operarDispositivo,
    aplicarCambio,
    revertirUltimo,
    cancelarOperacion,
  } = useTelecontrol(red?.id ?? null, red?.codigo ?? null);

  // Encontrar dispositivo seleccionado
  const selectedDevice = dispositivos.find((d) => d.id === selectedDeviceId) ?? null;

  return (
    <ModulePanel
      title="Telecontrol"
      initialPosition={{ x: 60, y: 70 }}
      width={420}
      height={640}
    >
      <div className="flex flex-col h-full gap-0 overflow-hidden">

        {/* ═══════ SECCIÓN SUPERIOR: Lista de Dispositivos (60%) ═══════ */}
        <div className="flex-[0.6] min-h-0 flex flex-col overflow-hidden border-b border-fg/5 pb-2">
          <div className="flex items-center justify-between px-1 mb-1.5 shrink-0">
            <span className="text-xs text-fg-subtle font-bold">
              Dispositivos de Red
            </span>
            <span className="text-xs text-fg-subtle tabular-nums">
              {dispositivos.filter((d) => d.estado === "open").length} activos / {dispositivos.length} total
            </span>
          </div>

          {!red && (
            <div className="px-2 py-3 text-xs text-fg-subtle">Seleccione una red para ver sus dispositivos.</div>
          )}
          {errorCarga && (
            <div className="mx-1 mb-1.5 px-2 py-1.5 rounded-md text-xs text-status-alarm bg-status-alarm/10 border border-status-alarm/20" role="alert">
              {errorCarga}
            </div>
          )}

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
              errorMensaje={errorMensaje}
              onOperar={operarDispositivo}
              onAplicar={aplicarCambio}
              onCancelar={cancelarOperacion}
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

          {/* ─── Historial de Cambios ─── */}
          {historial.length > 0 && (
            <div className="mt-3 pt-2 border-t border-fg/5">
              <div className="flex items-center justify-between px-1 mb-1.5">
                <div className="flex items-center gap-1.5">
                  <History className="h-3 w-3 text-fg-subtle" />
                  <span className="text-xs text-fg-subtle font-bold">
                    Comandos registrados
                  </span>
                </div>

                {/* Botón Revertir */}
                <button
                  type="button"
                  onClick={revertirUltimo}
                  className="flex items-center gap-1 px-2 py-1 rounded-md text-xs font-bold text-fg-muted border border-line-strong hover:bg-surface-raised hover:text-fg transition-all cursor-pointer"
                >
                  <RotateCcw className="h-2.5 w-2.5" />
                  Revertir
                </button>
              </div>

              <div
                // Lista con desplazamiento: alcanzable con el teclado (axe: scrollable-region-focusable)
                role="region"
                aria-label="Comandos registrados"
                tabIndex={0}
                className="flex flex-col gap-0.5 max-h-[120px] overflow-y-auto scrollbar-thin scrollbar-thumb-white/10 rounded-md focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring"
              >
                {historial.map((entry) => (
                  <div
                    key={entry.id}
                    className="flex items-center justify-between px-2 py-1.5 rounded-lg bg-surface-base/40 border border-fg/[0.03] text-xs"
                  >
                    <div className="flex items-center gap-2">
                      {/* Icono de tipo */}
                      {entry.tipoDispositivo !== "pump" ? (
                        <Droplet className="h-3 w-3 text-status-info shrink-0" />
                      ) : (
                        <Zap className="h-3 w-3 text-data-alt shrink-0" />
                      )}

                      <div className="flex flex-col gap-0">
                        <span className="tabular-nums font-bold text-fg">
                          {entry.dispositivoId}
                        </span>
                        <span className="text-xs text-fg-subtle">
                          {entry.timestamp}
                        </span>
                      </div>
                    </div>

                    {/* Transición de estado */}
                    <div className="flex items-center gap-1.5 shrink-0">
                      <span className="text-fg-subtle">→</span>
                      <span className={`px-1 py-0.5 rounded text-xs font-bold  ${
                        entry.estadoSolicitado === "open"
                          ? "bg-fg/10 text-fg"
                          : "border border-line-strong text-fg-muted"
                      }`}>
                        {entry.estadoSolicitado === "open" ? "ABR" : "CER"}
                      </span>
                      <span className="text-xs text-fg-subtle">
                        {ETIQUETA_COMANDO[entry.estadoComando] ?? entry.estadoComando.toUpperCase()}
                      </span>

                      {/* F24c (D-M2-10): una orden sin terminar se puede cancelar desde aquí */}
                      {(entry.estadoComando === "pendiente_simulacion" || entry.estadoComando === "simulacion_exitosa") && (
                        <button
                          type="button"
                          onClick={() => cancelarComando(entry.comandoId, entry.dispositivoId)}
                          aria-label={`Cancelar la orden de ${entry.dispositivoId}`}
                          className="ml-1 min-h-6 rounded border border-line-strong px-1.5 text-xs font-bold text-fg-muted hover:bg-surface-raised hover:text-fg"
                        >
                          Cancelar
                        </button>
                      )}

                      {/* Delta de presión (mca, simulación previa real) */}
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
