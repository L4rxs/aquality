import React from 'react';
import { cn } from '@/lib/utils';

export interface PressureGaugeProps {
  value: number; // in mca
  className?: string;
  size?: number;
}

export const PressureGauge: React.FC<PressureGaugeProps> = ({ value, className, size = 120 }) => {
  // Colores semáforo: <10 mca rojo, 10-20 ámbar, >20 verde
  let statusColor = "text-red-500";
  if (value >= 20) statusColor = "text-emerald-500";
  else if (value >= 10) statusColor = "text-amber-500";

  const strokeWidth = 8;
  const radius = (size - strokeWidth) / 2;
  const circumference = radius * 2 * Math.PI;
  // Let's cap the visual max at 40mca for the gauge arc
  const maxVal = 40;
  const percent = Math.min(Math.max(value / maxVal, 0), 1);
  const strokeDashoffset = circumference - percent * circumference;

  return (
    <div className={cn("relative flex items-center justify-center", className)} style={{ width: size, height: size }}>
      <svg width={size} height={size} className="transform -rotate-90">
        <defs>
          <linearGradient id="cyan-violet-grad" x1="0%" y1="0%" x2="100%" y2="100%">
            <stop offset="0%" stopColor="#06B6D4" />
            <stop offset="100%" stopColor="#8B5CF6" />
          </linearGradient>
        </defs>
        {/* Background track */}
        <circle
          cx={size / 2}
          cy={size / 2}
          r={radius}
          fill="transparent"
          stroke="currentColor"
          className="text-gray-200 dark:text-gray-800"
          strokeWidth={strokeWidth}
        />
        {/* Value arc */}
        <circle
          cx={size / 2}
          cy={size / 2}
          r={radius}
          fill="transparent"
          stroke="url(#cyan-violet-grad)"
          strokeWidth={strokeWidth}
          strokeDasharray={circumference}
          strokeDashoffset={strokeDashoffset}
          strokeLinecap="round"
          className="transition-all duration-500 ease-out"
        />
      </svg>
      <div className="absolute flex flex-col items-center">
        <span className={cn("text-2xl font-bold tabular-nums font-sans", statusColor)}>
          {value.toFixed(1)}
        </span>
        <span className="text-xs text-gray-500 uppercase font-semibold tracking-wider">mca</span>
      </div>
    </div>
  );
};
