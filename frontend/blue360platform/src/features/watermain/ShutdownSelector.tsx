"use client";

import React, { useState, useEffect, useRef } from "react";
import { useMapStore } from "@/store/mapStore";
import { useMapInstanceStore } from "@/store/mapInstanceStore";
// eslint-disable-next-line @typescript-eslint/no-unused-vars
import { Check, ChevronsUpDown, Search, Activity } from "lucide-react";
// eslint-disable-next-line @typescript-eslint/no-unused-vars
import { Command, CommandInput, CommandList, CommandEmpty, CommandGroup, CommandItem } from "@/components/ui/command";

export interface PipelineInfo {
  id: string;
  nodo_inicio_id: string;
  nodo_fin_id: string;
  diametro_mm: number;
  longitud_m: number;
}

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
        console.log(`[BLUE360] Sincronizando selector con clic de tubería en mapa: ${match.id}`);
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

    // 1. Centrar y encuadrar mapa en la tubería seleccionada (fitBounds - R13)
    if (mapInstance && tuberiasGeoJSON) {
      const pipeFeature = tuberiasGeoJSON.features?.find(
        // eslint-disable-next-line @typescript-eslint/no-explicit-any
        (f: any) => f.properties?.id === pipeId
      );

      if (pipeFeature && pipeFeature.geometry?.coordinates) {
        const coords = pipeFeature.geometry.coordinates;
        console.log(`[BLUE360] Calculando bounds para encuadrar tubería: ${pipeId}`);

        // Reducir las coordenadas para calcular la bounding box
        const bounds = coords.reduce(
          (acc: number[][], coord: number[]) => {
            return [
              [Math.min(acc[0][0], coord[0]), Math.min(acc[0][1], coord[1])],
              [Math.max(acc[1][0], coord[0]), Math.max(acc[1][1], coord[1])],
            ];
          },
          [
            [coords[0][0], coords[0][1]],
            [coords[0][0], coords[0][1]],
          ]
        );

        // eslint-disable-next-line @typescript-eslint/no-explicit-any
        mapInstance.fitBounds(bounds as any, {
          padding: { top: 120, bottom: 120, left: 240, right: 240 },
          duration: 1600,
          essential: true,
        });
      }

      // 2. Abrir PropertiesPanel inyectando atributos dinámicos
      selectElement({
        id: pipeId,
        type: "tuberia",
        properties: {
          id: pipeId,
          nodo_inicio_id: pipeInfo.nodo_inicio_id,
          nodo_fin_id: pipeInfo.nodo_fin_id,
          diametro_mm: pipeInfo.diametro_mm,
          longitud_m: pipeInfo.longitud_m,
          material: "PVC (Simulado)",
          rugosidad: 140,
          estado: "Aislamiento Activo",
        },
      });
    }
  };

  return (
    <div className="relative w-full select-none">
      <label className="block text-[10px] uppercase tracking-wider text-[#9CA3AF] font-bold mb-1.5">
        Seleccionar Tramo / Tubería de Mantenimiento
      </label>

      {/* Selector nativo estilizado con estética SCADA premium */}
      <select
        data-testid="shutdown-selector"
        value={selectedPipeId || ""}
        onChange={(e) => handleSelect(e.target.value)}
        className="w-full h-9 px-3 rounded-lg bg-[#0A0E1A]/60 border border-white/10 text-xs font-semibold text-[#F9FAFB] hover:border-white/20 hover:bg-[#0A0E1A]/80 transition-all cursor-pointer shadow-md focus:outline-none focus:border-[#EF4444]"
      >
        <option value="" disabled className="bg-[#111827]">Buscar tubería o tramo...</option>
        {tuberias.map((pipe) => (
          <option key={pipe.id} value={pipe.id} className="bg-[#111827]">
            {pipe.id} ({pipe.nodo_inicio_id} ➔ {pipe.nodo_fin_id}) | {pipe.diametro_mm}mm, {pipe.longitud_m}m
          </option>
        ))}
      </select>
    </div>
  );
}
