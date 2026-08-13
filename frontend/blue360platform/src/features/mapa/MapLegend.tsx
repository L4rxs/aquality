"use client";

import React, { useState } from "react";
import FloatingPanel from "@/components/scada/FloatingPanel";
import { Droplet, Cylinder, CircleDot, Gauge, Factory, ChevronDown, ChevronUp } from "lucide-react";

// Símbolos requeridos por R13:
// - reservoir: Droplet (cyan #06B6D4)
// - tank: Cylinder (violet #8B5CF6)
// - junction: CircleDot (emerald #10B981)
// - valve: Gauge (amber #F59E0B) (Se usa Gauge como representación de Válvula)
// - pump: Factory (blue #3B82F6)

const LEGEND_ITEMS = [
  { id: "reservoir", label: "Suministro (Reservoir)", icon: Droplet, color: "#06B6D4" },
  { id: "tank", label: "Depósito (Tank)", icon: Cylinder, color: "#8B5CF6" },
  { id: "pump", label: "Bombeo (Pump)", icon: Factory, color: "#3B82F6" },
  { id: "valve", label: "Válvula Reguladora", icon: Gauge, color: "#F59E0B" },
  { id: "junction", label: "Nodo (Junction)", icon: CircleDot, color: "#10B981" },
];

const PRESION_ITEMS = [
  { label: "Baja / Alarma (< 10 mca)", color: "#EF4444" },
  { label: "Advertencia (10 - 20 mca)", color: "#F59E0B" },
  { label: "Óptima (> 20 mca)", color: "#10B981" },
];

interface MapLegendProps {
  isVisible: boolean;
  onClose: () => void;
}

export default function MapLegend({ isVisible, onClose }: MapLegendProps) {
  const [isExpanded, setIsExpanded] = useState(true);
  const [isMounted, setIsMounted] = useState(false);

  // Evitar error de Hydration Mismatch en Next.js (SSR)
  React.useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect
    setIsMounted(true);
  }, []);

  if (!isMounted || !isVisible) return null;

  return (
    <FloatingPanel
      title="Simbología (Placemark)"
      width={240}
      initialPosition={{ x: 20, y: window.innerHeight - 380 }} // Posición bottom-left aprox
      onClose={onClose}
      className="border-white/10"
    >
      <div className="flex flex-col gap-4 select-none pb-2">
        
        {/* Toggle para Símbolos de Nodos */}
        <div className="flex flex-col gap-2">
          <div 
            className="flex items-center justify-between cursor-pointer"
            onClick={() => setIsExpanded(!isExpanded)}
          >
            <span className="text-[10px] font-bold text-[#9CA3AF] uppercase tracking-wider">
              Tipología de Red
            </span>
            {isExpanded ? <ChevronUp className="h-3 w-3 text-[#9CA3AF]" /> : <ChevronDown className="h-3 w-3 text-[#9CA3AF]" />}
          </div>
          
          {isExpanded && (
            <div className="flex flex-col gap-2 mt-1">
              {LEGEND_ITEMS.map((item) => (
                <div key={item.id} className="flex items-center gap-2.5">
                  <div 
                    className="flex items-center justify-center p-1 rounded bg-[#111827]/80 border"
                    style={{ borderColor: item.color }}
                  >
                    <item.icon className="h-3.5 w-3.5" style={{ color: item.color }} strokeWidth={2} />
                  </div>
                  <span className="text-xs text-[#F9FAFB] font-mono">{item.label}</span>
                </div>
              ))}
            </div>
          )}
        </div>

        {/* Separador */}
        <div className="h-px bg-white/5 w-full"></div>

        {/* Leyenda de Presión (Colores) */}
        <div className="flex flex-col gap-2">
          <span className="text-[10px] font-bold text-[#9CA3AF] uppercase tracking-wider">
            Presión Operativa
          </span>
          <div className="flex flex-col gap-2 mt-1">
            {PRESION_ITEMS.map((item, idx) => (
              <div key={idx} className="flex items-center gap-2.5">
                {/* Círculo con glow para representar nodos o tuberías */}
                <div className="relative flex items-center justify-center w-5 h-5">
                  <div 
                    className="absolute inset-0 rounded-full opacity-30" 
                    style={{ backgroundColor: item.color, filter: 'blur(2px)' }} 
                  />
                  <div 
                    className="w-2.5 h-2.5 rounded-full border border-white" 
                    style={{ backgroundColor: item.color }} 
                  />
                </div>
                <span className="text-xs text-[#F9FAFB] font-mono">{item.label}</span>
              </div>
            ))}
          </div>
        </div>

      </div>
    </FloatingPanel>
  );
}
