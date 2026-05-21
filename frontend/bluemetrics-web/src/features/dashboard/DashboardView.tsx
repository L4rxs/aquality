import { MapContainer } from '@/core/map/MapContainer';
import { KpiPanel } from './KpiPanel';
import { Droplet, Activity, AlertTriangle, TrendingUp } from 'lucide-react';
import { useKpis } from '@/lib/api/hooks/useKpis';
import { useNodos, useTuberias } from '@/lib/api/hooks/useRedHidraulica';
import mapboxgl from 'mapbox-gl';
import type { Feature } from 'geojson';

interface NodeProperties {
  id: string;
  tipo: string;
  pressure_mca?: number;
  demanda_base?: number;
}

export function DashboardView() {
  const { data: kpis, isLoading: kpisLoading, error: kpisError } = useKpis();
  const { data: nodos } = useNodos();
  const { data: tuberias } = useTuberias();

  const handleMapLoad = (map: mapboxgl.Map) => {
    console.log('Mapa cargado:', map);

    // Añadir capa de tuberías (líneas)
    if (tuberias) {
      if (!map.getSource('tuberias-source')) {
        map.addSource('tuberias-source', {
          type: 'geojson',
          data: tuberias,
        });

        map.addLayer({
          id: 'tuberias-layer',
          type: 'line',
          source: 'tuberias-source',
          paint: {
            'line-color': '#3b82f6',
            'line-width': 2,
            'line-opacity': 0.8,
          },
        });
      } else {
        (map.getSource('tuberias-source') as mapboxgl.GeoJSONSource).setData(tuberias);
      }
    }

    // Añadir capa de nodos (círculos con data-driven color por presión)
    if (nodos) {
      if (!map.getSource('nodos-source')) {
        map.addSource('nodos-source', {
          type: 'geojson',
          data: nodos,
        });

        map.addLayer({
          id: 'nodos-layer',
          type: 'circle',
          source: 'nodos-source',
          paint: {
            'circle-radius': 6,
            'circle-color': [
              'interpolate',
              ['linear'],
              ['coalesce', ['get', 'pressure_mca'], 0],
              0, '#ef4444',    // Rojo: < 10 mca
              10, '#f59e0b',   // Amarillo: 10-20 mca
              20, '#10b981',   // Verde: 20-30 mca
              30, '#3b82f6',   // Azul: > 30 mca
            ],
            'circle-stroke-width': 2,
            'circle-stroke-color': '#ffffff',
          },
        });

        // Popup al hacer clic en nodo
        map.on('click', 'nodos-layer', (e) => {
          if (e.features && e.features.length > 0) {
            const feature = e.features[0] as unknown as Feature<GeoJSON.Geometry, NodeProperties>;
            const geometry = feature.geometry;
            if (geometry.type === 'Point') {
              const coordinates = geometry.coordinates.slice() as [number, number];
              const props = feature.properties;

              new mapboxgl.Popup()
                .setLngLat(coordinates)
                .setHTML(`
                  <div class="p-2 text-background dark:text-foreground">
                    <h3 class="font-bold border-b border-border pb-1 mb-1">${props?.id ?? 'N/A'}</h3>
                    <p class="text-xs"><strong>Tipo:</strong> ${props?.tipo ?? 'N/A'}</p>
                    <p class="text-xs"><strong>Presión:</strong> ${props?.pressure_mca?.toFixed(1) ?? 'N/A'} mca</p>
                    <p class="text-xs"><strong>Demanda:</strong> ${props?.demanda_base?.toFixed(2) ?? 'N/A'} l/s</p>
                  </div>
                `)
                .addTo(map);
            }
          }
        });

        // Cambiar cursor al hover
        map.on('mouseenter', 'nodos-layer', () => {
          map.getCanvas().style.cursor = 'pointer';
        });
        map.on('mouseleave', 'nodos-layer', () => {
          map.getCanvas().style.cursor = '';
        });
      } else {
        (map.getSource('nodos-source') as mapboxgl.GeoJSONSource).setData(nodos);
      }
    }
  };

  return (
    <div className="relative h-full w-full overflow-hidden">
      <MapContainer
        center={[-75.80, 8.89]}
        zoom={13}
        onMapLoad={handleMapLoad}
      />

      {/* KPIs flotantes */}
      <div className="absolute top-4 left-4 z-10 grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4 w-[calc(100%-2rem)] max-w-6xl">
        {kpisLoading ? (
          <>
            <KpiPanel title="IANC Global" value="..." icon={Droplet} />
            <KpiPanel title="Presión Promedio" value="..." icon={Activity} />
            <KpiPanel title="Alertas Activas" value="..." icon={AlertTriangle} />
            <KpiPanel title="Cloro Fuera de Rango" value="..." icon={TrendingUp} />
          </>
        ) : kpisError ? (
          <div className="col-span-full bg-red-500/20 backdrop-blur-md border border-red-500/50 rounded-xl p-4">
            <p className="text-red-200">Error cargando KPIs</p>
          </div>
        ) : kpis ? (
          <>
            <KpiPanel
              title="IANC Global"
              value={kpis.ianc_global_pct.toFixed(1)}
              unit="%"
              icon={Droplet}
            />
            <KpiPanel
              title="Presión Promedio"
              value={kpis.presion_promedio_mca.toFixed(1)}
              unit="mca"
              icon={Activity}
            />
            <KpiPanel
              title="Alertas Activas"
              value={kpis.alertas_activas}
              icon={AlertTriangle}
            />
            <KpiPanel
              title="Cloro Fuera de Rango"
              value={kpis.cloro_fuera_rango}
              unit="nodos"
              icon={TrendingUp}
            />
          </>
        ) : null}
      </div>

      {/* Panel inferior derecho */}
      <div className="absolute bottom-4 right-4 z-10">
        <div className="bg-background/80 backdrop-blur-md border-white/10 rounded-xl p-4 shadow-2xl border">
          <p className="text-sm text-muted-foreground mb-2">Última simulación</p>
          <p className="text-lg font-bold text-foreground">
            {kpis?.ultima_simulacion
              ? new Date(kpis.ultima_simulacion).toLocaleTimeString('es-CO')
              : 'Cargando...'}
          </p>
        </div>
      </div>
    </div>
  );
}
