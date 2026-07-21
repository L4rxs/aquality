import React from 'react';
import { Card } from '@/components/ui/card';
import { ArrowUpRight, ArrowDownRight } from 'lucide-react';
import { cn } from '@/lib/utils';

export interface MetricTileProps {
  title: string;
  value: string | number;
  unit?: string;
  delta?: number; // percentage change
  className?: string;
}

export const MetricTile: React.FC<MetricTileProps> = ({ 
  title, 
  value, 
  unit, 
  delta,
  className 
}) => {
  const isPositive = delta && delta > 0;
  const isNegative = delta && delta < 0;
  
  // Decide delta color (green for good, red for bad depends on metric usually, but let's assume up is good)
  let deltaColor = "text-gray-500";
  if (isPositive) deltaColor = "text-emerald-500";
  if (isNegative) deltaColor = "text-red-500";

  return (
    <Card className={cn("p-4 flex flex-col gap-1 bg-white dark:bg-gray-800/50 backdrop-blur-sm border-gray-200 dark:border-gray-700", className)}>
      <h3 className="text-sm font-medium text-gray-500 dark:text-gray-400">
        {title}
      </h3>
      <div className="flex items-baseline gap-2 mt-1">
        <span className="text-3xl font-bold tabular-nums text-gray-900 dark:text-gray-100">
          {value}
        </span>
        {unit && <span className="text-sm font-semibold text-gray-500">{unit}</span>}
      </div>
      
      {delta !== undefined && (
        <div className="flex items-center gap-1 mt-2">
          <div className={cn("flex items-center text-xs font-semibold", deltaColor)}>
            {isPositive && <ArrowUpRight size={14} />}
            {isNegative && <ArrowDownRight size={14} />}
            <span>{Math.abs(delta)}%</span>
          </div>
          <span className="text-xs text-gray-500">vs semana anterior</span>
        </div>
      )}
      
      {/* Mini sparkline placeholder (you could replace this with a tiny SVG or Recharts) */}
      <div className="mt-3 h-8 w-full flex items-end gap-[2px] opacity-40">
        {[40, 60, 45, 80, 55, 90, 70, 65, 85].map((h, i) => (
          <div 
            key={i} 
            className="flex-1 bg-cyan-500 rounded-t-sm" 
            style={{ height: `${h}%` }}
          />
        ))}
      </div>
    </Card>
  );
};
