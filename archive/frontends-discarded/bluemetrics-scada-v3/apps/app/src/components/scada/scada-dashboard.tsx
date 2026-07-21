"use client";

import React, { useState, useEffect, useMemo, useCallback } from "react";
import { useAtomValue } from "jotai";
import { useWebSocket } from "src/hooks/useWebSocket";
import { useAnomalias } from "src/hooks/useAnomalias";
import { useForecast } from "src/hooks/useForecast";
import { useSimulacion } from "src/hooks/useSimulacion";
import { useScadaStore } from "src/store/scadaStore";
import { stagingModelDerivedAtom, selectedFeaturesDerivedAtom } from "src/state/derived-branch-state";
import { ScadaChart } from "./forecast-chart";
import { operarValvula, aprobarComando, rechazarComando, fetchTelemetriaFusion } from "src/lib-v2/api/endpoints";
import type { ComandoScada, TelemetriaFusion } from "src/types/hydraulic";

export function ScadaDashboard() {
  const [activeTab, setActiveTab] = useState<"monitoreo" | "alertas" | "telecontrol" | "escenarios" | "calibracion">("monitoreo");
  const selectedFeatures = useAtomValue(selectedFeaturesDerivedAtom);
  const selectNode = useScadaStore((s) => s.selectedNodeId);
  const selectNodeFn = useScadaStore((s) => s.selectNode);

  // Sincronizar selección de Jotai (mapa) con store Zustand del SCADA
  useEffect(() => {
    if (selectedFeatures.length === 1) {
      selectNodeFn(selectedFeatures[0].id);
    }
  }, [selectedFeatures, selectNodeFn]);

  const selectedNodeId = selectNode;

  // 1. Live WebSocket Sync
  const { isConnected, lastMessage } = useWebSocket();

  // 2. STUMPY Anomalies
  const { alertas, loading: loadingAlertas, error: errorAlertas, refetch: refetchAlertas, reconocer } = useAnomalias({
    municipioId: 1,
    tipo: "presion_baja",
  });

  // 3. Live Telemetry
  const [telemetry, setTelemetry] = useState<TelemetriaFusion[] | null>(null);
  const [loadingTelemetry, setLoadingTelemetry] = useState(false);

  useEffect(() => {
    if (selectedNodeId) {
      setLoadingTelemetry(true);
      fetchTelemetriaFusion(selectedNodeId, 1)
        .then((data) => {
          setTelemetry(data);
          setLoadingTelemetry(false);
        })
        .catch((err) => {
          console.error("[SCADA] Error cargando telemetría fusionada:", err);
          setTelemetry(null);
          setLoadingTelemetry(false);
        });
    } else {
      setTelemetry(null);
    }
  }, [selectedNodeId]);

  // 4. Telecontrol
  const [comandos, setComandos] = useState<ComandoScada[]>([]);
  const [loadingComandos, setLoadingComandos] = useState(false);
  const [telecontrolError, setTelecontrolError] = useState<string | null>(null);
  const [operatingValves, setOperatingValves] = useState<Record<string, boolean>>({});

  const hydraulicModel = useAtomValue(stagingModelDerivedAtom);
  const valvesInModel = useMemo(() => {
    return Array.from(hydraulicModel.assets.values()).filter((asset) => asset.type === "valve");
  }, [hydraulicModel]);

  const loadComandosList = useCallback(async () => {
    setLoadingComandos(true);
    try {
      const data = await require("src/lib-v2/api/endpoints").listarComandos("cerete");
      setComandos(data);
    } catch (err) {
      console.error("[SCADA] Error cargando comandos:", err);
    } finally {
      setLoadingComandos(false);
    }
  }, []);

  useEffect(() => {
    loadComandosList();
  }, [loadComandosList]);

  useEffect(() => {
    if (lastMessage) {
      loadComandosList();
      refetchAlertas();
    }
  }, [lastMessage, loadComandosList, refetchAlertas]);

  const handleOperarValvula = async (valveId: string, currentStatus: "open" | "closed") => {
    const targetStatus = currentStatus === "open" ? "closed" : "open";
    setOperatingValves((prev) => ({ ...prev, [valveId]: true }));
    setTelecontrolError(null);

    try {
      await operarValvula(valveId, targetStatus, "cerete");
      await loadComandosList();
    } catch (err) {
      setTelecontrolError(err instanceof Error ? err.message : "Error al operar la válvula");
    } finally {
      setOperatingValves((prev) => ({ ...prev, [valveId]: false }));
    }
  };

  const handleAprobarComando = async (comandoId: number) => {
    setTelecontrolError(null);
    try {
      await aprobarComando(comandoId);
      await loadComandosList();
    } catch (err) {
      setTelecontrolError(err instanceof Error ? err.message : "Error al aprobar comando");
    }
  };

  const handleRechazarComando = async (comandoId: number) => {
    const motivo = prompt("Ingrese el motivo técnico del rechazo de la maniobra:");
    if (!motivo) return;
    setTelecontrolError(null);
    try {
      await rechazarComando(comandoId, motivo);
      await loadComandosList();
    } catch (err) {
      setTelecontrolError(err instanceof Error ? err.message : "Error al rechazar comando");
    }
  };

  // 5. What-If Scenarios
  const { phase: simPhase, activeEscenario, simular, crear: crearEscenarioState } = useSimulacion();
  const [nuevoEscenarioNombre, setNuevoEscenarioNombre] = useState("");
  const [nuevoEscenarioDesc, setNuevoEscenarioDesc] = useState("");

  const handleCrearSimularEscenario = async () => {
    if (!nuevoEscenarioNombre) return;
    try {
      const id = await crearEscenarioState(nuevoEscenarioNombre, nuevoEscenarioDesc, "cerete", [
        {
          tipo: "cerrar_valvula",
          elemento_id: selectedNodeId || "V-12",
          parametros: {},
          descripcion: "Cierre operativo solicitado desde el HMI",
        },
      ]);
      if (id) {
        await simular(id);
      }
    } catch (err) {
      console.error("[SCADA] Error en simulación What-If:", err);
    }
  };

  // 6. Calibraciónmock
  const [isCalibrating, setIsCalibrating] = useState(false);
  const [calibrationLogs, setCalibrationLogs] = useState<string[]>([]);
  const startCalibration = () => {
    setIsCalibrating(true);
    setCalibrationLogs(["[CALIBRACION] Iniciando Algoritmo Genético...", "[CALIBRACION] Población inicial: 100 cromosomas", "[CALIBRACION] Evaluando fitness inicial..."]);

    const interval = setInterval(() => {
      setCalibrationLogs((prev) => {
        const nextGen = prev.length - 2;
        if (nextGen >= 10) {
          clearInterval(interval);
          setIsCalibrating(false);
          return [...prev, `[CALIBRACION] Generación ${nextGen} → Fitness: 98.4% (Convergencia alcanzada)`, "[CALIBRACION] Calibración automática completada exitosamente."];
        }
        return [...prev, `[CALIBRACION] Generación ${nextGen} → Fitness: ${(90 + nextGen * 0.9).toFixed(1)}% (Calculando...)`];
      });
    }, 1500);
  };

  return (
    <div className="flex flex-col h-full bg-white text-slate-800 font-sans border-t border-gray-200 relative">
      
      {/* Header bar */}
      <div className="flex items-center justify-between px-6 py-2 bg-gray-50 border-b border-gray-200 flex-shrink-0">
        <div className="flex items-center gap-4">
          <span className="text-xs font-bold uppercase tracking-wider text-slate-700">Hub SCADA & Gemelo Digital</span>
          <div className="flex items-center gap-2 px-2.5 py-0.5 bg-white border border-gray-200 rounded-full">
            <span className={`w-2 h-2 border border-white rounded-full ${isConnected ? "bg-emerald-500" : "bg-red-400"}`} />
            <span className="text-[10px] font-bold text-slate-500 uppercase tracking-wide">
              {isConnected ? "En Línea" : "Desconectado"}
            </span>
          </div>
        </div>

        {/* Custom Tab selectors */}
        <div className="flex gap-x-2">
          {(["monitoreo", "alertas", "telecontrol", "escenarios", "calibracion"] as const).map((tab) => (
            <button
              key={tab}
              onClick={() => setActiveTab(tab)}
              className={`px-3 py-1.5 text-xs font-semibold rounded-md border transition-all duration-150 active:scale-[0.98] ${
                activeTab === tab
                  ? "bg-slate-100 border-slate-300 text-slate-800 font-bold"
                  : "bg-white border-gray-200 text-slate-500 hover:text-slate-850 hover:bg-gray-50"
              }`}
            >
              {tab === "monitoreo" && "📊 Live Telemetría"}
              {tab === "alertas" && `⚠️ Alertas STUMPY (${alertas.length})`}
              {tab === "telecontrol" && `🎮 Telecontrol Válvulas`}
              {tab === "escenarios" && "🔮 Simulación What-If"}
              {tab === "calibracion" && "🧬 Calibración GA"}
            </button>
          ))}
        </div>
      </div>

      {/* Main workspace section */}
      <div className="flex-1 min-h-0 overflow-y-auto p-4 bg-white">
        {activeTab === "monitoreo" && (
          <div className="grid grid-cols-1 lg:grid-cols-3 gap-4 h-full min-h-0">
            {/* Column 1: Details */}
            <div className="bg-gray-50 border border-gray-200 rounded-xl p-4 flex flex-col justify-between">
              <div>
                <h3 className="text-xs font-bold text-slate-700 uppercase tracking-wider mb-3 border-b border-gray-200 pb-1.5">
                  Sensor Seleccionado
                </h3>
                {selectedNodeId ? (
                  <div className="space-y-3">
                    <div className="flex justify-between items-center bg-white p-2.5 rounded-lg border border-gray-200">
                      <span className="text-xs text-slate-500 font-medium">ID Nodo</span>
                      <span className="text-xs font-mono font-bold text-sky-600">{selectedNodeId}</span>
                    </div>

                    <div className="grid grid-cols-2 gap-3">
                      <div className="bg-white p-2.5 rounded-lg border border-gray-200">
                        <span className="block text-[10px] text-slate-400 font-bold uppercase mb-0.5">SCADA Física</span>
                        <span className="text-base font-extrabold text-emerald-600">
                          {telemetry && telemetry[0]?.presion_medida !== null
                            ? `${telemetry[0].presion_medida.toFixed(2)} mca`
                            : "N/D"}
                        </span>
                      </div>
                      <div className="bg-white p-2.5 rounded-lg border border-gray-200">
                        <span className="block text-[10px] text-slate-400 font-bold uppercase mb-0.5">Gemelo Digital</span>
                        <span className="text-base font-extrabold text-amber-500">
                          {telemetry && telemetry[0]?.presion_simulada !== null
                            ? `${telemetry[0].presion_simulada.toFixed(2)} mca`
                            : "N/D"}
                        </span>
                      </div>
                    </div>
                  </div>
                ) : (
                  <div className="text-xs text-slate-400 text-center py-8 bg-white border border-dashed border-gray-300 rounded-xl">
                    Seleccione un nodo en el mapa para cargar telemetría
                  </div>
                )}
              </div>

              <div className="bg-sky-50 border border-sky-100 rounded-lg p-3 mt-4 text-[11px] text-sky-850 leading-relaxed">
                <h4 className="font-bold uppercase mb-0.5">Fusión Hidráulica</h4>
                Sincronización en tiempo real del SCADA físico contra el modelo hidráulico de epanet-js para la calibración del coeficiente del sistema.
              </div>
            </div>

            {/* Column 2: ECharts */}
            <div className="bg-white border border-gray-200 rounded-xl p-4 lg:col-span-2 flex flex-col justify-between">
              <h3 className="text-xs font-bold text-slate-700 uppercase tracking-wider mb-2 flex justify-between">
                <span>Historial de Presión</span>
                {selectedNodeId && <span className="text-xs text-sky-600 font-mono">{selectedNodeId}</span>}
              </h3>
              <div className="flex-1 min-h-0">
                {selectedNodeId ? (
                  loadingTelemetry ? (
                    <div className="text-slate-400 text-xs text-center py-16">Sincronizando telemetría...</div>
                  ) : (
                    <ScadaChart telemetry={telemetry} mode="telemetry" height={200} />
                  )
                ) : (
                  <div className="text-slate-400 text-xs text-center py-16">Haga clic en un nodo del mapa para ver el gráfico de presión</div>
                )}
              </div>
            </div>
          </div>
        )}

        {activeTab === "alertas" && (
          <div className="bg-white border border-gray-200 rounded-xl p-4">
            <h3 className="text-xs font-bold text-slate-700 uppercase tracking-wider mb-3 border-b border-gray-200 pb-1.5">
              Alertas de Fugas Matrix Profile (STUMPY)
            </h3>
            
            {loadingAlertas ? (
              <div className="text-slate-400 text-xs text-center py-8">Analizando discordancias en Matrix Profile...</div>
            ) : errorAlertas ? (
              <div className="text-red-500 text-xs text-center py-8">Error: {errorAlertas}</div>
            ) : alertas.length === 0 ? (
              <div className="text-slate-500 text-xs text-center py-8 bg-gray-50 rounded-lg border border-dashed border-gray-200">
                No hay anomalías activas detectadas por Matrix Profile
              </div>
            ) : (
              <div className="overflow-x-auto border border-gray-250 rounded-lg">
                <table className="w-full text-left border-collapse text-xs">
                  <thead>
                    <tr className="bg-gray-50 border-b border-gray-200 text-slate-600 uppercase tracking-wider text-[10px] font-bold">
                      <th className="py-2 px-3">Nodo ID</th>
                      <th className="py-2 px-3">Detalle Anomalía</th>
                      <th className="py-2 px-3">Severidad</th>
                      <th className="py-2 px-3">Score Discord</th>
                      <th className="py-2 px-3">Instante Detección</th>
                      <th className="py-2 px-3 text-right">Acción</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-gray-200">
                    {alertas.map((a) => (
                      <tr key={a.id} className="hover:bg-gray-55/60 transition duration-100">
                        <td className="py-2.5 px-3 font-mono font-bold text-sky-600">{a.nodo_id}</td>
                        <td className="py-2.5 px-3 text-slate-700">{a.descripcion}</td>
                        <td className="py-2.5 px-3">
                          <span className={`px-2 py-0.5 rounded text-[9px] font-bold uppercase tracking-wider ${
                            a.severidad === "alta" ? "bg-red-50 text-red-600 border border-red-100" : "bg-amber-50 text-amber-600 border border-amber-100"
                          }`}>
                            {a.severidad}
                          </span>
                        </td>
                        <td className="py-2.5 px-3 font-mono font-semibold text-slate-500">
                          {(a.discord_score * 100).toFixed(1)}%
                        </td>
                        <td className="py-2.5 px-3 text-slate-500">
                          {new Date(a.creada_en).toLocaleString("es-CO", { dateStyle: "short", timeStyle: "short" })}
                        </td>
                        <td className="py-2.5 px-3 text-right">
                          <button
                            onClick={() => reconocer(a.id)}
                            className="px-2.5 py-1 bg-slate-100 hover:bg-slate-200 text-slate-800 border border-gray-300 rounded font-semibold transition text-[10px] active:scale-[0.98] cursor-pointer"
                          >
                            Reconocer
                          </button>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        )}

        {activeTab === "telecontrol" && (
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
            {/* Left Col */}
            <div className="bg-gray-50 border border-gray-200 rounded-xl p-4">
              <h3 className="text-xs font-bold text-slate-700 uppercase tracking-wider mb-3 border-b border-gray-200 pb-1.5">
                Válvulas en Operación SCADA
              </h3>

              {telecontrolError && (
                <div className="mb-3 p-2.5 bg-red-50 border border-red-100 rounded-lg text-red-600 text-xs">
                  {telecontrolError}
                </div>
              )}

              {valvesInModel.length === 0 ? (
                <div className="text-slate-400 text-xs text-center py-8 bg-white border border-dashed border-gray-300 rounded-xl">
                  Ninguna válvula disponible en el modelo activo. Dibuja una válvula en el mapa para controlarla.
                </div>
              ) : (
                <div className="space-y-2">
                  {valvesInModel.map((v) => {
                    const isOperating = operatingValves[v.id];
                    const latestCmd = comandos.find((c) => c.valvula_id === v.id);
                    const status = latestCmd?.estado === "ejecutado" ? latestCmd.estado_solicitado : "open";

                    return (
                      <div key={v.id} className="flex items-center justify-between p-3 bg-white border border-gray-200 rounded-lg hover:border-gray-300 transition duration-150">
                        <div className="flex flex-col">
                          <span className="text-xs font-mono font-bold text-sky-600">{v.label || v.id}</span>
                          <span className="text-[10px] text-slate-500 mt-0.5">
                            FÍSICO:{" "}
                            <strong className={status === "open" ? "text-emerald-600" : "text-red-500"}>
                              {status === "open" ? "ABIERTA" : "CERRADA"}
                            </strong>
                          </span>
                        </div>

                        <button
                          onClick={() => handleOperarValvula(v.id, status as any)}
                          disabled={isOperating}
                          className={`px-3 py-1.5 rounded text-xs font-bold border transition duration-150 active:scale-[0.98] cursor-pointer ${
                            status === "open"
                              ? "bg-red-50 border-red-200 text-red-600 hover:bg-red-100"
                              : "bg-emerald-50 border-emerald-200 text-emerald-600 hover:bg-emerald-100"
                          }`}
                        >
                          {isOperating ? "Encolando..." : status === "open" ? "Cerrar Válvula" : "Abrir Válvula"}
                        </button>
                      </div>
                    );
                  })}
                </div>
              )}
            </div>

            {/* Right Col */}
            <div className="bg-white border border-gray-200 rounded-xl p-4">
              <div className="flex justify-between items-center mb-3 border-b border-gray-200 pb-1.5">
                <h3 className="text-xs font-bold text-slate-700 uppercase tracking-wider">
                  Cola de Comandos HMI & Aprobación Dual
                </h3>
                <button
                  onClick={loadComandosList}
                  className="px-2 py-0.5 bg-gray-100 hover:bg-gray-200 border border-gray-300 text-slate-600 rounded text-[10px] font-bold cursor-pointer"
                >
                  Refrescar ↻
                </button>
              </div>

              {loadingComandos && comandos.length === 0 ? (
                <div className="text-slate-400 text-xs text-center py-8">Cargando cola de comandos...</div>
              ) : comandos.length === 0 ? (
                <div className="text-slate-500 text-xs text-center py-8 bg-gray-50 border border-dashed border-gray-200 rounded-xl">
                  No hay maniobras en cola
                </div>
              ) : (
                <div className="space-y-3 max-h-[220px] overflow-y-auto pr-1">
                  {comandos.map((cmd) => (
                    <div
                      key={cmd.id}
                      className={`p-3 bg-gray-50 border rounded-lg flex flex-col gap-2 ${
                        cmd.riesgo_alto ? "border-red-200 bg-red-50/20" : "border-gray-200"
                      }`}
                    >
                      <div className="flex justify-between items-center">
                        <span className="text-[11px] font-mono font-bold text-sky-600">
                          #{cmd.id} Válvula {cmd.valvula_id} → {cmd.estado_solicitado.toUpperCase()}
                        </span>
                        <span className={`px-2 py-0.5 rounded text-[9px] font-bold uppercase tracking-wider border ${
                          cmd.estado === "ejecutado" ? "bg-emerald-50 text-emerald-600 border-emerald-100" :
                          cmd.estado === "pendiente_aprobacion" || cmd.estado === "simulacion_exitosa" ? "bg-sky-50 text-sky-600 border-sky-100" :
                          "bg-amber-50 text-amber-600 border-amber-100"
                        }`}>
                          {cmd.estado.replace("_", " ")}
                        </span>
                      </div>

                      {cmd.simulacion_previa && (
                        <div className="bg-white p-2 border border-gray-200 rounded text-[10px] grid grid-cols-3 gap-2">
                          <div>
                            <span className="block text-slate-400 font-bold uppercase text-[8px]">Nodos Afectados</span>
                            <span className="font-semibold text-slate-700">{cmd.simulacion_previa.nodos_afectados}</span>
                          </div>
                          <div>
                            <span className="block text-slate-400 font-bold uppercase text-[8px]">Nodos Críticos</span>
                            <span className={`font-semibold ${cmd.simulacion_previa.nodos_criticos > 0 ? "text-red-500 font-bold" : "text-slate-700"}`}>
                              {cmd.simulacion_previa.nodos_criticos}
                            </span>
                          </div>
                          <div>
                            <span className="block text-slate-400 font-bold uppercase text-[8px]">Caída Máxima</span>
                            <span className="font-semibold text-slate-700">{cmd.simulacion_previa.delta_min_mca.toFixed(2)} mca</span>
                          </div>
                        </div>
                      )}

                      {cmd.estado === "simulacion_exitosa" && (
                        <div className="flex gap-2 mt-1">
                          <button
                            onClick={() => handleRechazarComando(cmd.id)}
                            className="flex-1 py-1 bg-red-50 hover:bg-red-100 border border-red-200 text-red-600 font-bold rounded text-[10px] transition cursor-pointer"
                          >
                            Rechazar
                          </button>
                          <button
                            onClick={() => handleAprobarComando(cmd.id)}
                            className="flex-1 py-1 bg-emerald-50 hover:bg-emerald-100 border border-emerald-200 text-emerald-600 font-bold rounded text-[10px] transition cursor-pointer"
                          >
                            Aprobar y Ejecutar
                          </button>
                        </div>
                      )}

                      <span className="text-[9px] text-slate-400 font-mono">
                        Instante: {new Date(cmd.creado_en).toLocaleTimeString("es-CO")}
                      </span>
                    </div>
                  ))}
                </div>
              )}
            </div>
          </div>
        )}

        {activeTab === "escenarios" && (
          <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
            {/* Scenario Builder */}
            <div className="bg-gray-50 border border-gray-200 rounded-xl p-4 flex flex-col justify-between">
              <div className="space-y-3">
                <h3 className="text-xs font-bold text-slate-700 uppercase tracking-wider mb-2 border-b border-gray-200 pb-1">
                  Crear Escenario What-If
                </h3>
                
                <div>
                  <label className="block text-[10px] font-bold text-slate-500 uppercase mb-1">Nombre del Escenario</label>
                  <input
                    type="text"
                    value={nuevoEscenarioNombre}
                    onChange={(e) => setNuevoEscenarioNombre(e.target.value)}
                    placeholder="Ej. Corte de Servicio V-12"
                    className="block w-full px-2.5 py-1.5 bg-white border border-gray-300 rounded text-slate-800 placeholder-slate-400 focus:outline-none focus:ring-1 focus:ring-sky-500 text-xs"
                  />
                </div>

                <div>
                  <label className="block text-[10px] font-bold text-slate-500 uppercase mb-1">Descripción</label>
                  <textarea
                    value={nuevoEscenarioDesc}
                    onChange={(e) => setNuevoEscenarioDesc(e.target.value)}
                    placeholder="Analizar caída de presiones periféricas..."
                    rows={2}
                    className="block w-full px-2.5 py-1.5 bg-white border border-gray-300 rounded text-slate-800 placeholder-slate-400 focus:outline-none focus:ring-1 focus:ring-sky-500 text-xs resize-none"
                  />
                </div>

                <div className="bg-white p-2.5 border border-gray-200 rounded-lg text-[10px] space-y-0.5">
                  <span className="block text-slate-400 font-bold uppercase text-[8px] mb-0.5">Acción Programada</span>
                  <div className="flex justify-between">
                    <span className="text-slate-500">Modificar:</span>
                    <strong className="text-amber-600 font-semibold">Cerrar Válvula</strong>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-slate-500">ID Elemento:</span>
                    <strong className="text-sky-600 font-mono">{selectedNodeId || "V-12"}</strong>
                  </div>
                </div>
              </div>

              <button
                onClick={handleCrearSimularEscenario}
                disabled={simPhase === "simulating" || simPhase === "polling" || !nuevoEscenarioNombre}
                className="w-full mt-4 py-2 bg-sky-600 hover:bg-sky-500 text-white font-bold rounded transition text-xs disabled:opacity-50 flex items-center justify-center gap-1.5 cursor-pointer active:scale-[0.98]"
              >
                {simPhase === "simulating" || simPhase === "polling" ? (
                  <>
                    <div className="w-3.5 h-3.5 border-2 border-white border-t-transparent rounded-full animate-spin" />
                    <span>Simulando en Celery...</span>
                  </>
                ) : (
                  "Iniciar Simulación What-If"
                )}
              </button>
            </div>

            {/* Scenario detailed results */}
            <div className="bg-white border border-gray-200 rounded-xl p-4 lg:col-span-2 flex flex-col justify-between">
              <h3 className="text-xs font-bold text-slate-700 uppercase tracking-wider mb-2 border-b border-gray-200 pb-1">
                Resultados Vulnerabilidad Hidráulica
              </h3>

              <div className="flex-1 min-h-0 flex items-center justify-center">
                {activeEscenario ? (
                  <div className="w-full space-y-3">
                    <div className="flex justify-between items-center bg-gray-50 p-2.5 border border-gray-200 rounded-lg">
                      <div>
                        <span className="block text-[9px] text-slate-450 uppercase font-bold">Escenario</span>
                        <strong className="text-xs text-sky-600">{activeEscenario.nombre}</strong>
                      </div>
                      <span className="px-2 py-0.5 bg-emerald-50 text-emerald-600 border border-emerald-100 rounded font-bold text-[9px] uppercase">
                        {activeEscenario.estado}
                      </span>
                    </div>

                    {activeEscenario.resumen_resultados && (
                      <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
                        <div className="bg-white p-2.5 border border-gray-200 rounded-lg">
                          <span className="block text-[9px] text-slate-400 font-bold uppercase mb-0.5">Nodos OK</span>
                          <span className="text-base font-extrabold text-emerald-600">{activeEscenario.resumen_resultados.nodos_mejoran_verde}</span>
                        </div>
                        <div className="bg-white p-2.5 border border-gray-200 rounded-lg">
                          <span className="block text-[9px] text-slate-400 font-bold uppercase mb-0.5">Leve</span>
                          <span className="text-base font-extrabold text-amber-500">{activeEscenario.resumen_resultados.nodos_leve_amarillo}</span>
                        </div>
                        <div className="bg-white p-2.5 border border-gray-200 rounded-lg">
                          <span className="block text-[9px] text-slate-400 font-bold uppercase mb-0.5">Críticos</span>
                          <span className="text-base font-extrabold text-red-500">{activeEscenario.resumen_resultados.nodos_criticos_rojo}</span>
                        </div>
                        <div className="bg-white p-2.5 border border-gray-200 rounded-lg">
                          <span className="block text-[9px] text-slate-400 font-bold uppercase mb-0.5">Delta Prom.</span>
                          <span className="text-base font-extrabold text-sky-600">{activeEscenario.resumen_resultados.delta_promedio_mca?.toFixed(2)} mca</span>
                        </div>
                      </div>
                    )}

                    <div className="p-2.5 bg-sky-50 border border-sky-100 rounded-lg text-sky-850 text-[11px] leading-relaxed">
                      💡 El mapa del editor se ha coloreado dinámicamente con un semáforo de diferencia de presiones (Delta Presión MCA).
                    </div>
                  </div>
                ) : (
                  <div className="text-slate-400 text-xs text-center py-10">
                    Cree y simule un escenario What-If para evaluar la caída de presiones en la red.
                  </div>
                )}
              </div>
            </div>
          </div>
        )}

        {activeTab === "calibracion" && (
          <div className="bg-white border border-gray-200 rounded-xl p-4 flex flex-col justify-between">
            <div>
              <h3 className="text-xs font-bold text-slate-700 uppercase tracking-wider mb-3 border-b border-gray-200 pb-1.5 flex justify-between">
                <span>Calibración de Rugosidades vía Algoritmo Genético</span>
                {isCalibrating && (
                  <div className="flex items-center gap-1.5 text-[10px] text-emerald-600 font-bold">
                    <div className="w-1.5 h-1.5 rounded-full bg-emerald-500 animate-ping" />
                    <span>Evolucionando Cromosomas...</span>
                  </div>
                )}
              </h3>

              <div className="space-y-3">
                <p className="text-xs text-slate-500 leading-relaxed">
                  Lanza optimización evolutiva en Celery para aproximar los coeficientes de rugosidad de Hazen-Williams minimizando la desviación RMSE de presiones.
                </p>

                {calibrationLogs.length > 0 && (
                  <div className="bg-gray-50 border border-gray-200 rounded-lg p-3.5 font-mono text-[10px] text-slate-600 space-y-1 h-[140px] overflow-y-auto">
                    {calibrationLogs.map((log, idx) => (
                      <div key={idx} className={log.includes("Fitness: 98") ? "text-emerald-600 font-bold" : ""}>{log}</div>
                    ))}
                  </div>
                )}
              </div>
            </div>

            <button
              onClick={startCalibration}
              disabled={isCalibrating}
              className="mt-4 py-2 px-4 bg-sky-600 hover:bg-sky-500 text-white font-bold rounded transition text-xs disabled:opacity-50 uppercase tracking-wider self-start cursor-pointer active:scale-[0.98]"
            >
              🧬 Lanzar Calibración evolutiva
            </button>
          </div>
        )}
      </div>
    </div>
  );
}
export default ScadaDashboard;
