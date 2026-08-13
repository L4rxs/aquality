"use client";

import React, { useState } from "react";
import { Switch } from "@/components/ui/switch";

type ValveControlProps = {
  valveId: string;
  initialOpen?: boolean;
  onStateChange?: (isOpen: boolean) => void;
  title?: string;
};

// Control de válvula SCADA con interruptor y animación de flujo de agua
export default function ValveControl({
  valveId,
  initialOpen = false,
  onStateChange,
  title = "Válvula de Control",
}: ValveControlProps) {
  const [isOpen, setIsOpen] = useState(initialOpen);

  const handleToggle = (checked: boolean) => {
    const action = checked ? "ABRIR" : "CERRAR";
    
    // Regla R16: Solicitar confirmación obligatoria al operador antes de operar sobre el modelo
    const confirmed = window.confirm(`[Aquality] ¿Confirmar maniobra virtual para ${action} la válvula ${valveId}?`);
    
    if (confirmed) {
      setIsOpen(checked);
      // Regla R25: Registro de logs estructurado
      console.log(`[Aquality] Válvula ${valveId} operada digitalmente. Estado final: ${action}`);
      if (onStateChange) {
        onStateChange(checked);
      }
    }
  };

  return (
    <div className="flex flex-col rounded-xl bg-[#111827]/85 border border-white/10 p-4 shadow-xl backdrop-blur-md transition-all duration-300 hover:border-white/20 w-[240px]">
      {/* Estilo local para animación fluida de partículas de agua en el tubo */}
      <style>{`
        @keyframes water-particles {
          0% { stroke-dashoffset: 20; }
          100% { stroke-dashoffset: 0; }
        }
        .water-flow-active {
          animation: water-particles 1.2s linear infinite;
        }
      `}</style>

      {/* Identificación del activo */}
      <span className="text-[10px] font-semibold uppercase tracking-wider text-[#9CA3AF] mb-2 truncate">
        {title} ({valveId})
      </span>

      <div className="flex items-center justify-between gap-4">
        {/* Esquemático animado de la tubería y válvula */}
        <div className="relative flex items-center justify-center p-2 rounded-lg bg-[#0A0E1A] border border-white/5">
          <svg width="40" height="40" viewBox="0 0 40 40" fill="none">
            {/* Tubería física de fondo */}
            <line x1="0" y1="20" x2="40" y2="20" stroke="rgba(255, 255, 255, 0.15)" strokeWidth="4" />
            
            {/* Flujo de agua animada si está abierta */}
            {isOpen && (
              <line
                x1="0"
                y1="20"
                x2="40"
                y2="20"
                stroke="#06B6D4"
                strokeWidth="4"
                strokeDasharray="6 4"
                className="water-flow-active"
              />
            )}

            {/* Símbolo estándar GIS de la válvula (triángulos opuestos) */}
            <path
              d="M12 12 L28 28 L28 12 L12 28 Z"
              fill={isOpen ? "#06B6D4" : "#EF4444"}
              stroke="#0A0E1A"
              strokeWidth="2"
              className="transition-colors duration-300"
            />
            
            {/* Vástago y volante físico */}
            <line x1="20" y1="20" x2="20" y2="10" stroke={isOpen ? "#06B6D4" : "#EF4444"} strokeWidth="2" />
            <circle cx="20" cy="8" r="4" fill={isOpen ? "#06B6D4" : "#EF4444"} stroke="#0A0E1A" strokeWidth="1" />
          </svg>
        </div>

        {/* Consola con switch */}
        <div className="flex flex-col items-end gap-1">
          <span className={`text-xs font-bold tracking-wider ${isOpen ? "text-[#10B981]" : "text-[#EF4444]"}`}>
            {isOpen ? "ABIERTA" : "CERRADA"}
          </span>
          <div className="flex items-center gap-2 mt-1">
            <Switch
              checked={isOpen}
              onCheckedChange={handleToggle}
              id={`valve-switch-${valveId}`}
              className="data-[state=checked]:bg-[#10B981] data-[state=unchecked]:bg-[#EF4444]"
            />
          </div>
        </div>
      </div>
    </div>
  );
}
