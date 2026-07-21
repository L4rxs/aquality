// Barra superior del HMI SCADA — muestra estado del sistema en tiempo real
// Incluye: logo, estado del backend, badge de alarmas y reloj

import { useEffect, useState } from 'react';
import { Badge } from '@itwin/itwinui-react';
import { checkHealth } from '@/lib/api/endpoints';

// ── Componente TopBar ───────────────────────────────────────────────────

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

    // Verificar inmediatamente y luego cada 30 segundos
    checkBackend();
    const interval = setInterval(checkBackend, 30_000);
    return () => clearInterval(interval);
  }, []);

  // Reloj en tiempo real (se actualiza cada segundo)
  useEffect(() => {
    const interval = setInterval(() => setCurrentTime(new Date()), 1000);
    return () => clearInterval(interval);
  }, []);

  // Formato de hora para el reloj (24h, estilo industrial)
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

  return (
    <header style={topBarStyle}>
      {/* Título del módulo activo */}
      <div style={titleSectionStyle}>
        <span style={titleStyle}>BlueMetrics</span>
        <span style={subtitleStyle}>SCADA / HMI</span>
      </div>

      {/* Indicadores de estado */}
      <div style={statusSectionStyle}>
        {/* Estado del backend */}
        <div style={statusItemStyle}>
          <span
            style={{
              ...statusDotStyle,
              backgroundColor:
                backendOnline === null
                  ? 'var(--scada-warning)'
                  : backendOnline
                    ? 'var(--scada-normal)'
                    : 'var(--scada-alarm)',
            }}
            className={backendOnline === null ? 'scada-pulse' : undefined}
          />
          <span style={statusLabelStyle}>
            API {backendOnline === null ? '...' : backendOnline ? 'Online' : 'Offline'}
          </span>
        </div>

        {/* Separator */}
        <div style={separatorStyle} />

        {/* Badge de alarmas (placeholder para Sprint 2) */}
        <div style={statusItemStyle}>
          <Badge backgroundColor="negative">0</Badge>
          <span style={statusLabelStyle}>Alarmas</span>
        </div>

        {/* Separator */}
        <div style={separatorStyle} />

        {/* Reloj */}
        <div style={clockStyle}>
          <span style={timeStyle}>{timeString}</span>
          <span style={dateStyle}>{dateString}</span>
        </div>
      </div>
    </header>
  );
}

// ── Estilos ─────────────────────────────────────────────────────────────

const topBarStyle: React.CSSProperties = {
  height: 'var(--scada-topbar-height)',
  minHeight: 'var(--scada-topbar-height)',
  backgroundColor: 'var(--scada-bg-secondary)',
  borderBottom: '1px solid var(--scada-border)',
  display: 'flex',
  alignItems: 'center',
  justifyContent: 'space-between',
  padding: '0 20px',
  zIndex: 'var(--scada-z-topbar)' as unknown as number,
};

const titleSectionStyle: React.CSSProperties = {
  display: 'flex',
  alignItems: 'baseline',
  gap: 8,
};

const titleStyle: React.CSSProperties = {
  fontWeight: 700,
  fontSize: 15,
  color: 'var(--scada-text-primary)',
  letterSpacing: '-0.01em',
};

const subtitleStyle: React.CSSProperties = {
  fontSize: 11,
  color: 'var(--scada-text-muted)',
  fontWeight: 500,
  textTransform: 'uppercase',
  letterSpacing: '0.08em',
};

const statusSectionStyle: React.CSSProperties = {
  display: 'flex',
  alignItems: 'center',
  gap: 16,
};

const statusItemStyle: React.CSSProperties = {
  display: 'flex',
  alignItems: 'center',
  gap: 6,
};

const statusDotStyle: React.CSSProperties = {
  width: 8,
  height: 8,
  borderRadius: '50%',
  flexShrink: 0,
};

const statusLabelStyle: React.CSSProperties = {
  fontSize: 12,
  color: 'var(--scada-text-secondary)',
  fontWeight: 500,
};

const separatorStyle: React.CSSProperties = {
  width: 1,
  height: 20,
  backgroundColor: 'var(--scada-border)',
};

const clockStyle: React.CSSProperties = {
  display: 'flex',
  flexDirection: 'column',
  alignItems: 'flex-end',
  lineHeight: 1.2,
};

const timeStyle: React.CSSProperties = {
  fontSize: 14,
  fontWeight: 600,
  color: 'var(--scada-text-primary)',
  fontFamily: 'var(--scada-font-mono)',
  fontVariantNumeric: 'tabular-nums',
};

const dateStyle: React.CSSProperties = {
  fontSize: 10,
  color: 'var(--scada-text-muted)',
};
