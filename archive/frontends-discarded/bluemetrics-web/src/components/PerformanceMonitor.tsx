import { useState, useEffect } from 'react';

interface PerformanceMetrics {
  memoryUsed: number;
  memoryTotal: number;
}

export function PerformanceMonitor() {
  const [metrics, setMetrics] = useState<PerformanceMetrics | null>(null);
  
  useEffect(() => {
    const interval = setInterval(() => {
      const memory = (performance as any).memory;
      if (memory) {
        setMetrics({
          memoryUsed: Math.round(memory.usedJSHeapSize / 1024 / 1024),
          memoryTotal: Math.round(memory.totalJSHeapSize / 1024 / 1024)
        });
      }
    }, 1000);
    
    return () => clearInterval(interval);
  }, []);
  
  if (!metrics) return null;
  
  const memoryPercent = (metrics.memoryUsed / metrics.memoryTotal) * 100;
  const isHighMemory = memoryPercent > 80;
  
  return (
    <div className={`p-2 rounded-md flex items-center gap-2 ${isHighMemory ? 'bg-red-100 text-red-800' : 'bg-gray-100 text-gray-800'}`}>
      <span className="text-sm font-medium">💾 Memoria: {metrics.memoryUsed}MB / {metrics.memoryTotal}MB</span>
      {isHighMemory && (
        <span className="text-xs font-bold text-red-600">⚠️ Uso alto, considere recargar</span>
      )}
    </div>
  );
}
