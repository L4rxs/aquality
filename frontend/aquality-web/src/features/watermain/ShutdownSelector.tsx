// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"use client";

import React, { useState, useEffect, useRef } from "react";
import { useMapStore } from "@/store/mapStore";
import { useMapInstanceStore } from "@/store/mapInstanceStore";
import type { TuberiaCierre } from "@/hooks/useShutdownAnalysis";
import { fmtNum } from "@/lib/format";
import { encuadrarTrasMargenes, verticesDe } from "@/lib/maplibre/capas";

export type PipelineInfo = TuberiaCierre;

type ShutdownSelectorProps = {
  selectedPipeId: string | null;
  onPipeChange: (pipeId: string) => void;
  tuberias: PipelineInfo[];
  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  tuberiasGeoJSON: any;
};

export default function ShutdownSelector({
  selectedPipeId,
  onPipeChange,
  tuberias,
  tuberiasGeoJSON,
}: ShutdownSelectorProps) {
  // eslint-disable-next-line @typescript-eslint/no-unused-vars
  const [isOpen, setIsOpen] = useState(false);
  const dropdownRef = useRef<HTMLDivElement>(null);
  const encuadrePendiente = useRef<string | null>(null);

  // Zustand MapStore y MapInstanceStore
  const { selectedElement, selectElement } = useMapStore();
  const { mapInstance } = useMapInstanceStore();

  // Cerrar el dropdown al hacer clic fuera (R13)
  useEffect(() => {
    const handleOutsideClick = (e: MouseEvent) => {
      if (dropdownRef.current && !dropdownRef.current.contains(e.target as Node)) {
        setIsOpen(false);
      }
    };
    document.addEventListener("mousedown", handleOutsideClick);
    return () => document.removeEventListener("mousedown", handleOutsideClick);
  }, []);

  // INTEGRACIÓN CRÍTICA 1: Sincronizar selector cuando el usuario selecciona una tubería directa en el mapa (R7, R23)
  useEffect(() => {
    if (selectedElement && selectedElement.type === "tuberia") {
      const match = tuberias.find((p) => p.id === selectedElement.id);
      if (match && match.id !== selectedPipeId) {
        console.log(`[AQUALITY] Sincronizando selector con clic de tubería en mapa: ${match.id}`);
        onPipeChange(match.id);
      }
    }
  }, [selectedElement, selectedPipeId, tuberias, onPipeChange]);

  // eslint-disable-next-line @typescript-eslint/no-unused-vars
  const activePipe = tuberias.find((p) => p.id === selectedPipeId) ?? null;

  // INTEGRACIÓN CRÍTICA 2: Ajustar encuadre del mapa e inyectar PropertiesPanel al seleccionar (R23)
  const handleSelect = (pipeId: string) => {
    setIsOpen(false);
    onPipeChange(pipeId);

    const pipeInfo = tuberias.find((p) => p.id === pipeId);
    if (!pipeInfo) return;

    // 1. Abrir el inspector con los atributos reales de la base (sin
    //    material ni rugosidad supuestos: si faltan, el inspector dice "Sin datos")
    selectElement({
      id: pipeId,
      type: "tuberia",
      properties: {
        id: pipeId,
        nodo_inicio_id: pipeInfo.nodo_inicio_id,
        nodo_fin_id: pipeInfo.nodo_fin_id,
        diametro_mm: pipeInfo.diametro_mm,
        longitud_m: pipeInfo.longitud_m,
        material: pipeInfo.material,
      },
    });

    // 2. El encuadre espera a que llegue la geometría de esta tubería (F24b: ya no
    //    se descarga la de toda la red); ver el efecto de abajo.
    encuadrePendiente.current = pipeId;
  };

  // Encuadrar la tubería elegida en el selector en el área visible (R13), cuando
  // llega su geometría y el inspector ya cedió su ancho (F24a). Un clic en el mapa
  // no reencuadra: la tubería ya está a la vista.
  useEffect(() => {
    const id = encuadrePendiente.current;
    if (!id || !mapInstance || !tuberiasGeoJSON) return;
    const pipeFeature = tuberiasGeoJSON.features?.find(
      // eslint-disable-next-line @typescript-eslint/no-explicit-any
      (f: any) => f.properties?.id === id
    );
    const vertices = verticesDe(pipeFeature?.geometry);
    if (vertices.length === 0) return;
    encuadrePendiente.current = null;
    return encuadrarTrasMargenes(mapInstance, vertices, { padding: 60, duration: 1200, maxZoom: 17 });
  }, [mapInstance, tuberiasGeoJSON]);

  return (
    <div className="relative w-full select-none">
      <label className="block text-xs text-fg-muted font-bold mb-1.5">
        Tubería a cerrar ({tuberias.length} en la red)
      </label>

      {/* Selector nativo estilizado con estética SCADA premium */}
      <select
        data-testid="shutdown-selector"
        value={selectedPipeId || ""}
        onChange={(e) => handleSelect(e.target.value)}
        aria-label="Tubería a cerrar"
        className="w-full min-h-11 px-3 rounded-lg bg-surface-base/60 border border-fg/10 text-xs font-semibold text-fg hover:border-fg/20 hover:bg-surface-base/80 transition-all cursor-pointer focus:outline-none focus:border-status-alarm"
      >
        <option value="" disabled className="bg-surface-card">Elegir una tubería…</option>
        {tuberias.map((pipe) => (
          <option key={pipe.id} value={pipe.id} className="bg-surface-card">
            {pipe.id} ({pipe.nodo_inicio_id} → {pipe.nodo_fin_id}) ·{" "}
            {pipe.diametro_mm == null ? "Sin datos" : `${fmtNum(pipe.diametro_mm, 0)} mm`},{" "}
            {pipe.longitud_m == null ? "Sin datos" : `${fmtNum(pipe.longitud_m, 0)} m`}
          </option>
        ))}
      </select>
    </div>
  );
}
