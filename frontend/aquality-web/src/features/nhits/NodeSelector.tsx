// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"use client";

import React, { useState, useEffect, useRef, useMemo } from "react";
import { useMapStore } from "@/store/mapStore";
import { useMapInstanceStore } from "@/store/mapInstanceStore";
import { Command, CommandInput, CommandList, CommandEmpty, CommandGroup, CommandItem } from "@/components/ui/command";
// eslint-disable-next-line @typescript-eslint/no-unused-vars
import { Check, ChevronsUpDown, Search, MapPin } from "lucide-react";
import maplibregl from "maplibre-gl";

import { useActiveNetworkId } from "@/hooks/useActiveNetworkId";
import { useNetworkNodes, type NetworkNode } from "@/hooks/useNetworkNodes";

function describe(n: NetworkNode): string {
  const elev = n.elevation != null ? `Elev. ${n.elevation.toFixed(1)} m` : "Elev. s/d";
  return `${n.type} · ${elev}`;
}

type NodeSelectorProps = {
  selectedNodeId: string;
  onNodeChange: (nodeId: string) => void;
};

export default function NodeSelector({ selectedNodeId, onNodeChange }: NodeSelectorProps) {
  const [isOpen, setIsOpen] = useState(false);
  const dropdownRef = useRef<HTMLDivElement>(null);

  // Real nodes of the active network (before: 9 fictitious nodes N-101…N-400)
  const networkId = useActiveNetworkId();
  const { data: nodes = [], isLoading, isError } = useNetworkNodes(networkId);
  const junctions = useMemo(() => nodes.filter((n) => n.type === "junction"), [nodes]);

  // Zustand map store and global instance
  const { selectedElement, selectElement } = useMapStore();
  const { mapInstance } = useMapInstanceStore();

  // Close the selector on a click outside it
  useEffect(() => {
    const handleOutsideClick = (e: MouseEvent) => {
      if (dropdownRef.current && !dropdownRef.current.contains(e.target as Node)) {
        setIsOpen(false);
      }
    };
    document.addEventListener("mousedown", handleOutsideClick);
    return () => document.removeEventListener("mousedown", handleOutsideClick);
  }, []);

  // CRITICAL INTEGRATION 1: detect when a node is selected directly on the map
  useEffect(() => {
    if (selectedElement && selectedElement.type === "nodo") {
      const match = junctions.find((n) => n.id === selectedElement.id);
      if (match && match.id !== selectedNodeId) {
        onNodeChange(match.id);
      }
    }
  }, [selectedElement, selectedNodeId, onNodeChange, junctions]);

  // Without a valid selection → first real consumption node of the network
  useEffect(() => {
    if (junctions.length > 0 && !junctions.some((n) => n.id === selectedNodeId)) {
      onNodeChange(junctions[0].id);
    }
  }, [junctions, selectedNodeId, onNodeChange]);

  // Get the metadata of the node selected now
  const activeNode = junctions.find((n) => n.id === selectedNodeId) ?? null;

  // CRITICAL INTEGRATION 2: handle the selection in the selector
  const handleSelect = (nodeId: string) => {
    setIsOpen(false);
    onNodeChange(nodeId);

    const targetNode = junctions.find((n) => n.id === nodeId);
    if (!targetNode || targetNode.lon == null || targetNode.lat == null) return;
    const lngLat: [number, number] = [targetNode.lon, targetNode.lat];

    // 1. Centre the map on the selected node (flyTo - R13)
    if (mapInstance) {
      mapInstance.flyTo({
        center: lngLat,
        zoom: 16,
        essential: true,
        duration: 1600,
      });

      // 2. Highlight the node with a neon blue HTML marker (temporary N-HiTS pulse - 4s)
      const pulseContainer = document.createElement("div");
      pulseContainer.className = "relative w-10 h-10 flex items-center justify-center pointer-events-none";

      const wave = document.createElement("div");
      wave.className = "absolute w-10 h-10 rounded-full border-2 border-status-info bg-status-info/10  opacity-75";

      const dot = document.createElement("div");
      dot.className = "w-4.5 h-4.5 rounded-full border-2 border-white bg-status-info ";
      // Without glow (DESIGN.md): outline in the colour of the surface to separate it from the map
      dot.style.boxShadow = "0 0 0 2px var(--surface-base)";

      pulseContainer.appendChild(wave);
      pulseContainer.appendChild(dot);

      const highlightMarker = new maplibregl.Marker({ element: pulseContainer })
        .setLngLat(lngLat)
        .addTo(mapInstance);

      setTimeout(() => {
        highlightMarker.remove();
      }, 4000);

      // 3. Open PropertiesPanel by updating the selected element in the store
      selectElement({
        id: targetNode.id,
        type: "nodo",
        // Only real attributes of the node (elevation and pressure used to be invented)
        properties: {
          id: targetNode.id,
          type: targetNode.type,
          elevation: targetNode.elevation,
          base_demand: targetNode.base_demand,
        },
      });
    }
  };

  return (
    <div ref={dropdownRef} className="relative w-72 select-none">
      {/* Trigger button of the selector */}
      <button
        type="button"
        onClick={() => setIsOpen(!isOpen)}
        className="w-full flex items-center justify-between px-3.5 py-1.5 rounded-lg bg-surface-base/60 border border-fg/10 text-xs font-semibold text-fg hover:border-fg/20 hover:bg-surface-base/80 transition-all cursor-pointer"
      >
        <div className="flex items-center gap-2 truncate">
          <MapPin className="h-4 w-4 text-status-info shrink-0" />
          <span className="truncate">
            {activeNode
              ? `${activeNode.id} · ${describe(activeNode)}`
              : isLoading
              ? "Cargando nodos…"
              : isError
              ? "No se pudieron cargar los nodos"
              : "La red no tiene nodos"}
          </span>
        </div>
        <ChevronsUpDown className="h-3.5 w-3.5 text-fg-muted shrink-0" />
      </button>

      {/* Floating frosted glass dropdown menu (glassmorphism - R13) */}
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
                {junctions.map((node) => (
                  <CommandItem
                    key={node.id}
                    value={`${node.id} ${describe(node)}`}
                    onSelect={() => handleSelect(node.id)}
                    className="flex items-center justify-between px-2.5 py-2 hover:bg-fg/5 rounded-lg cursor-pointer text-xs transition-colors data-selected:bg-fg/5 data-selected:text-fg text-fg"
                  >
                    <div className="flex flex-col gap-0.5 truncate">
                      <span className="tabular-nums font-bold text-fg">
                        {node.id}
                      </span>
                      <span className="text-xs text-fg-muted truncate">
                        {describe(node)}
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
