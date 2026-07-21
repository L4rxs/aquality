import React from 'react';
import { cn } from '@/lib/utils';

export interface FloatingPanelProps extends React.HTMLAttributes<HTMLDivElement> {}

export const FloatingPanel = React.forwardRef<HTMLDivElement, FloatingPanelProps>(
  ({ className, children, ...props }, ref) => {
    return (
      <div
        ref={ref}
        className={cn(
          "bg-gray-900/85 dark:bg-[#111827]/85 backdrop-blur-md",
          "border border-gray-200/10 dark:border-white/10",
          "rounded-lg shadow-xl",
          className
        )}
        {...props}
      >
        {children}
      </div>
    );
  }
);
FloatingPanel.displayName = 'FloatingPanel';
