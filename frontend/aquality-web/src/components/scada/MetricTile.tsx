// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"use client";

import React from "react";
import * as Lucide from "lucide-react";

type MetricTileProps = {
  title: string;
  value: string | number;
  unit?: string;
  delta?: number; // Percentage delta (e.g. +4.2 or -1.5)
  deltaType?: "positive" | "negative" | "neutral"; // positive = going up is good, negative = going up is bad (e.g. leaks)
  iconName: keyof typeof Lucide;
  sparklineData?: number[];
  className?: string;
};

// Safe mapping of Lucide icons
const getIcon = (name: keyof typeof Lucide) => {
  return Lucide[name] as React.ComponentType<{ className?: string }>;
};

// High-density KPI card with a dynamic mini chart (sparkline)
export default function MetricTile({
  title,
  value,
  unit,
  delta,
  deltaType = "positive",
  iconName,
  // Without data no trend is drawn (there used to be a fixed decorative series)
  sparklineData = [],
  className = "",
}: MetricTileProps) {
   
  const IconComponent = getIcon(iconName);

  // Work out the colour and the trend arrow (R13)
  const getTrendColor = () => {
    if (delta === undefined || delta === 0) return "text-fg-muted";
    
    const isUp = delta > 0;
    
    if (deltaType === "neutral") return "text-steel"; // Cyan neutral
    
    if (deltaType === "positive") {
      // Going up is good (e.g. pressures, yields)
      return isUp ? "text-fg" : "text-status-alarm";
    } else {
      // Going up is bad (e.g. water losses, anomalies)
      return isUp ? "text-status-alarm" : "text-fg";
    }
  };

  const trendColor = getTrendColor();

  // Computes the coordinates of the SVG sparkline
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
      // Flip Y so the maxima are on top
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
      {/* KPI header */}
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

      {/* Main reading */}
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

      {/* Trend and sparkline */}
      <div className="flex items-end justify-between mt-3 gap-2">
        {/* Numeric delta */}
        {delta !== undefined ? (
          <div className={`flex items-center gap-0.5 text-xs font-bold tabular-nums ${trendColor}`}>
            <span>{delta > 0 ? "▲" : "▼"}</span>
            <span>{Math.abs(delta).toFixed(1)}%</span>
          </div>
        ) : (
          <div className="h-4"></div>
        )}

        {/* Mini chart in fg (main series) */}
        {sparklineData.length > 1 && (
          <div className="w-[100px] h-[30px] opacity-75">
            <svg viewBox="0 0 120 30" width="100%" height="100%" className="overflow-visible">
              <defs>
                <linearGradient id={`spark-grad-${title.replace(/\s+/g, "-")}`} x1="0" y1="0" x2="0" y2="1">
                  <stop offset="0%" className="[stop-color:var(--fg)]" stopOpacity="0.3" />
                  <stop offset="100%" className="[stop-color:var(--fg)]" stopOpacity="0" />
                </linearGradient>
              </defs>
              {/* Translucent fill gradient */}
              <path d={area} fill={`url(#spark-grad-${title.replace(/\s+/g, "-")})`} />
              {/* Stroke */}
              <path d={line} fill="none" className="stroke-fg" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" />
            </svg>
          </div>
        )}
      </div>
    </div>
  );
}
