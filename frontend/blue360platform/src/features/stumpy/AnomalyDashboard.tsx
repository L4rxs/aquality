"use client";

import React, { useState } from "react";
import ModulePanel from "@/components/layout/ModulePanel";
import { useAnomalias, Anomalia } from "@/hooks/useAnomalias";
import AnomalyTable from "./AnomalyTable";
import MatrixProfileChart from "./MatrixProfileChart";
import { useMapInstanceStore } from "@/store/mapInstanceStore";
import { useMapStore } from "@/store/mapStore";
import maplibregl from "maplibre-gl";
import { AlertTriangle, AlertOctagon, Info, RefreshCw } from "lucide-react";

// Dashboard STUMPY (Anomalías) — Fase 4 (R13, R23)
export default function AnomalyDashboard() {
  const { data: anomalias = [], isLoading, isError, refetch } = useAnomalias();
  const [selectedNodoId, setSelectedNodoId] = useState<string>("N-101");
  const [isRefreshing, setIsRefreshing] = useState(false);

  // Stores globales de mapa
  const { mapInstance } = useMapInstanceStore();
  const { selectElement } = useMapStore();

  // Calcular contadores de severidad
  const counters = React.useMemo(() => {
    let alta = 0;
    let media = 0;
    let baja = 0;

    anomalias.forEach((a) => {
      if (a.severidad === "critical") alta++;
      else if (a.severidad === "warning") media++;
      else baja++;
    });

    return { alta, media, baja };
  }, [anomalias]);

  // Manejar refresco manual de la API
  const handleRefresh = async () => {
    setIsRefreshing(true);
    await refetch();
    setTimeout(() => setIsRefreshing(false), 500);
  };

  // Manejar selección de anomalía (Foco y GIS integrado - R13)
  const handleSelectAnomaly = (anomaly: Anomalia) => {
    console.log(`[BLUE360] Anomalía seleccionada: Nodo ${anomaly.nodo_id}, Score ${anomaly.discord_score}`);
    setSelectedNodoId(anomaly.nodo_id);

    // 1. Abrir PropertiesPanel de forma automática simulando la carga del nodo (Independiente del lienzo GIS)
    selectElement({
      id: anomaly.nodo_id,
      type: "nodo",
      properties: {
        id: anomaly.nodo_id,
        tipo: anomaly.tipo === "presion_baja" 
          ? "Baja Presión" 
          : anomaly.tipo === "rotura_probable" 
          ? "Rotura Probable" 
          : "Demanda Atípica",
        elevacion: 12.4 + (anomaly.id % 5) * 0.3, // Elevación realista
        demanda_base: 1.85 + (anomaly.id % 3) * 0.4, // Caudal simulado
        presion_actual: Math.max(12.5 - anomaly.discord_score * 0.7, 4.2), // Presión inversa al score de anomalía
      },
    });

    if (!mapInstance) {
      console.warn("[BLUE360] Instancia de mapa no disponible en mapInstanceStore. Vuelo omitido.");
      return;
    }

    // 2. Centrar mapa en la anomalía (flyTo - R13)
    mapInstance.flyTo({
      center: [anomaly.lon, anomaly.lat],
      zoom: 16,
      essential: true,
      duration: 1800, // Transición suave de 1.8 segundos
    });

    // 3. Resaltar nodo temporalmente con un marcador HTML pulsante de neón
    // Crear contenedor HTML para el marcador de alta visibilidad
    const pulseContainer = document.createElement("div");
    pulseContainer.className = "relative w-10 h-10 flex items-center justify-center pointer-events-none";

    // Onda expansiva de neón (ping)
    const wave = document.createElement("div");
    const severityColor = anomaly.severidad === "critical" ? "#FF4D4D" : anomaly.severidad === "warning" ? "#F2B233" : "#A8AFB7";
    wave.className = "absolute w-10 h-10 rounded-full border-2  opacity-75";
    wave.style.borderColor = severityColor;
    wave.style.backgroundColor = `${severityColor}1A`; // Opacidad 10%

    // Punto central incandescente
    const dot = document.createElement("div");
    dot.className = "w-4.5 h-4.5 rounded-full border-2 border-white ";
    dot.style.backgroundColor = severityColor;
    dot.style.boxShadow = `0 0 14px ${severityColor}, 0 0 4px ${severityColor}`;

    pulseContainer.appendChild(wave);
    pulseContainer.appendChild(dot);

    // Agregar marcador temporal al mapa
    const highlightMarker = new maplibregl.Marker({ element: pulseContainer })
      .setLngLat([anomaly.lon, anomaly.lat])
      .addTo(mapInstance);

    // Destruir el marcador de resaltado tras 5 segundos (resaltado temporal)
    setTimeout(() => {
      highlightMarker.remove();
    }, 5000);
  };

  return (
    <ModulePanel
      title="Anomalías"
      width={1050}
      height={580}
      initialPosition={{ x: 40, y: 70 }}
      className="border-fg/10"
    >
      <div className="flex flex-col gap-4 h-full">
        {/* Cabecera interna del Cockpit STUMPY */}
        <div className="flex flex-col sm:flex-row justify-between items-start sm:items-center gap-3 border-b border-fg/5 pb-3">
          <div>
            <h2 className="text-sm font-bold text-fg tracking-tight flex items-center gap-2">
              <span className="h-2 w-2 rounded-full bg-status-alarm animate-pulse"></span>
              Anomalías detectadas
            </h2>
            <p className="text-xs text-fg-muted mt-0.5">
              Transitorios de presión que se salen del patrón habitual de cada nodo.
            </p>
          </div>

          {/* Botón de recarga manual */}
          <button
            onClick={handleRefresh}
            disabled={isRefreshing}
            className="flex items-center gap-1.5 px-2.5 py-1 rounded bg-fg/5 hover:bg-fg/10 text-xs font-semibold text-fg-muted hover:text-fg border border-fg/5 disabled:opacity-50 transition-all select-none"
          >
            <RefreshCw className={`h-3 w-3 ${isRefreshing ? "animate-spin" : ""}`} />
            Actualizar
          </button>
        </div>

        {/* Bloque 1: Resumen de Contadores de Severidad */}
        <div className="grid grid-cols-3 gap-4 select-none">
          {/* Contador Alta */}
          <div className="bg-status-alarm/5 border border-status-alarm/15 rounded-lg px-4 py-2.5 flex items-center justify-between transition-all hover:bg-status-alarm/10 hover:border-status-alarm/25">
            <div className="flex items-center gap-3">
              <div className="p-1.5 rounded-lg bg-status-alarm/10 text-status-alarm">
                <AlertOctagon className="h-4.5 w-4.5" />
              </div>
              <div className="flex flex-col">
                <span className="text-xs font-bold text-fg-muted">Severidad Alta</span>
                <span className="text-xs text-status-alarm font-semibold mt-0.5">Críticas / Roturas</span>
              </div>
            </div>
            <span className="text-xl font-bold tabular-nums text-status-alarm tabular-nums">
              {isLoading ? "..." : counters.alta}
            </span>
          </div>

          {/* Contador Media */}
          <div className="bg-status-warning/5 border border-status-warning/15 rounded-lg px-4 py-2.5 flex items-center justify-between transition-all hover:bg-status-warning/10 hover:border-status-warning/25">
            <div className="flex items-center gap-3">
              <div className="p-1.5 rounded-lg bg-status-warning/10 text-status-warning">
                <AlertTriangle className="h-4.5 w-4.5" />
              </div>
              <div className="flex flex-col">
                <span className="text-xs font-bold text-fg-muted">Severidad Media</span>
                <span className="text-xs text-status-warning font-semibold mt-0.5">Desviación Demanda</span>
              </div>
            </div>
            <span className="text-xl font-bold tabular-nums text-status-warning tabular-nums">
              {isLoading ? "..." : counters.media}
            </span>
          </div>

          {/* Contador Baja */}
          <div className="bg-fg-subtle/5 border border-fg/5 rounded-lg px-4 py-2.5 flex items-center justify-between transition-all hover:bg-fg/5 hover:border-fg/10">
            <div className="flex items-center gap-3">
              <div className="p-1.5 rounded-lg bg-fg/5 text-fg-muted">
                <Info className="h-4.5 w-4.5" />
              </div>
              <div className="flex flex-col">
                <span className="text-xs font-bold text-fg-muted">Severidad Leve</span>
                <span className="text-xs text-fg-muted font-semibold mt-0.5">Inestabilidad / Pompa</span>
              </div>
            </div>
            <span className="text-xl font-bold tabular-nums text-fg tabular-nums">
              {isLoading ? "..." : counters.baja}
            </span>
          </div>
        </div>

        {/* Bloque 2: Contenido Principal */}
        <div className="flex-1 grid grid-cols-1 grid-rows-[minmax(200px,1fr)_minmax(260px,1.2fr)] gap-4 min-h-0">
          {/* Estado de Carga */}
          {isLoading && (
            <div className="col-span-2 flex flex-col justify-center items-center h-[280px] gap-3 bg-surface-base/10 border border-fg/5 rounded-lg">
              <div className="h-6 w-6 border-2 border-steel border-t-transparent rounded-full animate-spin"></div>
              <span className="text-xs text-fg-muted tabular-nums">Consumiendo alertas STUMPY transitorias...</span>
            </div>
          )}

          {/* Estado de Error */}
          {!isLoading && isError && (
            <div className="col-span-2 flex flex-col justify-center items-center h-[280px] gap-2.5 bg-status-alarm/5 border border-status-alarm/15 rounded-lg">
              <AlertTriangle className="h-8 w-8 text-status-alarm" />
              <span className="text-xs text-fg font-bold">Error de sincronización con el servidor</span>
              <p className="text-xs text-fg-muted text-center max-w-sm leading-relaxed px-4">
                No se pudo conectar con el detector de anomalías. Intente refrescar manualmente.
              </p>
            </div>
          )}

          {/* Estado vacío cuando no hay alertas en absoluto */}
          {!isLoading && !isError && anomalias.length === 0 && (
            <div className="col-span-2 flex flex-col justify-center items-center h-[280px] gap-2 bg-surface-base/10 border border-fg/5 rounded-lg">
              <span className="text-2xl">🎉</span>
              <span className="text-xs text-fg font-bold">Red Hidráulica Estable</span>
              <p className="text-xs text-fg-muted mt-0.5">
                No se detectaron transitorios ni anomalías de presión en las últimas 24 horas.
              </p>
            </div>
          )}

          {/* Dashboard Funcional */}
          {!isLoading && !isError && anomalias.length > 0 && (
            <>
              {/* Columna Izquierda: Tabla Virtualizada de Anomalías */}
              <div className="min-h-0 h-full flex flex-col">
                <div className="flex-1 min-h-[260px] h-full overflow-hidden">
                  <AnomalyTable
                    data={anomalias}
                    onSelectAnomaly={handleSelectAnomaly}
                  />
                </div>
              </div>

              {/* Columna Derecha: Gráfico de Matrix Profiles */}
              <div className="min-h-0 h-full flex flex-col bg-surface-base/20 border border-fg/5 rounded-lg p-3 overflow-hidden justify-between">
                <div className="flex-1 min-h-[240px] h-full overflow-hidden">
                  <MatrixProfileChart nodoId={selectedNodoId} />
                </div>
                {/* Atributos informativos del nodo seleccionado */}
                <div className="mt-2 pt-2 border-t border-fg/5 flex justify-between items-center text-xs text-fg-muted tabular-nums select-none px-1">
                  <div className="flex items-center gap-1.5">
                    <span className="h-1.5 w-1.5 rounded-full bg-steel"></span>
                    <span>Nodo: <b>{selectedNodoId}</b></span>
                  </div>
                  <span>Umbrales: advertencia sobre 3,0 · alarma sobre 6,0</span>
                </div>
              </div>
            </>
          )}
        </div>
      </div>
    </ModulePanel>
  );
}
