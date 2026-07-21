// Panel lateral de propiedades del nodo seleccionado
// Filtra el nodo del GeoJSON cargado en frontend (NO hace request adicional)
// Animación slide-in/out desde el borde derecho

import { useScadaStore } from '@/store/scadaStore';
import { useUIStore } from '@/store/uiStore';
import { Surface, Text, Badge } from '@itwin/itwinui-react';
import { NODO_TIPO_LABELS } from '@/types/hydraulic';
import type { NodoTipo } from '@/types/hydraulic';

// Colores por tipo de nodo (consistentes con las capas del mapa)
const TIPO_COLORS: Record<NodoTipo, string> = {
  junction: '#2196f3',
  reservoir: '#00bcd4',
  tank: '#4caf50',
};

export function PropertiesPanel() {
  const propertiesPanelOpen = useUIStore((s) => s.propertiesPanelOpen);
  const setPropertiesPanelOpen = useUIStore((s) => s.setPropertiesPanelOpen);
  const selectedNode = useScadaStore((s) => s.getSelectedNode());
  const clearSelection = useScadaStore((s) => s.clearSelection);

  // Cerrar panel y limpiar selección
  const handleClose = () => {
    setPropertiesPanelOpen(false);
    clearSelection();
  };

  return (
    <div
      style={{
        ...panelWrapperStyle,
        transform: propertiesPanelOpen
          ? 'translateX(0)'
          : 'translateX(100%)',
        opacity: propertiesPanelOpen ? 1 : 0,
      }}
    >
      <Surface elevation={3} style={panelSurfaceStyle}>
        {/* Header del panel */}
        <div style={headerStyle}>
          <Text style={headerTitleStyle}>
            Propiedades del Nodo
          </Text>
          <button
            onClick={handleClose}
            style={closeButtonStyle}
            title="Cerrar panel"
          >
            <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
              <line x1="18" y1="6" x2="6" y2="18" />
              <line x1="6" y1="6" x2="18" y2="18" />
            </svg>
          </button>
        </div>

        {/* Contenido del panel */}
        {selectedNode ? (
          <div className="scada-scrollable" style={contentStyle}>
            {/* Tipo de nodo con badge */}
            <div style={sectionStyle}>
              <div style={fieldRowStyle}>
                <Text style={fieldLabelStyle}>Tipo</Text>
                <Badge
                  style={{
                    backgroundColor: TIPO_COLORS[selectedNode.properties.tipo] ?? 'var(--scada-offline)',
                    color: '#fff',
                  }}
                >
                  {NODO_TIPO_LABELS[selectedNode.properties.tipo] ?? selectedNode.properties.tipo}
                </Badge>
              </div>
            </div>

            {/* Identificación */}
            <div style={sectionStyle}>
              <Text style={sectionTitleStyle}>Identificación</Text>
              <PropertyRow label="ID" value={selectedNode.properties.id} mono />
              <PropertyRow
                label="Estado"
                value={selectedNode.properties.activo ? 'Activo' : 'Inactivo'}
                color={selectedNode.properties.activo ? 'var(--scada-normal)' : 'var(--scada-offline)'}
              />
              <PropertyRow
                label="Municipio ID"
                value={String(selectedNode.properties.municipio_id)}
              />
            </div>

            {/* Datos hidráulicos */}
            <div style={sectionStyle}>
              <Text style={sectionTitleStyle}>Datos Hidráulicos</Text>
              <PropertyRow
                label="Elevación"
                value={`${selectedNode.properties.elevacion.toFixed(2)} m`}
              />
              <PropertyRow
                label="Demanda Base"
                value={`${selectedNode.properties.demanda_base.toFixed(4)} L/s`}
              />
            </div>

            {/* Coordenadas geográficas */}
            <div style={sectionStyle}>
              <Text style={sectionTitleStyle}>Ubicación</Text>
              <PropertyRow
                label="Longitud"
                value={selectedNode.geometry.coordinates[0].toFixed(6)}
                mono
              />
              <PropertyRow
                label="Latitud"
                value={selectedNode.geometry.coordinates[1].toFixed(6)}
                mono
              />
            </div>
          </div>
        ) : (
          <div style={emptyStateStyle}>
            <Text style={{ color: 'var(--scada-text-muted)', fontSize: 13 }}>
              Seleccione un nodo en el mapa para ver sus propiedades
            </Text>
          </div>
        )}
      </Surface>
    </div>
  );
}

// ── Componente auxiliar para filas de propiedades ────────────────────────

interface PropertyRowProps {
  label: string;
  value: string;
  mono?: boolean;
  color?: string;
}

function PropertyRow({ label, value, mono, color }: PropertyRowProps) {
  return (
    <div style={fieldRowStyle}>
      <Text style={fieldLabelStyle}>{label}</Text>
      <Text
        style={{
          ...fieldValueStyle,
          fontFamily: mono ? 'var(--scada-font-mono)' : undefined,
          color: color ?? 'var(--scada-text-primary)',
        }}
      >
        {value}
      </Text>
    </div>
  );
}

// ── Estilos ─────────────────────────────────────────────────────────────

const panelWrapperStyle: React.CSSProperties = {
  position: 'absolute',
  top: 0,
  right: 0,
  height: '100%',
  width: 320,
  zIndex: 'var(--scada-z-panel)' as unknown as number,
  transition: 'transform var(--scada-transition-normal), opacity var(--scada-transition-normal)',
  pointerEvents: 'auto',
};

const panelSurfaceStyle: React.CSSProperties = {
  height: '100%',
  backgroundColor: 'var(--scada-bg-surface)',
  borderLeft: '1px solid var(--scada-border)',
  display: 'flex',
  flexDirection: 'column',
  overflow: 'hidden',
};

const headerStyle: React.CSSProperties = {
  display: 'flex',
  alignItems: 'center',
  justifyContent: 'space-between',
  padding: '14px 16px',
  borderBottom: '1px solid var(--scada-border)',
  minHeight: 48,
};

const headerTitleStyle: React.CSSProperties = {
  fontSize: 14,
  fontWeight: 600,
  color: 'var(--scada-text-primary)',
};

const closeButtonStyle: React.CSSProperties = {
  display: 'flex',
  alignItems: 'center',
  justifyContent: 'center',
  width: 28,
  height: 28,
  border: 'none',
  borderRadius: 4,
  background: 'transparent',
  color: 'var(--scada-text-muted)',
  cursor: 'pointer',
  transition: 'color var(--scada-transition-fast)',
};

const contentStyle: React.CSSProperties = {
  flex: 1,
  padding: '0 16px 16px',
  overflowY: 'auto',
};

const sectionStyle: React.CSSProperties = {
  padding: '14px 0',
  borderBottom: '1px solid var(--scada-border)',
};

const sectionTitleStyle: React.CSSProperties = {
  fontSize: 10,
  fontWeight: 600,
  textTransform: 'uppercase',
  letterSpacing: '0.08em',
  color: 'var(--scada-text-muted)',
  marginBottom: 10,
};

const fieldRowStyle: React.CSSProperties = {
  display: 'flex',
  alignItems: 'center',
  justifyContent: 'space-between',
  padding: '5px 0',
};

const fieldLabelStyle: React.CSSProperties = {
  fontSize: 12,
  color: 'var(--scada-text-secondary)',
  fontWeight: 500,
};

const fieldValueStyle: React.CSSProperties = {
  fontSize: 12,
  fontWeight: 500,
};

const emptyStateStyle: React.CSSProperties = {
  display: 'flex',
  alignItems: 'center',
  justifyContent: 'center',
  flex: 1,
  padding: 24,
  textAlign: 'center',
};
