// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"use client";

import React, { useState } from "react";
import ModulePanel from "@/components/layout/ModulePanel";
import { useAnomalies, Anomaly } from "@/hooks/useAnomalies";
import { useAiStatus, NO_DETECTION_SENSORS } from "@/hooks/useAiStatus";
import { useActiveNetworkId } from "@/hooks/useActiveNetworkId";
import { MAP_COLORS } from "@/lib/maplibre/styles";
import { fmtNum } from "@/lib/format";
import AnomalyTable from "./AnomalyTable";
import MatrixProfileChart from "./MatrixProfileChart";
import { useMapInstanceStore } from "@/store/mapInstanceStore";
import { useMapStore } from "@/store/mapStore";
import maplibregl from "maplibre-gl";
import { AlertTriangle, AlertOctagon, Info, RefreshCw } from "lucide-react";
import { BusyInline } from "@/components/status/Busy";

// STUMPY dashboard (anomalies). F5: only over real telemetry; without enough sensors it says "Sin
// datos de sensores" and shows no alert.
export default function AnomalyDashboard() {
  const networkId = useActiveNetworkId();
  const status = useAiStatus(networkId);
  const noSensors = !!status.data && !status.data.detection.is_available;
  const { data: anomaliesApi = [], isLoading: loadingAlerts, isError: alertsError, refetch } = useAnomalies(networkId);
  const anomalies = React.useMemo(() => (noSensors ? [] : anomaliesApi), [noSensors, anomaliesApi]);
  const isLoading = loadingAlerts || status.isLoading;
  const isError = alertsError || status.isError;
  const [selected, setSelected] = useState<Anomaly | null>(null);
  const selectedNodeId = selected?.node_id ?? "";
  const [isRefreshing, setIsRefreshing] = useState(false);

  // Global map stores
  const { mapInstance } = useMapInstanceStore();
  const { selectElement } = useMapStore();

  // Compute the severity counters
  const counters = React.useMemo(() => {
    let high = 0;
    let medium = 0;
    let low = 0;

    anomalies.forEach((a) => {
      if (a.severity === "critical") high++;
      else if (a.severity === "warning") medium++;
      else low++;
    });

    return { high, medium, low };
  }, [anomalies]);

  // Handle the manual refresh of the API
  const handleRefresh = async () => {
    setIsRefreshing(true);
    await refetch();
    setTimeout(() => setIsRefreshing(false), 500);
  };

  // Handle the selection of an anomaly (focus and integrated GIS - R13)
  const handleSelectAnomaly = (anomaly: Anomaly) => {
    setSelected(anomaly);

    // 1. Open PropertiesPanel with what is really known about the alert. The panel loads elevation,
    //    demand and pressure from the API; they are never estimated here (they used to be derived
    //    from the id and the score).
    selectElement({
      id: anomaly.node_id,
      type: "nodo",
      properties: {
        id: anomaly.node_id,
        type: anomaly.type === "presion_baja"
          ? "Baja Presión"
          : anomaly.type === "rotura_probable"
          ? "Rotura Probable"
          : "Patrón atípico",
        description: anomaly.description,
      },
    });

    if (!mapInstance || anomaly.lon == null || anomaly.lat == null) {
      return;
    }
    const lngLat: [number, number] = [anomaly.lon, anomaly.lat];

    // 2. Centre the map on the anomaly (flyTo - R13)
    mapInstance.flyTo({
      center: lngLat,
      zoom: 16,
      essential: true,
      duration: 1800, // Smooth 1.8 second transition
    });

    // 3. Highlight the node temporarily with a pulsing neon HTML marker. Create the HTML container
    //    of the high-visibility marker
    const pulseContainer = document.createElement("div");
    pulseContainer.className = "relative w-10 h-10 flex items-center justify-center pointer-events-none";

    // Expanding neon wave (ping)
    const wave = document.createElement("div");
    const severityColor =
      anomaly.severity === "critical" ? MAP_COLORS.alarm : anomaly.severity === "warning" ? MAP_COLORS.warning : MAP_COLORS.pipeHover;
    wave.className = "absolute w-10 h-10 rounded-full border-2  opacity-75";
    wave.style.borderColor = severityColor;
    wave.style.backgroundColor = `${severityColor}1A`; // Opacity 10%

    // Glowing central point
    const dot = document.createElement("div");
    dot.className = "w-4.5 h-4.5 rounded-full border-2 border-white ";
    dot.style.backgroundColor = severityColor;
    dot.style.boxShadow = `0 0 14px ${severityColor}, 0 0 4px ${severityColor}`;

    pulseContainer.appendChild(wave);
    pulseContainer.appendChild(dot);

    // Add a temporary marker to the map
    const highlightMarker = new maplibregl.Marker({ element: pulseContainer })
      .setLngLat(lngLat)
      .addTo(mapInstance);

    // Destroy the highlight marker after 5 seconds (temporary highlight)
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
        {/* Inner header of the STUMPY cockpit */}
        <div className="flex flex-col sm:flex-row justify-between items-start sm:items-center gap-3 border-b border-fg/5 pb-3">
          <div>
            <h2 className="text-sm font-bold text-fg tracking-tight flex items-center gap-2">
              Anomalías detectadas
            </h2>
            <p className="text-xs text-fg-muted mt-0.5">
              Sensores de presión cuyo patrón de las últimas 24 h se aparta del de los días anteriores (telemetría real).
            </p>
          </div>

          {/* Manual reload button */}
          <button
            onClick={handleRefresh}
            disabled={isRefreshing}
            className="flex min-h-11 items-center gap-1.5 px-2.5 py-1 rounded bg-fg/5 hover:bg-fg/10 text-xs font-semibold text-fg-muted hover:text-fg border border-fg/5 disabled:opacity-50 transition-all select-none"
          >
            {isRefreshing ? <BusyInline /> : <RefreshCw className="h-3 w-3" />}
            Actualizar
          </button>
        </div>

        {/* Block 1: summary of the severity counters */}
        <div className="grid grid-cols-3 gap-4 select-none">
          {/* High counter */}
          <div className="bg-status-alarm/5 border border-status-alarm/15 rounded-lg px-4 py-2.5 flex items-center justify-between transition-all hover:bg-status-alarm/10 hover:border-status-alarm/25">
            <div className="flex items-center gap-3">
              <div className="p-1.5 rounded-lg bg-status-alarm/10 text-status-alarm">
                <AlertOctagon className="h-4.5 w-4.5" />
              </div>
              <div className="flex flex-col">
                <span className="text-xs font-bold text-fg-muted">Severidad Alta</span>
                <span className="text-xs text-status-alarm font-semibold mt-0.5">■ Bajo el mínimo normativo</span>
              </div>
            </div>
            <span className="text-xl font-bold tabular-nums text-status-alarm tabular-nums">
              {isLoading ? "..." : noSensors ? "—" : counters.high}
            </span>
          </div>

          {/* Medium counter */}
          <div className="bg-status-warning/5 border border-status-warning/15 rounded-lg px-4 py-2.5 flex items-center justify-between transition-all hover:bg-status-warning/10 hover:border-status-warning/25">
            <div className="flex items-center gap-3">
              <div className="p-1.5 rounded-lg bg-status-warning/10 text-status-warning">
                <AlertTriangle className="h-4.5 w-4.5" />
              </div>
              <div className="flex flex-col">
                <span className="text-xs font-bold text-fg-muted">Severidad Media</span>
                <span className="text-xs text-status-warning font-semibold mt-0.5">▲ Caída o patrón atípico</span>
              </div>
            </div>
            <span className="text-xl font-bold tabular-nums text-status-warning tabular-nums">
              {isLoading ? "..." : noSensors ? "—" : counters.medium}
            </span>
          </div>

          {/* Low counter */}
          <div className="bg-fg-subtle/5 border border-fg/5 rounded-lg px-4 py-2.5 flex items-center justify-between transition-all hover:bg-fg/5 hover:border-fg/10">
            <div className="flex items-center gap-3">
              <div className="p-1.5 rounded-lg bg-fg/5 text-fg-muted">
                <Info className="h-4.5 w-4.5" />
              </div>
              <div className="flex flex-col">
                <span className="text-xs font-bold text-fg-muted">Severidad Leve</span>
                <span className="text-xs text-fg-muted font-semibold mt-0.5">Informativas</span>
              </div>
            </div>
            <span className="text-xl font-bold tabular-nums text-fg tabular-nums">
              {isLoading ? "..." : noSensors ? "—" : counters.low}
            </span>
          </div>
        </div>

        {/* Block 2: main content */}
        <div className="flex-1 grid grid-cols-1 grid-rows-[minmax(200px,1fr)_minmax(260px,1.2fr)] gap-4 min-h-0">
          {/* Loading state */}
          {isLoading && (
            <div className="col-span-2 flex flex-col justify-center items-center h-[280px] gap-3 bg-surface-base/10 border border-fg/5 rounded-lg">
              <BusyInline className=" w-10 text-fg-muted" />
              <span className="text-xs text-fg-muted tabular-nums">Cargando anomalías…</span>
            </div>
          )}

          {/* Error state */}
          {!isLoading && isError && (
            <div className="col-span-2 flex flex-col justify-center items-center h-[280px] gap-2.5 bg-status-alarm/5 border border-status-alarm/15 rounded-lg">
              <AlertTriangle className="h-8 w-8 text-status-alarm" />
              <span className="text-xs text-fg font-bold">Error de sincronización con el servidor</span>
              <p className="text-xs text-fg-muted text-center max-w-sm leading-relaxed px-4">
                No se pudo conectar con el detector de anomalías. Intente refrescar manualmente.
              </p>
            </div>
          )}

          {/* F5: without real telemetry there is no detection (and no alerts) */}
          {!isLoading && !isError && noSensors && (
            <div
              data-testid="ia-sin-sensores"
              role="status"
              className="col-span-2 flex flex-col justify-center items-center h-[280px] gap-2 bg-surface-base/10 border border-fg/5 rounded-lg px-6 text-center"
            >
              <span className="text-sm text-fg font-bold">{status.data?.detection.message ?? NO_DETECTION_SENSORS}</span>
              <p className="text-xs text-fg-muted max-w-md">
                La red tiene {status.data?.detection.pressure.sensors ?? 0} sensores de presión con lecturas en los
                últimos {status.data?.detection.pressure.window_days} días; se necesitan al menos{" "}
                {status.data?.detection.pressure.required_hours} horas de lecturas de un sensor. La IA no se ejecuta
                sobre resultados de la simulación.
              </p>
            </div>
          )}

          {/* With sensors and without alerts */}
          {!isLoading && !isError && !noSensors && anomalies.length === 0 && (
            <div className="col-span-2 flex flex-col justify-center items-center h-[280px] gap-2 bg-surface-base/10 border border-fg/5 rounded-lg">
              <span className="text-xs text-fg font-bold">Sin anomalías en los sensores</span>
              <p className="text-xs text-fg-muted mt-0.5">
                Ningún sensor de presión se apartó de su patrón en las últimas 24 horas.
              </p>
            </div>
          )}

          {/* Working dashboard */}
          {!isLoading && !isError && anomalies.length > 0 && (
            <>
              {/* Left column: virtualised anomaly table */}
              <div className="min-h-0 h-full flex flex-col">
                <div className="flex-1 min-h-[260px] h-full overflow-hidden">
                  <AnomalyTable
                    data={anomalies}
                    onSelectAnomaly={handleSelectAnomaly}
                  />
                </div>
              </div>

              {/* Right column: Matrix Profile chart */}
              <div className="min-h-0 h-full flex flex-col bg-surface-base/20 border border-fg/5 rounded-lg p-3 overflow-hidden justify-between">
                <div className="flex-1 min-h-[240px] h-full overflow-hidden">
                  <MatrixProfileChart nodeId={selectedNodeId} />
                </div>
                {/* Informative attributes of the selected node */}
                <div className="mt-2 pt-2 border-t border-fg/5 flex justify-between items-center text-xs text-fg-muted tabular-nums select-none px-1">
                  <div className="flex items-center gap-1.5">
                    <span>Sensor: <b>{selectedNodeId || "—"}</b></span>
                  </div>
                  <span>
                    {selected?.discord_score != null && selected?.reference != null
                      ? `Discordancia ${fmtNum(selected.discord_score)} · referencia del patrón ${fmtNum(selected.reference)}`
                      : "Seleccione una anomalía"}
                  </span>
                </div>
              </div>
            </>
          )}
        </div>
      </div>
    </ModulePanel>
  );
}
