// Dashboard de anomalías STUMPY — integra gráfico Matrix Profile + tabla virtualizada
// Click en anomalía → centra el mapa en el nodo (click-to-focus)
// Refresco automático cada 60s con indicador de última actualización

import { useCallback } from 'react';
import { useAnomalias } from '@/hooks/useAnomalias';
import { useUIStore } from '@/store/uiStore';
import { useScadaStore } from '@/store/scadaStore';
import { MatrixProfileChart } from './MatrixProfileChart';
import { AnomalyTable } from './AnomalyTable';
import type { Alerta } from '@/types/hydraulic';
import { Badge } from '@/components/ui/badge';
import { FloatingPanel } from '@/components/scada/FloatingPanel';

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
    <div className="absolute inset-0 pt-[80px] pb-4 px-4 pl-20 pointer-events-none z-20 flex flex-col">
      <FloatingPanel className="flex-1 flex flex-col p-4 gap-4 pointer-events-auto rounded-xl">
        {/* Header del dashboard */}
        <div className="flex items-center justify-between flex-shrink-0">
          <div className="flex items-baseline gap-3">
            <h2 className="text-base font-bold text-text-primary">
              STUMPY — Detección de Anomalías
            </h2>
            {lastUpdated && (
              <span className="text-[11px] text-text-muted">
                Actualizado: {lastUpdated.toLocaleTimeString('es-CO', { timeStyle: 'medium' })}
              </span>
            )}
          </div>
          <div className="flex gap-2">
            {altaCount > 0 && <Badge variant="destructive">{`${altaCount} Alta`}</Badge>}
            {mediaCount > 0 && <Badge className="bg-amber-500 hover:bg-amber-600">{`${mediaCount} Media`}</Badge>}
            {bajaCount > 0 && <Badge className="bg-blue-500 hover:bg-blue-600">{`${bajaCount} Baja`}</Badge>}
            {alertas.length === 0 && !loading && (
              <Badge className="bg-emerald-500 hover:bg-emerald-600">Sin anomalías</Badge>
            )}
          </div>
        </div>

        {/* Estado de carga o error */}
        {loading && alertas.length === 0 && (
          <div className="flex items-center justify-center flex-1">
            <span className="text-text-muted">
              Cargando anomalías STUMPY...
            </span>
          </div>
        )}

        {error && (
          <div className="flex items-center justify-center flex-1">
            <span className="text-red-500 text-[13px]">
              ⚠️ Error: {error}
            </span>
          </div>
        )}

        {/* Contenido principal: gráfico + tabla */}
        {!loading || alertas.length > 0 ? (
          <div className="flex flex-col flex-1 gap-3 min-h-0">
            {/* Gráfico Matrix Profile */}
            <div className="flex flex-col gap-1.5 bg-bg-surface/50 rounded-md border border-border-default p-3">
              <span className="text-[11px] font-semibold uppercase tracking-wider text-text-muted">
                Matrix Profile — Discord Scores
              </span>
              <MatrixProfileChart
                alertas={alertas}
                height={240}
                onPointClick={handleFocusNode}
              />
            </div>

            {/* Tabla de anomalías virtualizada */}
            <div className="flex flex-col flex-1 gap-1.5 min-h-0">
              <span className="text-[11px] font-semibold uppercase tracking-wider text-text-muted">
                Anomalías Activas ({alertas.length})
              </span>
              <div className="flex-1 min-h-0">
                <AnomalyTable
                  alertas={alertas}
                  onRowClick={handleFocusNode}
                  onReconocer={handleReconocer}
                />
              </div>
            </div>
          </div>
        ) : null}
      </FloatingPanel>
    </div>
  );
}
