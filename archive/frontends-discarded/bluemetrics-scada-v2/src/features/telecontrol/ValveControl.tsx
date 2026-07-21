// Panel de control individual para operar una válvula
// Implementa confirmación en dos pasos y llamada a la API (Sprint 4)

import { useState } from 'react';
import { operarValvula } from '@/lib/api/endpoints';
import { Badge } from '@/components/ui/badge';
import { cn } from '@/lib/utils';

interface ValveControlProps {
  valvulaId: string;
  estadoActual: 'open' | 'closed';
  onOperateStart: () => void;
  onOperateSuccess: (comandoId: number) => void;
}

export function ValveControl({ valvulaId, estadoActual, onOperateStart, onOperateSuccess }: ValveControlProps) {
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [showConfirm, setShowConfirm] = useState(false);
  
  const targetEstado = estadoActual === 'open' ? 'closed' : 'open';

  const handleOperate = async () => {
    setLoading(true);
    setError(null);
    onOperateStart();

    try {
      // POST /api/v1/scada/control/valvula/{valvulaId}
      const result = await operarValvula(valvulaId, targetEstado);
      onOperateSuccess(result.comando_id);
      setShowConfirm(false);
    } catch (err) {
      const message = err instanceof Error ? err.message : 'Error al operar válvula';
      setError(message);
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="flex flex-col gap-3 p-3.5 bg-bg-surface rounded-md border border-border-default">
      <div className="flex items-center justify-between">
        <span className="text-sm font-semibold font-mono text-text-primary">
          Válvula {valvulaId}
        </span>
        <Badge className={cn("text-white", estadoActual === 'open' ? 'bg-emerald-500 hover:bg-emerald-600' : 'bg-red-500 hover:bg-red-600')}>
          {estadoActual.toUpperCase()}
        </Badge>
      </div>

      {error && (
        <div className="p-2 bg-red-500/10 rounded-md border-l-2 border-red-500">
          <span className="text-[11px] text-red-500">{error}</span>
        </div>
      )}

      {!showConfirm ? (
        <button
          onClick={() => setShowConfirm(true)}
          className="w-full py-2 px-3 rounded-md border border-border-default bg-bg-secondary text-text-primary text-xs font-semibold hover:bg-bg-surface transition-colors"
        >
          Solicitar {targetEstado === 'open' ? 'Apertura' : 'Cierre'}
        </button>
      ) : (
        <div className="flex flex-col p-2.5 bg-orange-500/5 border border-orange-500 rounded-md">
          <span className="text-[11px] text-orange-400 mb-2">
            ⚠️ La operación requiere simulación previa
          </span>
          <div className="flex gap-2">
            <button
              onClick={() => setShowConfirm(false)}
              disabled={loading}
              className="flex-1 py-2 px-3 rounded-md border border-border-default bg-transparent text-text-muted text-xs font-semibold hover:text-text-primary transition-colors disabled:opacity-50"
            >
              Cancelar
            </button>
            <button
              onClick={handleOperate}
              disabled={loading}
              className="flex-1 py-2 px-3 rounded-md bg-cyan-400 text-bg-surface text-xs font-semibold hover:bg-cyan-500 transition-colors disabled:opacity-50"
            >
              {loading ? 'Simulando...' : 'Confirmar'}
            </button>
          </div>
        </div>
      )}
    </div>
  );
}
