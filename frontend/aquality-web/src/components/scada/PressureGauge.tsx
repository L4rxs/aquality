// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"use client";

import React from "react";
import { motion } from "framer-motion";

type PressureGaugeProps = {
  value: number; // Presión en mca (0 a 60)
  title?: string;
  size?: number; // Tamaño en px
};

// Medidor circular de presión hidráulica (SVG + Aguja animada)
export default function PressureGauge({
  value,
  title = "Presión de Red",
  size = 180,
}: PressureGaugeProps) {
  // Limitar valor entre 0 y 60
  const normalizedValue = Math.min(Math.max(value, 0), 60);

  // Mapear valor (0-60) a ángulo de aguja (-140deg a 140deg)
  const angle = (normalizedValue / 60) * 280 - 140;

  // Determinar color según umbrales (R13: semáforo de estados)
  const getColor = (val: number) => {
    if (val < 10) return "#FF4D4D"; // Alarma / Bajo
    if (val > 35) return "#F2B233"; // Warning / Alto
    return "#A8AFB7"; // Normal / Óptimo
  };

  const statusColor = getColor(normalizedValue);

  return (
    <div
      className="flex flex-col items-center justify-center rounded-lg bg-surface-card/85 border border-fg/10 p-4 transition-all duration-300 hover:border-fg/20"
      style={{ width: size, height: size + 20 }}
    >
      {/* Título contextual */}
      <span className="text-xs font-semibold text-fg-muted mb-2 text-center truncate w-full">
        {title}
      </span>

      {/* Contenedor del reloj del gauge */}
      <div className="relative" style={{ width: size - 40, height: size - 40 }}>
        <svg viewBox="0 0 120 120" className="w-full h-full transform -rotate-90">
          {/* Sombra interna de cristal */}
          <circle cx="60" cy="60" r="54" fill="#141618" fillOpacity="0.4" />
          
          {/* Fondo del arco circular de presión */}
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

          {/* Zona estática: Baja presión (Rojo) */}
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

          {/* Zona estática: Óptimo (Verde) */}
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

          {/* Zona estática: Alta presión (Naranja) */}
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

          {/* Indicador de arco dinámico de presión real */}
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

          {/* Centro del reloj (Eje central) */}
          <circle cx="60" cy="60" r="5" fill="#8FB8DE" />
          <circle cx="60" cy="60" r="2.5" fill="#141618" />
        </svg>

        {/* Aguja magnética con rotación animada */}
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

        {/* Marcación digital en la base */}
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
