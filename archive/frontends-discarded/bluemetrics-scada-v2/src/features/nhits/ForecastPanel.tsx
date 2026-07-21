// Panel de predicción N-HiTS — histórico 7d + predicción 24h + IC 95%
// Se carga cuando hay un nodo seleccionado en el mapa o tabla de anomalías
// Muestra métricas del modelo (versión, MAE de validación)

import { useForecast } from '@/hooks/useForecast';
import { useScadaStore } from '@/store/scadaStore';
import { ForecastChart } from './ForecastChart';
import { Badge } from '@/components/ui/badge';
import { FloatingPanel } from '@/components/scada/FloatingPanel';

export function ForecastPanel() {
  const selectedNodeId = useScadaStore((s) => s.selectedNodeId);

  const { forecast, loading, error } = useForecast({
    nodoId: selectedNodeId,
  });

  return (
    <div className="absolute inset-0 pt-[80px] pb-4 px-4 pl-20 pointer-events-none z-20 flex flex-col">
      <FloatingPanel className="flex-1 flex flex-col p-4 gap-4 pointer-events-auto rounded-xl">
        {/* Header */}
        <div className="flex items-center justify-between flex-shrink-0">
          <div className="flex items-center gap-3">
            <h2 className="text-base font-bold text-text-primary">
              N-HiTS — Predicción de Demanda
            </h2>
            {selectedNodeId && (
              <Badge variant="outline" className="text-text-secondary border-border-strong">
                {`Nodo: ${selectedNodeId}`}
              </Badge>
            )}
          </div>
          {forecast && (
            <div className="flex gap-3">
              <span className="text-[11px] text-text-muted font-mono">
                Modelo v{forecast.modelo_version}
              </span>
              <span className="text-[11px] text-text-muted font-mono">
                MAE: {forecast.mae_validacion.toFixed(4)} L/s
              </span>
            </div>
          )}
        </div>

        {/* Estado: sin selección */}
        {!selectedNodeId && (
          <div className="flex items-center justify-center flex-1 text-center">
            <span className="text-[13px] text-text-muted">
              Seleccione un nodo en el mapa o en la tabla de anomalías para ver la predicción de demanda
            </span>
          </div>
        )}

        {/* Estado: cargando */}
        {selectedNodeId && loading && (
          <div className="flex items-center justify-center flex-1 text-center">
            <span className="text-text-muted">
              Cargando predicción N-HiTS para {selectedNodeId}...
            </span>
          </div>
        )}

        {/* Estado: error */}
        {error && (
          <div className="flex items-center justify-center flex-1 text-center">
            <span className="text-[13px] text-red-500">
              ⚠️ Error: {error}
            </span>
          </div>
        )}

        {/* Gráfico de predicción */}
        {forecast && !loading && (
          <div className="flex-1 flex flex-col gap-3 bg-bg-surface/50 rounded-md border border-border-default p-3 min-h-0">
            <ForecastChart forecast={forecast} height={360} />

            {/* Leyenda explicativa */}
            <div className="flex justify-center gap-5 py-1">
              <div className="flex items-center gap-1.5">
                <span className="w-2.5 h-1 rounded-sm bg-[#4fc3f7]" />
                <span className="text-[11px] text-text-secondary">
                  Histórico ({forecast.historico.length} puntos, 7 días)
                </span>
              </div>
              <div className="flex items-center gap-1.5">
                <span className="w-2.5 h-1 rounded-sm bg-[#66bb6a]" />
                <span className="text-[11px] text-text-secondary">
                  Predicción ({forecast.prediccion.length} puntos, 24h)
                </span>
              </div>
              <div className="flex items-center gap-1.5">
                <span className="w-2.5 h-1 rounded-sm bg-gray-500/40" />
                <span className="text-[11px] text-text-secondary">
                  Intervalo de Confianza 95%
                </span>
              </div>
            </div>
          </div>
        )}
      </FloatingPanel>
    </div>
  );
}
