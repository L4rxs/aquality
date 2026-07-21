// Panel lateral de propiedades del nodo seleccionado
// Filtra el nodo del GeoJSON cargado en frontend (NO hace request adicional)
// Animación slide-in/out desde el borde derecho

import { useScadaStore } from '@/store/scadaStore';
import { useUIStore } from '@/store/uiStore';
import { NODO_TIPO_LABELS } from '@/types/hydraulic';
import type { NodoTipo } from '@/types/hydraulic';
import { FloatingPanel } from '@/components/scada/FloatingPanel';
import { Badge } from '@/components/ui/badge';
import { X } from 'lucide-react';
import { cn } from '@/lib/utils';

// Colores por tipo de nodo (consistentes con las capas del mapa)
const TIPO_COLORS: Record<NodoTipo, string> = {
  junction: 'bg-[#2196f3]',
  reservoir: 'bg-[#00bcd4]',
  tank: 'bg-[#4caf50]',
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
      className={cn(
        "fixed top-0 right-0 h-full w-80 p-4 transition-transform duration-300 z-40 pointer-events-none",
        propertiesPanelOpen ? "translate-x-0" : "translate-x-full"
      )}
    >
      <FloatingPanel className="h-full flex flex-col pointer-events-auto rounded-xl">
        {/* Header del panel */}
        <div className="flex items-center justify-between p-4 border-b border-border-subtle h-[60px] flex-shrink-0">
          <span className="font-semibold text-sm text-text-primary">
            Propiedades del Nodo
          </span>
          <button
            onClick={handleClose}
            className="flex items-center justify-center w-7 h-7 rounded-md text-text-muted hover:text-text-primary hover:bg-white/10 transition-colors"
            title="Cerrar panel"
          >
            <X size={16} />
          </button>
        </div>

        {/* Contenido del panel */}
        {selectedNode ? (
          <div className="flex-1 p-4 overflow-y-auto scada-scrollbar">
            {/* Tipo de nodo con badge */}
            <div className="py-3 border-b border-border-subtle">
              <div className="flex items-center justify-between">
                <span className="text-xs font-medium text-text-secondary">Tipo</span>
                <Badge
                  className={cn("text-white border-none", TIPO_COLORS[selectedNode.properties.tipo] || "bg-gray-500")}
                >
                  {NODO_TIPO_LABELS[selectedNode.properties.tipo] ?? selectedNode.properties.tipo}
                </Badge>
              </div>
            </div>

            {/* Identificación */}
            <div className="py-3 border-b border-border-subtle">
              <h4 className="text-[10px] font-semibold uppercase tracking-wider text-text-muted mb-3">Identificación</h4>
              <PropertyRow label="ID" value={selectedNode.properties.id} mono />
              <PropertyRow
                label="Estado"
                value={selectedNode.properties.activo ? 'Activo' : 'Inactivo'}
                valueClassName={selectedNode.properties.activo ? 'text-emerald-500' : 'text-gray-500'}
              />
              <PropertyRow
                label="Municipio ID"
                value={String(selectedNode.properties.municipio_id)}
              />
            </div>

            {/* Datos hidráulicos */}
            <div className="py-3 border-b border-border-subtle">
              <h4 className="text-[10px] font-semibold uppercase tracking-wider text-text-muted mb-3">Datos Hidráulicos</h4>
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
            <div className="py-3 border-b border-border-subtle">
              <h4 className="text-[10px] font-semibold uppercase tracking-wider text-text-muted mb-3">Ubicación</h4>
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
          <div className="flex items-center justify-center flex-1 p-6 text-center">
            <span className="text-sm text-text-muted">
              Seleccione un nodo en el mapa para ver sus propiedades
            </span>
          </div>
        )}
      </FloatingPanel>
    </div>
  );
}

// ── Componente auxiliar para filas de propiedades ────────────────────────

interface PropertyRowProps {
  label: string;
  value: string;
  mono?: boolean;
  valueClassName?: string;
}

function PropertyRow({ label, value, mono, valueClassName }: PropertyRowProps) {
  return (
    <div className="flex items-center justify-between py-1.5">
      <span className="text-xs font-medium text-text-secondary">{label}</span>
      <span
        className={cn(
          "text-xs font-medium text-text-primary",
          mono && "font-mono tabular-nums",
          valueClassName
        )}
      >
        {value}
      </span>
    </div>
  );
}
