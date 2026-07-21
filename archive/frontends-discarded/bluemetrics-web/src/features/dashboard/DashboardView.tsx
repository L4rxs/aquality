import { useState, useEffect } from 'react';
import { MapContainer } from '@/core/map/MapContainer';
import { KpiPanel } from './KpiPanel';
import { Droplet, Activity, AlertTriangle, TrendingUp } from 'lucide-react';
import { useKpis } from '@/lib/api/hooks/useKpis';
import { useNodos, useTuberias } from '@/lib/api/hooks/useRedHidraulica';
import mapboxgl from 'mapbox-gl';
import type { Feature } from 'geojson';
import { Surface, ToggleSwitch, Flex, Text } from '@itwin/itwinui-react';
import { PageLayout } from '@itwin/itwinui-layouts-react';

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

  const [mapInstance, setMapInstance] = useState<mapboxgl.Map | null>(null);
  const [layers, setLayers] = useState({ nodos: true, tuberias: true, satellite: false });

  const handleMapLoad = (map: mapboxgl.Map) => {
    console.log('Mapa cargado:', map);
    setMapInstance(map);

    // Los eventos de clic se pueden registrar una sola vez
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

    map.on('mouseenter', 'nodos-layer', () => { map.getCanvas().style.cursor = 'pointer'; });
    map.on('mouseleave', 'nodos-layer', () => { map.getCanvas().style.cursor = ''; });
  };

  useEffect(() => {
    if (!mapInstance || !mapInstance.isStyleLoaded()) return;

    if (tuberias) {
      if (!mapInstance.getSource('tuberias-source')) {
        mapInstance.addSource('tuberias-source', { type: 'geojson', data: tuberias });
        mapInstance.addLayer({
          id: 'tuberias-layer',
          type: 'line',
          source: 'tuberias-source',
          paint: { 'line-color': '#3b82f6', 'line-width': 2, 'line-opacity': 0.8 },
        });
      } else {
        (mapInstance.getSource('tuberias-source') as mapboxgl.GeoJSONSource).setData(tuberias);
      }
    }

    if (nodos) {
      if (!mapInstance.getSource('nodos-source')) {
        mapInstance.addSource('nodos-source', { type: 'geojson', data: nodos });
        mapInstance.addLayer({
          id: 'nodos-layer',
          type: 'circle',
          source: 'nodos-source',
          paint: {
            'circle-radius': 6,
            'circle-color': [
              'interpolate', ['linear'], ['coalesce', ['get', 'pressure_mca'], 0],
              0, '#ef4444', 10, '#f59e0b', 20, '#10b981', 30, '#3b82f6',
            ],
            'circle-stroke-width': 2,
            'circle-stroke-color': '#ffffff',
          },
        });
      } else {
        (mapInstance.getSource('nodos-source') as mapboxgl.GeoJSONSource).setData(nodos);
      }
    }
  }, [mapInstance, tuberias, nodos]);

  useEffect(() => {
    if (!mapInstance) return;
    try {
      if (mapInstance.getStyle() && mapInstance.getLayer('nodos-layer')) {
        mapInstance.setLayoutProperty('nodos-layer', 'visibility', layers.nodos ? 'visible' : 'none');
      }
      if (mapInstance.getStyle() && mapInstance.getLayer('tuberias-layer')) {
        mapInstance.setLayoutProperty('tuberias-layer', 'visibility', layers.tuberias ? 'visible' : 'none');
      }
    } catch (e) {
      console.warn('Map style not fully loaded yet for layer visibility toggle.');
    }
  }, [layers.nodos, layers.tuberias, mapInstance]);

  useEffect(() => {
    if (!mapInstance) return;
    const targetStyle = layers.satellite ? 'mapbox://styles/mapbox/satellite-streets-v12' : 'mapbox://styles/mapbox/dark-v11';
    mapInstance.setStyle(targetStyle);
    
    mapInstance.once('styledata', () => {
      setTimeout(() => handleMapLoad(mapInstance), 100);
    });
  }, [layers.satellite, mapInstance]);

  return (
    <PageLayout.Content style={{ padding: 0, height: '100%', display: 'flex', flexDirection: 'column' }}>
    <div style={{ flex: 1, position: 'relative' }}>
      
      <MapContainer
        center={[-75.80, 8.89]}
        zoom={13}
        onMapLoad={handleMapLoad}
      />
      
      {/* Panel flotante de capas (Model View) */}
      <Surface 
        elevation={2}
        style={{ 
          position: 'absolute', top: '100px', left: '16px', width: '280px', zIndex: 10, padding: '16px', 
          borderRadius: '8px', backgroundColor: 'var(--iui-color-background-backdrop)' 
        }}
      >
        <Text variant="headline" style={{ marginBottom: '16px' }}>Control de Capas</Text>
        
        <Flex flexDirection="column" gap="m">
          <ToggleSwitch 
            label="Nodos (Presión)" 
            checked={layers.nodos} 
            onChange={(e) => setLayers(l => ({...l, nodos: e.target.checked}))} 
          />
          <ToggleSwitch 
            label="Tuberías" 
            checked={layers.tuberias} 
            onChange={(e) => setLayers(l => ({...l, tuberias: e.target.checked}))} 
          />
          <div style={{ margin: '12px 0', borderBottom: '1px solid var(--iui-color-border)' }} />
          <Text variant="subheading">Mapa Base</Text>
          <ToggleSwitch 
            label="Vista Satélite" 
            checked={layers.satellite} 
            onChange={(e) => setLayers(l => ({...l, satellite: e.target.checked}))} 
          />
        </Flex>
      </Surface>

        {/* KPIs flotantes */}
        <div className="absolute top-4 left-4 z-10 grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4 w-[calc(100%-2rem)] max-w-6xl pointer-events-none">
          {kpisLoading ? (
            <>
              <KpiPanel title="IANC Global" value="..." icon={Droplet} />
              <KpiPanel title="Presión Promedio" value="..." icon={Activity} />
              <KpiPanel title="Alertas Activas" value="..." icon={AlertTriangle} />
              <KpiPanel title="Cloro Fuera de Rango" value="..." icon={TrendingUp} />
            </>
          ) : kpisError ? (
            <div className="col-span-full bg-red-500/20 backdrop-blur-md border border-red-500/50 rounded-xl p-4 pointer-events-auto">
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
        <div className="absolute bottom-4 right-4 z-10 pointer-events-none">
          <div className="bg-background/80 backdrop-blur-md border-white/10 rounded-xl p-4 shadow-2xl border pointer-events-auto">
            <p className="text-sm text-muted-foreground mb-2">Última simulación</p>
            <p className="text-lg font-bold text-foreground">
              {kpis?.ultima_simulacion
                ? new Date(kpis.ultima_simulacion).toLocaleTimeString('es-CO')
                : 'Cargando...'}
            </p>
          </div>
        </div>
    </div>
    </PageLayout.Content>
  );
}
