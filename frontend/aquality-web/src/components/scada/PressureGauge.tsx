// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"use client";

import React from "react";
import { motion } from "framer-motion";

type PressureGaugeProps = {
  value: number; // Pressure in mca (0 to 60)
  title?: string;
  size?: number; // Size in px
};

// Circular hydraulic pressure gauge (SVG + animated needle)
export default function PressureGauge({
  value,
  title = "Presión de Red",
  size = 180,
}: PressureGaugeProps) {
  // Clamp the value between 0 and 60
  const normalizedValue = Math.min(Math.max(value, 0), 60);

  // Map the value (0-60) to the needle angle (-140deg to 140deg)
  const angle = (normalizedValue / 60) * 280 - 140;

  // Work out the colour from the thresholds (R13: traffic light of states)
  const getColor = (val: number) => {
    if (val < 10) return "#FF4D4D"; // Alarma / Bajo
    if (val > 35) return "#F2B233"; // Warning / Alto
    return "#A8AFB7"; // Normal / optimal
  };

  const statusColor = getColor(normalizedValue);

  return (
    <div
      className="flex flex-col items-center justify-center rounded-lg bg-surface-card/85 border border-fg/10 p-4 transition-all duration-300 hover:border-fg/20"
      style={{ width: size, height: size + 20 }}
    >
      {/* Contextual title */}
      <span className="text-xs font-semibold text-fg-muted mb-2 text-center truncate w-full">
        {title}
      </span>

      {/* Container of the gauge dial */}
      <div className="relative" style={{ width: size - 40, height: size - 40 }}>
        <svg viewBox="0 0 120 120" className="w-full h-full transform -rotate-90">
          {/* Inner glass shadow */}
          <circle cx="60" cy="60" r="54" fill="#141618" fillOpacity="0.4" />
          
          {/* Background of the circular pressure arc */}
          <circle
            cx="60"
            cy="60"
            r="46"
            fill="none"
            stroke="rgba(255, 255, 255, 0.05)"
            strokeWidth="8"
            strokeDasharray="250 360"
            strokeLinecap="round"
            className="origin-center rotate-[130deg]"
          />

          {/* Static zone: low pressure (red) */}
          <circle
            cx="60"
            cy="60"
            r="46"
            fill="none"
            stroke="#FF4D4D"
            strokeWidth="8"
            strokeDasharray="42 360"
            strokeLinecap="round"
            className="origin-center rotate-[130deg] opacity-20"
          />

          {/* Static zone: optimal (green) */}
          <circle
            cx="60"
            cy="60"
            r="46"
            fill="none"
            stroke="#A8AFB7"
            strokeWidth="8"
            strokeDasharray="104 360"
            strokeLinecap="round"
            className="origin-center rotate-[172deg] opacity-20"
          />

          {/* Static zone: high pressure (orange) */}
          <circle
            cx="60"
            cy="60"
            r="46"
            fill="none"
            stroke="#F2B233"
            strokeWidth="8"
            strokeDasharray="104 360"
            strokeLinecap="round"
            className="origin-center rotate-[276deg] opacity-20"
          />

          {/* Dynamic arc indicator of the real pressure */}
          <motion.circle
            cx="60"
            cy="60"
            r="46"
            fill="none"
            stroke={statusColor}
            strokeWidth="8"
            strokeDasharray={`${(normalizedValue / 60) * 250} 360`}
            strokeLinecap="round"
            className="origin-center rotate-[130deg]"
            animate={{ stroke: statusColor }}
            transition={{ duration: 0.5 }}
          />

          {/* Centre of the dial (central axis) */}
          <circle cx="60" cy="60" r="5" fill="#8FB8DE" />
          <circle cx="60" cy="60" r="2.5" fill="#141618" />
        </svg>

        {/* Magnetic needle with animated rotation */}
        <div
          className="absolute inset-0 flex items-center justify-center transition-transform duration-500"
          style={{ 
            transform: `rotate(${angle}deg)`,
            transitionTimingFunction: "cubic-bezier(0.34, 1.56, 0.64, 1)"
          }}
        >
          <svg viewBox="0 0 120 120" className="w-full h-full absolute inset-0 pointer-events-none">
            <path
              d="M58 60 L60 20 L62 60 Z"
              fill={statusColor}
              className=""
            />
          </svg>
        </div>

        {/* Digital reading at the base */}
        <div className="absolute bottom-2 left-0 right-0 flex flex-col items-center justify-center">
          <span
            className="text-xl font-bold tabular-nums tracking-tight tabular-nums transition-colors duration-500"
            style={{ color: statusColor }}
          >
            {normalizedValue.toFixed(1)}
          </span>
          <span className="text-xs font-semibold text-fg-muted">
            mca
          </span>
        </div>
      </div>
    </div>
  );
}
