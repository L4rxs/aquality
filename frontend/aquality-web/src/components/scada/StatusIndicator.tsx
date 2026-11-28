// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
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
    color: "bg-fg",
    pulse: "bg-fg/40",
    label: "Normal",
  },
  warning: {
    color: "bg-status-warning",
    pulse: "bg-status-warning/40",
    label: "Advertencia",
  },
  alarm: {
    color: "bg-status-alarm",
    pulse: "bg-status-alarm/40",
    label: "Alarma",
  },
  offline: {
    color: "bg-fg-subtle",
    pulse: "bg-fg-subtle/20",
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
          <span className={`absolute inline-flex h-full w-full  rounded-full opacity-75 ${config.pulse}`} />
        )}
        {/* Círculo LED interno */}
        <span className={`relative inline-flex h-2.5 w-2.5 rounded-full ${config.color} border border-surface-base/10`} />
      </div>
      {showLabel && (
        <span className="text-xs font-semibold text-fg">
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
        <TooltipContent className="bg-surface-raised text-fg border border-fg/10 text-xs px-2 py-1.5">
          <p>{tooltipText}</p>
        </TooltipContent>
      </Tooltip>
    );
  }

  return indicatorNode;
}
