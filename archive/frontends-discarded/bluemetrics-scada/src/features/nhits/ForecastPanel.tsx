// Panel de predicción N-HiTS — histórico 7d + predicción 24h + IC 95%
// Se carga cuando hay un nodo seleccionado en el mapa o tabla de anomalías
// Muestra métricas del modelo (versión, MAE de validación)

import { Text, Badge } from '@itwin/itwinui-react';
import { useForecast } from '@/hooks/useForecast';
import { useScadaStore } from '@/store/scadaStore';
import { ForecastChart } from './ForecastChart';

export function ForecastPanel() {
  const selectedNodeId = useScadaStore((s) => s.selectedNodeId);

  const { forecast, loading, error } = useForecast({
    nodoId: selectedNodeId,
  });

  return (
    <div style={panelStyle}>
      {/* Header */}
      <div style={headerStyle}>
        <div style={headerLeftStyle}>
          <Text style={titleStyle}>N-HiTS — Predicción de Demanda</Text>
          {selectedNodeId && (
            <Badge>
              {`Nodo: ${selectedNodeId}`}
            </Badge>
          )}
        </div>
        {forecast && (
          <div style={metaStyle}>
            <Text style={metaTextStyle}>
              Modelo v{forecast.modelo_version}
            </Text>
            <Text style={metaTextStyle}>
              MAE: {forecast.mae_validacion.toFixed(4)} L/s
            </Text>
          </div>
        )}
      </div>

      {/* Estado: sin selección */}
      {!selectedNodeId && (
        <div style={emptyStateStyle}>
          <Text style={{ color: 'var(--scada-text-muted)', fontSize: 13 }}>
            Seleccione un nodo en el mapa o en la tabla de anomalías para ver la predicción de demanda
          </Text>
        </div>
      )}

      {/* Estado: cargando */}
      {selectedNodeId && loading && (
        <div style={emptyStateStyle}>
          <Text style={{ color: 'var(--scada-text-muted)' }}>
            Cargando predicción N-HiTS para {selectedNodeId}...
          </Text>
        </div>
      )}

      {/* Estado: error */}
      {error && (
        <div style={emptyStateStyle}>
          <Text style={{ color: 'var(--scada-alarm)', fontSize: 13 }}>
            ⚠️ Error: {error}
          </Text>
        </div>
      )}

      {/* Gráfico de predicción */}
      {forecast && !loading && (
        <div style={chartContainerStyle}>
          <ForecastChart forecast={forecast} height={360} />

          {/* Leyenda explicativa */}
          <div style={legendStyle}>
            <div style={legendItemStyle}>
              <span style={{ ...legendDot, backgroundColor: '#4fc3f7' }} />
              <Text style={legendTextStyle}>
                Histórico ({forecast.historico.length} puntos, 7 días)
              </Text>
            </div>
            <div style={legendItemStyle}>
              <span style={{ ...legendDot, backgroundColor: '#66bb6a' }} />
              <Text style={legendTextStyle}>
                Predicción ({forecast.prediccion.length} puntos, 24h)
              </Text>
            </div>
            <div style={legendItemStyle}>
              <span style={{ ...legendDot, backgroundColor: 'rgba(158,158,158,0.4)' }} />
              <Text style={legendTextStyle}>
                Intervalo de Confianza 95%
              </Text>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}

// ── Estilos ─────────────────────────────────────────────────────────────

const panelStyle: React.CSSProperties = {
  display: 'flex',
  flexDirection: 'column',
  height: '100%',
  padding: 16,
  gap: 12,
  overflow: 'hidden',
};

const headerStyle: React.CSSProperties = {
  display: 'flex',
  alignItems: 'center',
  justifyContent: 'space-between',
  flexShrink: 0,
};

const headerLeftStyle: React.CSSProperties = {
  display: 'flex',
  alignItems: 'center',
  gap: 10,
};

const titleStyle: React.CSSProperties = {
  fontSize: 16,
  fontWeight: 700,
  color: 'var(--scada-text-primary)',
};

const metaStyle: React.CSSProperties = {
  display: 'flex',
  gap: 12,
};

const metaTextStyle: React.CSSProperties = {
  fontSize: 11,
  color: 'var(--scada-text-muted)',
  fontFamily: 'var(--scada-font-mono)',
};

const emptyStateStyle: React.CSSProperties = {
  display: 'flex',
  alignItems: 'center',
  justifyContent: 'center',
  flex: 1,
  textAlign: 'center',
};

const chartContainerStyle: React.CSSProperties = {
  flex: 1,
  display: 'flex',
  flexDirection: 'column',
  gap: 12,
  backgroundColor: 'var(--scada-bg-surface)',
  borderRadius: 6,
  border: '1px solid var(--scada-border)',
  padding: '12px 16px',
  minHeight: 0,
};

const legendStyle: React.CSSProperties = {
  display: 'flex',
  gap: 20,
  justifyContent: 'center',
  padding: '4px 0',
};

const legendItemStyle: React.CSSProperties = {
  display: 'flex',
  alignItems: 'center',
  gap: 6,
};

const legendDot: React.CSSProperties = {
  width: 10,
  height: 3,
  borderRadius: 2,
  flexShrink: 0,
};

const legendTextStyle: React.CSSProperties = {
  fontSize: 11,
  color: 'var(--scada-text-secondary)',
};
