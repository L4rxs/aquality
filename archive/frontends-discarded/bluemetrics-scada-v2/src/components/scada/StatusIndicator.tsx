import React from 'react';
import { cn } from '@/lib/utils';

export type StatusType = 'normal' | 'warning' | 'alarm' | 'info' | 'offline';

export interface StatusIndicatorProps extends React.HTMLAttributes<HTMLDivElement> {
  status: StatusType;
  showLabel?: boolean;
  label?: string;
}

export const StatusIndicator: React.FC<StatusIndicatorProps> = ({ 
  status, 
  showLabel = false, 
  label, 
  className, 
  ...props 
}) => {
  const isPulsing = status === 'alarm';
  
  const statusColors: Record<StatusType, string> = {
    normal: 'bg-emerald-500',
    warning: 'bg-amber-500',
    alarm: 'bg-red-500',
    info: 'bg-blue-500',
    offline: 'bg-gray-500',
  };

  const bgClass = statusColors[status];

  return (
    <div className={cn("flex items-center gap-2", className)} {...props}>
      <div className="relative flex h-2.5 w-2.5">
        {isPulsing && (
          <span className={cn("animate-ping absolute inline-flex h-full w-full rounded-full opacity-75", bgClass)}></span>
        )}
        <span className={cn("relative inline-flex rounded-full h-2.5 w-2.5", bgClass)}></span>
      </div>
      {showLabel && (
        <span className="text-xs font-medium text-gray-700 dark:text-gray-300 capitalize">
          {label || status}
        </span>
      )}
    </div>
  );
};
