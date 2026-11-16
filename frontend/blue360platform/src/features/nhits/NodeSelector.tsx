"use client";

import React, { useState, useEffect, useRef } from "react";
import { useMapStore } from "@/store/mapStore";
import { useMapInstanceStore } from "@/store/mapInstanceStore";
import { Command, CommandInput, CommandList, CommandEmpty, CommandGroup, CommandItem } from "@/components/ui/command";
// eslint-disable-next-line @typescript-eslint/no-unused-vars
import { Check, ChevronsUpDown, Search, MapPin } from "lucide-react";
import maplibregl from "maplibre-gl";

export type ForecastNode = {
  id: string;
  type: string;
  lat: number;
  lon: number;
  description: string;
};

// Nodos disponibles para predicción N-HiTS en Cereté (R13, R23)
export const FORECAST_NODES: ForecastNode[] = [
  { id: "N-101", type: "Junta", lat: 8.8852, lon: -75.7924, description: "Sector Centro - Calle Principal" },
  { id: "N-120", type: "Junta", lat: 8.8890, lon: -75.7890, description: "Sector Norte - Entrada Barrio Nuevo" },
  { id: "N-145", type: "Junta", lat: 8.8820, lon: -75.7960, description: "Sector Sur-Oeste - Conexión Tanque" },
  { id: "N-180", type: "Junta", lat: 8.8805, lon: -75.7885, description: "Sector Sur - Distrito Comercial" },
  { id: "N-210", type: "Junta", lat: 8.8920, lon: -75.7950, description: "Sector Norte-Oeste - Zona Agrícola" },
  { id: "N-250", type: "Junta", lat: 8.8860, lon: -75.7990, description: "Sector Oeste - Residencial A" },
  { id: "N-300", type: "Junta", lat: 8.8950, lon: -75.7860, description: "Sector Nor-Este - Cruce Industrial" },
  { id: "N-340", type: "Junta", lat: 8.8780, lon: -75.7915, description: "Sector Sur-Este - Vía Principal" },
  { id: "N-400", type: "Junta", lat: 8.8905, lon: -75.7985, description: "Sector Norte-Centro - Residencial B" },
];

type NodeSelectorProps = {
  selectedNodeId: string;
  onNodeChange: (nodeId: string) => void;
};

export default function NodeSelector({ selectedNodeId, onNodeChange }: NodeSelectorProps) {
  const [isOpen, setIsOpen] = useState(false);
  const dropdownRef = useRef<HTMLDivElement>(null);

  // Zustand MapStore e Instancia global
  const { selectedElement, selectElement } = useMapStore();
  const { mapInstance } = useMapInstanceStore();

  // Cerrar el selector si se hace clic fuera de él
  useEffect(() => {
    const handleOutsideClick = (e: MouseEvent) => {
      if (dropdownRef.current && !dropdownRef.current.contains(e.target as Node)) {
        setIsOpen(false);
      }
    };
    document.addEventListener("mousedown", handleOutsideClick);
    return () => document.removeEventListener("mousedown", handleOutsideClick);
  }, []);

  // INTEGRACIÓN CRÍTICA 1: Detectar cuando se selecciona un nodo directo del mapa
  useEffect(() => {
    if (selectedElement && selectedElement.type === "nodo") {
      const match = FORECAST_NODES.find((n) => n.id === selectedElement.id);
      if (match && match.id !== selectedNodeId) {
        console.log(`[BLUE360] Sincronizando selector con clic en mapa: ${match.id}`);
        onNodeChange(match.id);
      }
    }
  }, [selectedElement, selectedNodeId, onNodeChange]);

  // Obtener metadatos del nodo actualmente seleccionado
  const activeNode = FORECAST_NODES.find((n) => n.id === selectedNodeId) || FORECAST_NODES[0];

  // INTEGRACIÓN CRÍTICA 2: Manejar selección en el selector
  const handleSelect = (nodeId: string) => {
    setIsOpen(false);
    onNodeChange(nodeId);

    const targetNode = FORECAST_NODES.find((n) => n.id === nodeId);
    if (!targetNode) return;

    // 1. Centrar mapa en el nodo seleccionado (flyTo - R13)
    if (mapInstance) {
      console.log(`[BLUE360] Volando en mapa a nodo seleccionado: ${nodeId}`);
      mapInstance.flyTo({
        center: [targetNode.lon, targetNode.lat],
        zoom: 16,
        essential: true,
        duration: 1600,
      });

      // 2. Resaltar nodo con marcador HTML de neón azul (Pulsante temporal N-HiTS - 4s)
      const pulseContainer = document.createElement("div");
      pulseContainer.className = "relative w-10 h-10 flex items-center justify-center pointer-events-none";

      const wave = document.createElement("div");
      wave.className = "absolute w-10 h-10 rounded-full border-2 border-status-info bg-status-info/10  opacity-75";

      const dot = document.createElement("div");
      dot.className = "w-4.5 h-4.5 rounded-full border-2 border-white bg-status-info ";
      dot.style.boxShadow = "0 0 14px #8FB8DE, 0 0 4px #8FB8DE";

      pulseContainer.appendChild(wave);
      pulseContainer.appendChild(dot);

      const highlightMarker = new maplibregl.Marker({ element: pulseContainer })
        .setLngLat([targetNode.lon, targetNode.lat])
        .addTo(mapInstance);

      setTimeout(() => {
        highlightMarker.remove();
      }, 4000);

      // 3. Abrir PropertiesPanel actualizando el elemento seleccionado en el store
      selectElement({
        id: targetNode.id,
        type: "nodo",
        properties: {
          id: targetNode.id,
          tipo: targetNode.type,
          elevacion: 12.4 + (targetNode.id.charCodeAt(2) % 5) * 0.3,
          demanda_base: 1.85 + (targetNode.id.charCodeAt(2) % 3) * 0.4,
          presion_actual: 18.25,
        },
      });
    }
  };

  return (
    <div ref={dropdownRef} className="relative w-72 select-none">
      {/* Botón Trigger del Selector */}
      <button
        type="button"
        onClick={() => setIsOpen(!isOpen)}
        className="w-full flex items-center justify-between px-3.5 py-1.5 rounded-lg bg-surface-base/60 border border-fg/10 text-xs font-semibold text-fg hover:border-fg/20 hover:bg-surface-base/80 transition-all cursor-pointer"
      >
        <div className="flex items-center gap-2 truncate">
          <MapPin className="h-4 w-4 text-status-info shrink-0" />
          <span className="truncate">
            {activeNode.id} - {activeNode.description.split(" - ")[0]}
          </span>
        </div>
        <ChevronsUpDown className="h-3.5 w-3.5 text-fg-muted shrink-0" />
      </button>

      {/* Menú Desplegable Flotante de Vidrio Esmerilado (Glassmorphism - R13) */}
      {isOpen && (
        <div className="absolute left-0 mt-1.5 w-full z-50 rounded-lg border border-fg/10 bg-surface-card/95 overflow-hidden animate-fade-in p-1">
          <Command className="bg-transparent border-none text-xs">
            <CommandInput 
              placeholder="Buscar ID de nodo o zona..." 
              className="bg-surface-base/40 border border-fg/5 text-xs text-fg focus:border-status-info/50"
            />
            <CommandList className="max-h-56 mt-1.5">
              <CommandEmpty className="text-xs text-fg-muted py-3 text-center">
                Ningún nodo coincide con la búsqueda
              </CommandEmpty>
              <CommandGroup>
                {FORECAST_NODES.map((node) => (
                  <CommandItem
                    key={node.id}
                    value={`${node.id} ${node.description}`}
                    onSelect={() => handleSelect(node.id)}
                    className="flex items-center justify-between px-2.5 py-2 hover:bg-fg/5 rounded-lg cursor-pointer text-xs transition-colors data-selected:bg-fg/5 data-selected:text-fg text-[#E5E7EB]"
                  >
                    <div className="flex flex-col gap-0.5 truncate">
                      <span className="tabular-nums font-bold text-fg">
                        {node.id} ({node.type})
                      </span>
                      <span className="text-xs text-fg-muted truncate">
                        {node.description}
                      </span>
                    </div>
                    {selectedNodeId === node.id && (
                      <Check className="h-4 w-4 text-status-info shrink-0" />
                    )}
                  </CommandItem>
                ))}
              </CommandGroup>
            </CommandList>
          </Command>
        </div>
      )}
    </div>
  );
}
