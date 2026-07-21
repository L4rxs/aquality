// Dashboard de anomalías STUMPY — integra gráfico Matrix Profile + tabla virtualizada
// Click en anomalía → centra el mapa en el nodo (click-to-focus)
// Refresco automático cada 60s con indicador de última actualización

import { useCallback } from 'react';
import { Text, Badge } from '@itwin/itwinui-react';
import { useAnomalias } from '@/hooks/useAnomalias';
import { useUIStore } from '@/store/uiStore';
import { useScadaStore } from '@/store/scadaStore';
import { MatrixProfileChart } from './MatrixProfileChart';
import { AnomalyTable } from './AnomalyTable';
import type { Alerta } from '@/types/hydraulic';

export function AnomalyDashboard() {
  const municipioId = useUIStore((s) => s.municipioId);
  const selectNode = useScadaStore((s) => s.selectNode);
  const setActivePage = useUIStore((s) => s.setActivePage);
  const setPropertiesPanelOpen = useUIStore((s) => s.setPropertiesPanelOpen);

  const {
    alertas,
    loading,
    error,
    reconocer,
    lastUpdated,
  } = useAnomalias({ municipioId });

  // Click-to-focus: seleccionar nodo en el mapa y cambiar a vista mapa
  const handleFocusNode = useCallback(
    (alerta: Alerta) => {
      console.log('[SCADA] Click-to-focus → nodo:', alerta.nodo_id);
      selectNode(alerta.nodo_id);
      setPropertiesPanelOpen(true);
      setActivePage('mapa');
    },
    [selectNode, setPropertiesPanelOpen, setActivePage]
  );

  // Reconocer alerta con feedback
  const handleReconocer = useCallback(
    async (alertaId: number) => {
      try {
        await reconocer(alertaId);
      } catch {
        // Error ya logueado en el hook
      }
    },
    [reconocer]
  );

  // Contadores por severidad
  const altaCount = alertas.filter((a) => a.severidad === 'alta').length;
  const mediaCount = alertas.filter((a) => a.severidad === 'media').length;
  const bajaCount = alertas.filter((a) => a.severidad === 'baja').length;

  return (
    <div style={dashboardStyle}>
      {/* Header del dashboard */}
      <div style={headerStyle}>
        <div style={headerLeftStyle}>
          <Text style={titleStyle}>
            STUMPY — Detección de Anomalías
          </Text>
          {lastUpdated && (
            <Text style={lastUpdateStyle}>
              Actualizado: {lastUpdated.toLocaleTimeString('es-CO', { timeStyle: 'medium' })}
            </Text>
          )}
        </div>
        <div style={badgesStyle}>
          {altaCount > 0 && <Badge backgroundColor="negative">{`${altaCount} Alta`}</Badge>}
          {mediaCount > 0 && <Badge backgroundColor="warning">{`${mediaCount} Media`}</Badge>}
          {bajaCount > 0 && <Badge backgroundColor="informational">{`${bajaCount} Baja`}</Badge>}
          {alertas.length === 0 && !loading && (
            <Badge backgroundColor="positive">Sin anomalías</Badge>
          )}
        </div>
      </div>

      {/* Estado de carga o error */}
      {loading && alertas.length === 0 && (
        <div style={centerMessageStyle}>
          <Text style={{ color: 'var(--scada-text-muted)' }}>
            Cargando anomalías STUMPY...
          </Text>
        </div>
      )}

      {error && (
        <div style={centerMessageStyle}>
          <Text style={{ color: 'var(--scada-alarm)', fontSize: 13 }}>
            ⚠️ Error: {error}
          </Text>
        </div>
      )}

      {/* Contenido principal: gráfico + tabla */}
      {!loading || alertas.length > 0 ? (
        <div style={contentStyle}>
          {/* Gráfico Matrix Profile */}
          <div style={chartSectionStyle}>
            <Text style={sectionLabelStyle}>Matrix Profile — Discord Scores</Text>
            <MatrixProfileChart
              alertas={alertas}
              height={240}
              onPointClick={handleFocusNode}
            />
          </div>

          {/* Tabla de anomalías virtualizada */}
          <div style={tableSectionStyle}>
            <Text style={sectionLabelStyle}>
              Anomalías Activas ({alertas.length})
            </Text>
            <div style={{ flex: 1, minHeight: 0 }}>
              <AnomalyTable
                alertas={alertas}
                onRowClick={handleFocusNode}
                onReconocer={handleReconocer}
              />
            </div>
          </div>
        </div>
      ) : null}
    </div>
  );
}

// ── Estilos ─────────────────────────────────────────────────────────────

const dashboardStyle: React.CSSProperties = {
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
  alignItems: 'baseline',
  gap: 12,
};

const titleStyle: React.CSSProperties = {
  fontSize: 16,
  fontWeight: 700,
  color: 'var(--scada-text-primary)',
};

const lastUpdateStyle: React.CSSProperties = {
  fontSize: 11,
  color: 'var(--scada-text-muted)',
};

const badgesStyle: React.CSSProperties = {
  display: 'flex',
  gap: 8,
};

const contentStyle: React.CSSProperties = {
  display: 'flex',
  flexDirection: 'column',
  flex: 1,
  gap: 12,
  minHeight: 0,
};

const chartSectionStyle: React.CSSProperties = {
  display: 'flex',
  flexDirection: 'column',
  gap: 6,
  backgroundColor: 'var(--scada-bg-surface)',
  borderRadius: 6,
  border: '1px solid var(--scada-border)',
  padding: '12px 16px',
};

const tableSectionStyle: React.CSSProperties = {
  display: 'flex',
  flexDirection: 'column',
  flex: 1,
  gap: 6,
  minHeight: 0,
};

const sectionLabelStyle: React.CSSProperties = {
  fontSize: 11,
  fontWeight: 600,
  textTransform: 'uppercase',
  letterSpacing: '0.06em',
  color: 'var(--scada-text-muted)',
};

const centerMessageStyle: React.CSSProperties = {
  display: 'flex',
  alignItems: 'center',
  justifyContent: 'center',
  flex: 1,
};
