// Barra superior del HMI SCADA — muestra estado del sistema en tiempo real
// Overlay flotante en la esquina superior derecha

import { useEffect, useState } from 'react';
import { checkHealth } from '@/lib/api/endpoints';
import { FloatingPanel } from '@/components/scada/FloatingPanel';
import { Activity } from 'lucide-react';
import { StatusIndicator } from '@/components/scada/StatusIndicator';
import { Badge } from '@/components/ui/badge';

export function TopBar() {
  const [backendOnline, setBackendOnline] = useState<boolean | null>(null);
  const [currentTime, setCurrentTime] = useState(new Date());

  // Verificación periódica del estado del backend
  useEffect(() => {
    const checkBackend = async () => {
      try {
        await checkHealth();
        setBackendOnline(true);
      } catch {
        setBackendOnline(false);
      }
    };

    checkBackend();
    const interval = setInterval(checkBackend, 30_000);
    return () => clearInterval(interval);
  }, []);

  // Reloj en tiempo real
  useEffect(() => {
    const interval = setInterval(() => setCurrentTime(new Date()), 1000);
    return () => clearInterval(interval);
  }, []);

  const timeString = currentTime.toLocaleTimeString('es-CO', {
    hour: '2-digit',
    minute: '2-digit',
    second: '2-digit',
    hour12: false,
  });

  const dateString = currentTime.toLocaleDateString('es-CO', {
    day: '2-digit',
    month: 'short',
    year: 'numeric',
  });

  const apiStatus = backendOnline === null ? 'warning' : backendOnline ? 'normal' : 'alarm';

  return (
    <FloatingPanel className="fixed top-4 right-4 flex items-center gap-4 py-2 px-4 z-50 rounded-full">
      
      {/* Reloj */}
      <div className="flex flex-col items-end leading-tight">
        <span className="text-sm font-bold text-text-primary tabular-nums font-mono">
          {timeString}
        </span>
        <span className="text-[10px] text-text-muted">
          {dateString}
        </span>
      </div>

      <div className="w-px h-6 bg-border-subtle" />

      {/* API Status */}
      <div className="flex items-center gap-2">
        <StatusIndicator status={apiStatus} />
        <span className="text-xs font-medium text-text-secondary">
          API
        </span>
      </div>

      <div className="w-px h-6 bg-border-subtle" />

      {/* Alarmas */}
      <div className="flex items-center gap-2">
        <Activity size={16} className="text-text-muted" />
        <Badge variant="destructive" className="h-5 px-1.5 min-w-[20px] flex items-center justify-center text-[10px]">
          0
        </Badge>
      </div>

    </FloatingPanel>
  );
}
