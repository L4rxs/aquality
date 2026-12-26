// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"use client";

import React from "react";
import { motion } from "framer-motion";

type TankLevelProps = {
  value: number; // Current level in metres (0 to 5)
  maxLevel?: number; // Maximum operating level (e.g. 4.5m)
  minLevel?: number; // Minimum operating level (e.g. 0.8m)
  capacity?: number; // Total capacity of the tank (e.g. 5.0m)
  title?: string;
};

// Vertical tank level indicator with a colour gradient and alarms
export default function TankLevel({
  value,
  maxLevel = 4.5,
  minLevel = 0.8,
  capacity = 5.0,
  title = "Nivel del Tanque",
}: TankLevelProps) {
  // Clamp the value to the operating limits
  const normalizedValue = Math.min(Math.max(value, 0), capacity);
  const percentage = (normalizedValue / capacity) * 100;

  // Work out the hydraulic status
  const getStatus = (val: number) => {
    if (val >= maxLevel) return "high";
    if (val <= minLevel) return "low";
    return "normal";
  };

  const status = getStatus(normalizedValue);

  // Palette of dynamic gradients by status (R13)
  const statusColors = {
    normal: "from-steel to-data-alt", // Optimal (cyan to violet)
    high: "from-status-warning to-status-alarm", // Overfill / overflow alert
    low: "from-status-alarm to-status-alarm", // Emptying alert
  };

  const currentGradient = statusColors[status];

  return (
    <div className="flex flex-col rounded-lg bg-surface-card/85 border border-fg/10 p-4 transition-all duration-300 hover:border-fg/20 w-[190px] h-[300px] select-none">
      {/* Top title */}
      <span className="text-xs font-semibold text-fg-muted mb-3 text-center truncate w-full">
        {title}
      </span>

      {/* Container of the vertical tank */}
      <div className="flex flex-1 items-center justify-between gap-2 relative">
        {/* Graduated scale on the left */}
        <div className="relative h-[190px] flex-1 text-xs tabular-nums text-fg-muted">
          {/* Total capacity */}
          <div className="absolute top-0 left-0 flex items-center gap-1">
            <span className="h-[1px] w-1.5 bg-fg/20"></span>
            <span>{capacity.toFixed(1)}m</span>
          </div>

          {/* Maximum limit */}
          <div 
            className="absolute left-0 flex items-center gap-1 text-status-alarm font-bold"
            style={{ top: `${(1 - maxLevel / capacity) * 190}px` }}
          >
            <span className="h-[1px] w-2.5 bg-status-alarm"></span>
            <span>MAX ({maxLevel.toFixed(1)}m)</span>
          </div>

          {/* Minimum limit */}
          <div 
            className="absolute left-0 flex items-center gap-1 text-status-alarm font-bold"
            style={{ top: `${(1 - minLevel / capacity) * 190}px` }}
          >
            <span className="h-[1px] w-2.5 bg-status-alarm"></span>
            <span>MIN ({minLevel.toFixed(1)}m)</span>
          </div>

          {/* Absolute zero */}
          <div className="absolute bottom-0 left-0 flex items-center gap-1">
            <span className="h-[1px] w-1.5 bg-fg/20"></span>
            <span>0.0m</span>
          </div>
        </div>

        {/* Body of the tank (centre) */}
        <div className="relative w-8 h-[190px] rounded-md bg-surface-base border border-fg/10 overflow-hidden flex items-end">
          {/* Animated liquid body */}
          <motion.div
            className={`w-full bg-gradient-to-t ${currentGradient} rounded-b-sm relative`}
            initial={{ height: 0 }}
            animate={{ height: `${percentage}%` }}
            transition={{ type: "spring", stiffness: 60, damping: 15 }}
          >
            {/* Surface wave effect */}
            <div className="absolute top-0 left-0 right-0 h-1 bg-fg/30 rounded-t-full"></div>
          </motion.div>
        </div>

        {/* Digital indicators on the right */}
        <div className="flex flex-col justify-center items-start gap-0.5 w-[65px] pl-1">
          <span className="text-xs text-fg-muted font-bold">Lectura</span>
          <span className="text-lg font-bold tabular-nums tracking-tight tabular-nums text-fg leading-none">
            {normalizedValue.toFixed(2)}m
          </span>
          <span className="text-xs tabular-nums text-steel tabular-nums mt-0.5">
            {percentage.toFixed(0)}%
          </span>
        </div>
      </div>

      {/* Operating status alert (R13) */}
      <div className="mt-3 text-center h-4">
        {status === "high" && (
          <span className="text-xs font-bold text-status-alarm">
            ⚠️ Alarma Rebose
          </span>
        )}
        {status === "low" && (
          <span className="text-xs font-bold text-status-alarm">
            ⚠️ Alarma Vacío
          </span>
        )}
        {status === "normal" && (
          <span className="text-xs font-bold text-fg">
            ✓ Nivel Normal
          </span>
        )}
      </div>
    </div>
  );
}
