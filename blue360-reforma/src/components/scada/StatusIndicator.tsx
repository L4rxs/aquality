"use client";

import React from "react";
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip";

type StatusState = "normal" | "warning" | "alarm" | "offline";

type StatusIndicatorProps = {
  status: StatusState;
  label?: string;
  tooltipText?: string;
  showLabel?: boolean;
};

const statusConfig = {
  normal: {
    color: "bg-[#10B981]",
    pulse: "bg-[#10B981]/40",
    label: "Normal",
  },
  warning: {
    color: "bg-[#F59E0B]",
    pulse: "bg-[#F59E0B]/40",
    label: "Advertencia",
  },
  alarm: {
    color: "bg-[#EF4444]",
    pulse: "bg-[#EF4444]/40",
    label: "Alarma",
  },
  offline: {
    color: "bg-[#6B7280]",
    pulse: "bg-[#6B7280]/20",
    label: "Desconectado",
  },
};

// Indicador LED de estado dinámico con pulsaciones para alertas
export default function StatusIndicator({
  status,
  label,
  tooltipText,
  showLabel = true,
}: StatusIndicatorProps) {
  const config = statusConfig[status] || statusConfig.offline;
  const displayLabel = label || config.label;

  const indicatorNode = (
    <div className="flex items-center gap-2 select-none">
      <div className="relative flex h-3 w-3 items-center justify-center">
        {/* Halo animado con ping únicamente para estados activos de alarma o warning */}
        {(status === "alarm" || status === "warning") && (
          <span className={`absolute inline-flex h-full w-full animate-ping rounded-full opacity-75 ${config.pulse}`} />
        )}
        {/* Círculo LED interno */}
        <span className={`relative inline-flex h-2.5 w-2.5 rounded-full ${config.color} border border-black/10`} />
      </div>
      {showLabel && (
        <span className="text-xs font-semibold text-[#F9FAFB] tracking-wide">
          {displayLabel}
        </span>
      )}
    </div>
  );

  // Envolver en tooltip si se provee texto explicativo
  if (tooltipText) {
    return (
      <Tooltip>
        <TooltipTrigger>
          <div className="cursor-help">{indicatorNode}</div>
        </TooltipTrigger>
        <TooltipContent className="bg-[#1F2937] text-[#F9FAFB] border border-white/10 text-xs px-2 py-1.5 shadow-lg backdrop-blur-md">
          <p>{tooltipText}</p>
        </TooltipContent>
      </Tooltip>
    );
  }

  return indicatorNode;
}
