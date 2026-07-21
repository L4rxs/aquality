// Panel de control individual para operar una válvula
// Implementa confirmación en dos pasos y llamada a la API (Sprint 4)

import { useState } from 'react';
import { Text, Badge } from '@itwin/itwinui-react';
import { operarValvula } from '@/lib/api/endpoints';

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
    <div style={containerStyle}>
      <div style={headerStyle}>
        <Text style={titleStyle}>Válvula {valvulaId}</Text>
        <Badge style={{ backgroundColor: estadoActual === 'open' ? '#4caf50' : '#f44336', color: '#fff' }}>
          {estadoActual.toUpperCase()}
        </Badge>
      </div>

      {error && (
        <div style={errorStyle}>
          <Text style={{ fontSize: 11, color: '#f44336' }}>{error}</Text>
        </div>
      )}

      {!showConfirm ? (
        <button
          onClick={() => setShowConfirm(true)}
          style={{ ...buttonStyle, backgroundColor: 'var(--scada-bg-secondary)', color: 'var(--scada-text-primary)' }}
        >
          Solicitar {targetEstado === 'open' ? 'Apertura' : 'Cierre'}
        </button>
      ) : (
        <div style={confirmContainerStyle}>
          <Text style={{ fontSize: 11, color: 'var(--scada-warning)', marginBottom: 8 }}>
            ⚠️ La operación requiere simulación previa
          </Text>
          <div style={confirmActionsStyle}>
            <button
              onClick={() => setShowConfirm(false)}
              disabled={loading}
              style={{ ...buttonStyle, backgroundColor: 'transparent', color: 'var(--scada-text-muted)' }}
            >
              Cancelar
            </button>
            <button
              onClick={handleOperate}
              disabled={loading}
              style={{ ...buttonStyle, backgroundColor: 'var(--scada-accent)', color: '#0a1628' }}
            >
              {loading ? 'Simulando...' : 'Confirmar'}
            </button>
          </div>
        </div>
      )}
    </div>
  );
}

// ── Estilos ─────────────────────────────────────────────────────────────

const containerStyle: React.CSSProperties = {
  display: 'flex',
  flexDirection: 'column',
  padding: 14,
  backgroundColor: 'var(--scada-bg-surface)',
  borderRadius: 6,
  border: '1px solid var(--scada-border)',
  gap: 12,
};

const headerStyle: React.CSSProperties = {
  display: 'flex',
  alignItems: 'center',
  justifyContent: 'space-between',
};

const titleStyle: React.CSSProperties = {
  fontSize: 14,
  fontWeight: 600,
  color: 'var(--scada-text-primary)',
  fontFamily: 'var(--scada-font-mono)',
};

const errorStyle: React.CSSProperties = {
  padding: 8,
  backgroundColor: 'rgba(244, 67, 54, 0.1)',
  borderRadius: 4,
  borderLeft: '2px solid #f44336',
};

const buttonStyle: React.CSSProperties = {
  padding: '8px 12px',
  borderRadius: 4,
  border: '1px solid var(--scada-border)',
  fontSize: 12,
  fontWeight: 600,
  cursor: 'pointer',
  fontFamily: 'var(--scada-font-family)',
  transition: 'opacity 150ms',
  flex: 1,
};

const confirmContainerStyle: React.CSSProperties = {
  display: 'flex',
  flexDirection: 'column',
  padding: 10,
  backgroundColor: 'rgba(255, 152, 0, 0.05)',
  border: '1px solid var(--scada-warning)',
  borderRadius: 4,
};

const confirmActionsStyle: React.CSSProperties = {
  display: 'flex',
  gap: 8,
};
