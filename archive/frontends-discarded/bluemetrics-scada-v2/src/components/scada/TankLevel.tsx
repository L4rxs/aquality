import React from 'react';
import { cn } from '@/lib/utils';

export interface TankLevelProps {
  level: number; // Percentage 0-100
  height?: number; // In px
  label?: string;
  className?: string;
}

export const TankLevel: React.FC<TankLevelProps> = ({ 
  level, 
  height = 200, 
  label = "Nivel del Tanque", 
  className 
}) => {
  const percent = Math.min(Math.max(level, 0), 100);
  
  return (
    <div className={cn("flex flex-col items-center gap-2", className)}>
      <div 
        className="relative w-8 rounded-full overflow-hidden bg-gray-200 dark:bg-gray-800 border border-gray-300 dark:border-gray-700 shadow-inner"
        style={{ height }}
      >
        <div 
          className="absolute bottom-0 w-full transition-all duration-700 ease-in-out"
          style={{ 
            height: `${percent}%`,
            background: 'linear-gradient(to top, #8B5CF6, #06B6D4)'
          }}
        >
          {/* Wave effect at top of water */}
          {percent > 0 && percent < 100 && (
            <div className="absolute top-0 left-0 w-full h-1 bg-white/30 rounded-t-full"></div>
          )}
        </div>
      </div>
      
      <div className="flex flex-col items-center">
        <span className="text-xl font-bold tabular-nums text-gray-900 dark:text-gray-100">
          {percent.toFixed(1)}<span className="text-sm text-gray-500">%</span>
        </span>
        <span className="text-xs text-gray-500 font-medium uppercase">{label}</span>
      </div>
    </div>
  );
};
