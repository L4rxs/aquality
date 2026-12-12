// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"use client";

import React from "react";
import * as Lucide from "lucide-react";

type MetricTileProps = {
  title: string;
  value: string | number;
  unit?: string;
  delta?: number; // Delta porcentual (ej. +4.2 o -1.5)
  deltaType?: "positive" | "negative" | "neutral"; // positive = subir es bueno, negative = subir es malo (ej: fugas)
  iconName: keyof typeof Lucide;
  sparklineData?: number[];
  className?: string;
};

// Mapeo seguro de iconos de Lucide
const getIcon = (name: keyof typeof Lucide) => {
  return Lucide[name] as React.ComponentType<{ className?: string }>;
};

// Tarjeta de KPI de alta densidad con minigráfico (Sparkline) dinámico
export default function MetricTile({
  title,
  value,
  unit,
  delta,
  deltaType = "positive",
  iconName,
  // Sin datos no se dibuja tendencia (antes había una serie decorativa fija)
  sparklineData = [],
  className = "",
}: MetricTileProps) {
   
  const IconComponent = getIcon(iconName);

  // Determinar color y flecha de tendencia (R13)
  const getTrendColor = () => {
    if (delta === undefined || delta === 0) return "text-fg-muted";
    
    const isUp = delta > 0;
    
    if (deltaType === "neutral") return "text-steel"; // Cyan neutral
    
    if (deltaType === "positive") {
      // Subir es bueno (ej. presiones, rendimientos)
      return isUp ? "text-fg" : "text-status-alarm";
    } else {
      // Subir es malo (ej. pérdidas de agua, anomalías)
      return isUp ? "text-status-alarm" : "text-fg";
    }
  };

  const trendColor = getTrendColor();

  // Generación matemática de las coordenadas del sparkline SVG
  const generateSparkline = (data: number[]) => {
    if (data.length < 2) return { line: "", area: "" };

    const min = Math.min(...data);
    const max = Math.max(...data);
    const range = max - min || 1;

    const width = 120;
    const height = 30;
    const padding = 2;

    const points = data.map((val, index) => {
      const x = (index / (data.length - 1)) * width;
      // Invertir Y para colocar máximos arriba
      const y = height - padding - ((val - min) / range) * (height - 2 * padding);
      return `${x},${y}`;
    });

    const linePath = `M ${points.join(" L ")}`;
    const areaPath = `${linePath} L ${width},${height} L 0,${height} Z`;

    return { line: linePath, area: areaPath };
  };

  const { line, area } = generateSparkline(sparklineData);

  return (
    <div className={`flex flex-col justify-between rounded-lg bg-surface-card/85 border border-fg/10 p-4   transition-all duration-300 hover:border-fg/20 relative overflow-hidden w-[220px] select-none ${className}`}>
      {/* Cabecera del KPI */}
      <div className="flex justify-between items-start">
        <span className="text-xs font-bold text-fg-muted truncate max-w-[150px]">
          {title}
        </span>
        {IconComponent && (
          <div className="p-1 rounded-md bg-surface-base border border-fg/5 text-steel">
            {/* eslint-disable-next-line react-hooks/static-components */}
            <IconComponent className="h-4 w-4" />
          </div>
        )}
      </div>

      {/* Lectura Principal */}
      <div className="flex items-baseline gap-1 mt-3">
        <span className="text-2xl font-bold tabular-nums tracking-tight tabular-nums text-fg">
          {typeof value === "number" && !Number.isInteger(value) ? value.toFixed(2) : value}
        </span>
        {unit && (
          <span className="text-xs font-bold text-fg-muted">
            {unit}
          </span>
        )}
      </div>

      {/* Tendencia & Sparkline */}
      <div className="flex items-end justify-between mt-3 gap-2">
        {/* Delta numérico */}
        {delta !== undefined ? (
          <div className={`flex items-center gap-0.5 text-xs font-bold tabular-nums ${trendColor}`}>
            <span>{delta > 0 ? "▲" : "▼"}</span>
            <span>{Math.abs(delta).toFixed(1)}%</span>
          </div>
        ) : (
          <div className="h-4"></div>
        )}

        {/* Minigráfico en fg (serie principal) */}
        {sparklineData.length > 1 && (
          <div className="w-[100px] h-[30px] opacity-75">
            <svg viewBox="0 0 120 30" width="100%" height="100%" className="overflow-visible">
              <defs>
                <linearGradient id={`spark-grad-${title.replace(/\s+/g, "-")}`} x1="0" y1="0" x2="0" y2="1">
                  <stop offset="0%" className="[stop-color:var(--fg)]" stopOpacity="0.3" />
                  <stop offset="100%" className="[stop-color:var(--fg)]" stopOpacity="0" />
                </linearGradient>
              </defs>
              {/* Degradado translúcido de relleno */}
              <path d={area} fill={`url(#spark-grad-${title.replace(/\s+/g, "-")})`} />
              {/* Trazo */}
              <path d={line} fill="none" className="stroke-fg" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" />
            </svg>
          </div>
        )}
      </div>
    </div>
  );
}
