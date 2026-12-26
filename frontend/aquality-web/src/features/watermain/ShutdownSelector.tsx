// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"use client";

import React, { useState, useEffect, useRef } from "react";
import { useMapStore } from "@/store/mapStore";
import { useMapInstanceStore } from "@/store/mapInstanceStore";
import type { PipeCollection, ShutdownPipe } from "@/hooks/useShutdownAnalysis";
import { fmtNum } from "@/lib/format";
import { frameWhenMarginsSettle, verticesOf } from "@/lib/maplibre/layers";

export type PipelineInfo = ShutdownPipe;

type ShutdownSelectorProps = {
  selectedPipeId: string | null;
  onPipeChange: (pipeId: string) => void;
  pipes: PipelineInfo[];
  pipesGeoJSON: PipeCollection | null;
};

export default function ShutdownSelector({
  selectedPipeId,
  onPipeChange,
  pipes,
  pipesGeoJSON,
}: ShutdownSelectorProps) {
  // eslint-disable-next-line @typescript-eslint/no-unused-vars
  const [isOpen, setIsOpen] = useState(false);
  const dropdownRef = useRef<HTMLDivElement>(null);
  const pendingFraming = useRef<string | null>(null);

  // Zustand MapStore and MapInstanceStore
  const { selectedElement, selectElement } = useMapStore();
  const { mapInstance } = useMapInstanceStore();

  // Close the dropdown on a click outside (R13)
  useEffect(() => {
    const handleOutsideClick = (e: MouseEvent) => {
      if (dropdownRef.current && !dropdownRef.current.contains(e.target as Node)) {
        setIsOpen(false);
      }
    };
    document.addEventListener("mousedown", handleOutsideClick);
    return () => document.removeEventListener("mousedown", handleOutsideClick);
  }, []);

  // CRITICAL INTEGRATION 1: keep the selector in sync when the user selects a pipe directly on the
  // map (R7, R23)
  useEffect(() => {
    if (selectedElement && selectedElement.type === "tuberia") {
      const match = pipes.find((p) => p.id === selectedElement.id);
      if (match && match.id !== selectedPipeId) {
        console.log(`[AQUALITY] Sincronizando selector con clic de tubería en mapa: ${match.id}`);
        onPipeChange(match.id);
      }
    }
  }, [selectedElement, selectedPipeId, pipes, onPipeChange]);

  // eslint-disable-next-line @typescript-eslint/no-unused-vars
  const activePipe = pipes.find((p) => p.id === selectedPipeId) ?? null;

  // CRITICAL INTEGRATION 2: adjust the framing of the map and inject PropertiesPanel on selection
  // (R23)
  const handleSelect = (pipeId: string) => {
    setIsOpen(false);
    onPipeChange(pipeId);

    const pipeInfo = pipes.find((p) => p.id === pipeId);
    if (!pipeInfo) return;

    // 1. Open the inspector with the real attributes of the database (without assumed material or
    //    roughness: if they are missing, the inspector says "Sin datos")
    selectElement({
      id: pipeId,
      type: "tuberia",
      properties: {
        id: pipeId,
        start_node_id: pipeInfo.start_node_id,
        end_node_id: pipeInfo.end_node_id,
        diameter_mm: pipeInfo.diameter_mm,
        length_m: pipeInfo.length_m,
        material: pipeInfo.material,
      },
    });

    // 2. The framing waits for the geometry of this pipe to arrive (F24b: that of the whole network
    //    is no longer downloaded); see the effect below.
    pendingFraming.current = pipeId;
  };

  // Frame the pipe chosen in the selector in the visible area (R13), when its geometry arrives and
  // the inspector has already given up its width (F24a). A click on the map does not reframe: the
  // pipe is already in view.
  useEffect(() => {
    const id = pendingFraming.current;
    if (!id || !mapInstance || !pipesGeoJSON) return;
    const pipeFeature = pipesGeoJSON.features.find((f) => f.properties.id === id);
    const vertices = verticesOf(pipeFeature?.geometry);
    if (vertices.length === 0) return;
    pendingFraming.current = null;
    return frameWhenMarginsSettle(mapInstance, vertices, { padding: 60, duration: 1200, maxZoom: 17 });
  }, [mapInstance, pipesGeoJSON]);

  return (
    <div className="relative w-full select-none">
      <label className="block text-xs text-fg-muted font-bold mb-1.5">
        Tubería a cerrar ({pipes.length} en la red)
      </label>

      {/* Styled native selector with a premium SCADA look */}
      <select
        data-testid="shutdown-selector"
        value={selectedPipeId || ""}
        onChange={(e) => handleSelect(e.target.value)}
        aria-label="Tubería a cerrar"
        className="w-full min-h-11 px-3 rounded-lg bg-surface-base/60 border border-fg/10 text-xs font-semibold text-fg hover:border-fg/20 hover:bg-surface-base/80 transition-all cursor-pointer focus:outline-none focus:border-status-alarm"
      >
        <option value="" disabled className="bg-surface-card">Elegir una tubería…</option>
        {pipes.map((pipe) => (
          <option key={pipe.id} value={pipe.id} className="bg-surface-card">
            {pipe.id} ({pipe.start_node_id} → {pipe.end_node_id}) ·{" "}
            {pipe.diameter_mm == null ? "Sin datos" : `${fmtNum(pipe.diameter_mm, 0)} mm`},{" "}
            {pipe.length_m == null ? "Sin datos" : `${fmtNum(pipe.length_m, 0)} m`}
          </option>
        ))}
      </select>
    </div>
  );
}
