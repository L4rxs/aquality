import React from 'react';
import { Switch } from '@/components/ui/switch';
import { cn } from '@/lib/utils';
import { Settings2 } from 'lucide-react';

export interface ValveControlProps {
  id?: string;
  isOpen: boolean;
  onToggle: (isOpen: boolean) => void;
  label?: string;
  className?: string;
}

export const ValveControl: React.FC<ValveControlProps> = ({ 
  id = "valve-control", 
  isOpen, 
  onToggle, 
  label = "Válvula Principal", 
  className 
}) => {
  return (
    <div className={cn("flex items-center justify-between p-3 rounded-lg bg-gray-50 dark:bg-gray-800/50 border border-gray-200 dark:border-gray-700/50", className)}>
      <div className="flex items-center gap-3">
        <div className={cn("p-2 rounded-full", isOpen ? "bg-cyan-500/10 text-cyan-500" : "bg-gray-500/10 text-gray-500")}>
          <Settings2 size={18} className={cn("transition-transform duration-500", isOpen && "animate-spin-slow")} />
        </div>
        <div className="flex flex-col">
          <label htmlFor={id} className="text-sm font-medium text-gray-700 dark:text-gray-200 cursor-pointer">
            {label}
          </label>
          <span className="text-xs text-gray-500 flex items-center gap-1">
            Estado: <span className={cn("font-semibold", isOpen ? "text-cyan-500" : "text-gray-500")}>
              {isOpen ? "ABIERTA" : "CERRADA"}
            </span>
          </span>
        </div>
      </div>
      
      {/* Indicador de Flujo Animado & Switch */}
      <div className="flex items-center gap-4">
        {isOpen && (
          <div className="hidden sm:flex items-center gap-1">
            <span className="h-1.5 w-1.5 rounded-full bg-cyan-500 animate-pulse delay-75"></span>
            <span className="h-1.5 w-1.5 rounded-full bg-cyan-500 animate-pulse delay-150"></span>
            <span className="h-1.5 w-1.5 rounded-full bg-cyan-500 animate-pulse delay-300"></span>
          </div>
        )}
        <Switch 
          id={id} 
          checked={isOpen} 
          onCheckedChange={onToggle} 
          className="data-[state=checked]:bg-cyan-500"
        />
      </div>
    </div>
  );
};
