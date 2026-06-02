"use client";

import React from "react";
import { motion } from "framer-motion";

type TankLevelProps = {
  value: number; // Nivel actual en metros (0 a 5)
  maxLevel?: number; // Nivel máximo operativo (ej. 4.5m)
  minLevel?: number; // Nivel mínimo operativo (ej. 0.8m)
  capacity?: number; // Capacidad total del tanque (ej. 5.0m)
  title?: string;
};

// Indicador vertical de nivel de tanque con gradiente de color y alarmas
export default function TankLevel({
  value,
  maxLevel = 4.5,
  minLevel = 0.8,
  capacity = 5.0,
  title = "Nivel del Tanque",
}: TankLevelProps) {
  // Limitar el valor a los extremos operacionales
  const normalizedValue = Math.min(Math.max(value, 0), capacity);
  const percentage = (normalizedValue / capacity) * 100;

  // Determinar estado hidráulico
  const getStatus = (val: number) => {
    if (val >= maxLevel) return "high";
    if (val <= minLevel) return "low";
    return "normal";
  };

  const status = getStatus(normalizedValue);

  // Paleta de gradientes dinámicos según estado (R13)
  const statusColors = {
    normal: "from-[#06B6D4] to-[#8B5CF6]", // Óptimo (Cyan a Violeta)
    high: "from-[#F59E0B] to-[#EF4444]", // Alerta sobrellenado / rebose
    low: "from-[#EF4444] to-[#EF4444]", // Alerta vaciado
  };

  const currentGradient = statusColors[status];

  return (
    <div className="flex flex-col rounded-xl bg-[#111827]/85 border border-white/10 p-4 shadow-xl backdrop-blur-md transition-all duration-300 hover:border-white/20 w-[190px] h-[300px] select-none">
      {/* Título superior */}
      <span className="text-[10px] font-semibold uppercase tracking-wider text-[#9CA3AF] mb-3 text-center truncate w-full">
        {title}
      </span>

      {/* Contenedor del Tanque Vertical */}
      <div className="flex flex-1 items-center justify-between gap-2 relative">
        {/* Escala graduada a la izquierda */}
        <div className="relative h-[190px] flex-1 text-[8px] font-mono text-[#9CA3AF]">
          {/* Capacidad total */}
          <div className="absolute top-0 left-0 flex items-center gap-1">
            <span className="h-[1px] w-1.5 bg-white/20"></span>
            <span>{capacity.toFixed(1)}m</span>
          </div>

          {/* Límite Máximo */}
          <div 
            className="absolute left-0 flex items-center gap-1 text-[#EF4444] font-bold"
            style={{ top: `${(1 - maxLevel / capacity) * 190}px` }}
          >
            <span className="h-[1px] w-2.5 bg-[#EF4444]"></span>
            <span>MAX ({maxLevel.toFixed(1)}m)</span>
          </div>

          {/* Límite Mínimo */}
          <div 
            className="absolute left-0 flex items-center gap-1 text-[#EF4444] font-bold"
            style={{ top: `${(1 - minLevel / capacity) * 190}px` }}
          >
            <span className="h-[1px] w-2.5 bg-[#EF4444]"></span>
            <span>MIN ({minLevel.toFixed(1)}m)</span>
          </div>

          {/* Cero absoluto */}
          <div className="absolute bottom-0 left-0 flex items-center gap-1">
            <span className="h-[1px] w-1.5 bg-white/20"></span>
            <span>0.0m</span>
          </div>
        </div>

        {/* Cuerpo del Tanque (Centro) */}
        <div className="relative w-8 h-[190px] rounded-md bg-[#0A0E1A] border border-white/10 overflow-hidden flex items-end">
          {/* Cuerpo líquido animado */}
          <motion.div
            className={`w-full bg-gradient-to-t ${currentGradient} rounded-b-sm relative`}
            initial={{ height: 0 }}
            animate={{ height: `${percentage}%` }}
            transition={{ type: "spring", stiffness: 60, damping: 15 }}
          >
            {/* Efecto de oleaje superficial */}
            <div className="absolute top-0 left-0 right-0 h-1 bg-white/30 animate-pulse rounded-t-full"></div>
          </motion.div>
        </div>

        {/* Indicadores digitales a la derecha */}
        <div className="flex flex-col justify-center items-start gap-0.5 w-[65px] pl-1">
          <span className="text-[9px] text-[#9CA3AF] uppercase font-bold tracking-wider">Lectura</span>
          <span className="text-lg font-bold font-mono tracking-tight tabular-nums text-[#F9FAFB] leading-none">
            {normalizedValue.toFixed(2)}m
          </span>
          <span className="text-[10px] font-mono text-[#06B6D4] tabular-nums mt-0.5">
            {percentage.toFixed(0)}%
          </span>
        </div>
      </div>

      {/* Alerta de estado operacional (R13) */}
      <div className="mt-3 text-center h-4">
        {status === "high" && (
          <span className="text-[9px] font-bold text-[#EF4444] uppercase tracking-wider animate-pulse">
            ⚠️ Alarma Rebose
          </span>
        )}
        {status === "low" && (
          <span className="text-[9px] font-bold text-[#EF4444] uppercase tracking-wider animate-pulse">
            ⚠️ Alarma Vacío
          </span>
        )}
        {status === "normal" && (
          <span className="text-[9px] font-bold text-[#10B981] uppercase tracking-wider">
            ✓ Nivel Normal
          </span>
        )}
      </div>
    </div>
  );
}
