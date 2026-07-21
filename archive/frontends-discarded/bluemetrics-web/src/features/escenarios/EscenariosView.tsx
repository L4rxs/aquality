import { useState, useEffect } from 'react';
import { MapContainer } from '@/core/map/MapContainer';
import { useEscenarios, useCreateEscenario, useSimularEscenario, useEscenario } from '@/lib/api/hooks/useEscenarios';
import { useNodos, useTuberias } from '@/lib/api/hooks/useRedHidraulica';
import { Surface, Flex, Text, Button, useToaster, Tile } from '@itwin/itwinui-react';
import { PageLayout } from '@itwin/itwinui-layouts-react';
import type { Map as MapboxMap } from 'mapbox-gl';
import type { Feature } from 'geojson';

export function EscenariosView() {
  const toaster = useToaster();
  const { data: escenarios, isLoading } = useEscenarios();
  const { data: tuberias } = useTuberias();
  const { data: nodos } = useNodos();
  
  const createMutation = useCreateEscenario();
  const simulateMutation = useSimularEscenario();

  const [mapInstance, setMapInstance] = useState<MapboxMap | null>(null);
  const [selectedPipe, setSelectedPipe] = useState<string | null>(null);
  const [selectedScenarioId, setSelectedScenarioId] = useState<number | null>(null);
  
  const { data: escenarioDetail } = useEscenario(selectedScenarioId);

  const handleMapLoad = (map: MapboxMap) => {
    setMapInstance(map);

    map.on('click', 'tuberias-layer', (e) => {
      if (e.features && e.features.length > 0) {
        const feature = e.features[0] as unknown as Feature<GeoJSON.Geometry, { id: string }>;
        const pipeId = feature.properties.id;
        setSelectedPipe(pipeId);
        map.setFilter('tuberias-highlight', ['in', 'id', pipeId]);
      }
    });

    map.on('mouseenter', 'tuberias-layer', () => { map.getCanvas().style.cursor = 'pointer'; });
    map.on('mouseleave', 'tuberias-layer', () => { map.getCanvas().style.cursor = ''; });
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
          paint: { 'line-color': '#3b82f6', 'line-width': 3, 'line-opacity': 0.6 },
        });
        mapInstance.addLayer({
          id: 'tuberias-highlight',
          type: 'line',
          source: 'tuberias-source',
          paint: { 'line-color': '#f59e0b', 'line-width': 5 },
          filter: ['in', 'id', '']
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
          paint: { 'circle-radius': 3, 'circle-color': '#64748b' },
        });
      } else {
        (mapInstance.getSource('nodos-source') as mapboxgl.GeoJSONSource).setData(nodos);
      }
    }
  }, [mapInstance, tuberias, nodos]);

  useEffect(() => {
    if (mapInstance && mapInstance.getStyle() && mapInstance.getLayer('tuberias-highlight')) {
      mapInstance.setFilter('tuberias-highlight', ['in', 'id', selectedPipe || '']);
    }
  }, [selectedPipe, mapInstance]);

  // Aplicar colores de resultado si se selecciona un escenario
  useEffect(() => {
    if (!mapInstance || !mapInstance.getStyle() || !mapInstance.getLayer('nodos-layer')) return;

    if (escenarioDetail && escenarioDetail.resultados) {
      const matchExpression: any[] = ['match', ['get', 'id']];
      
      escenarioDetail.resultados.forEach((res: any) => {
        const delta = res.delta_presion_mca;
        let color = '#64748b'; // default
        if (delta > 0) color = '#10b981'; // green
        else if (delta > -5 && delta <= 0) color = '#f59e0b'; // yellow
        else if (delta <= -5) color = '#ef4444'; // red
        
        matchExpression.push(res.nodo_id, color);
      });
      
      matchExpression.push('#64748b'); // fallback
      
      mapInstance.setPaintProperty('nodos-layer', 'circle-color', matchExpression as any);
      mapInstance.setPaintProperty('nodos-layer', 'circle-radius', 5);
    } else {
      // Reset
      mapInstance.setPaintProperty('nodos-layer', 'circle-color', '#64748b');
      mapInstance.setPaintProperty('nodos-layer', 'circle-radius', 3);
    }
  }, [escenarioDetail, mapInstance]);

  const handleSimularCierre = async () => {
    if (!selectedPipe) return;
    
    try {
      const payload = {
        nombre: `Cierre de Tubería ${selectedPipe}`,
        descripcion: `Simulación de corte de servicio (Watermain Shutdown) en la tubería ${selectedPipe}.`,
        municipio_codigo: 'cerete',
        modificaciones: [
          {
            tipo: 'cerrar_valvula',
            elemento_id: selectedPipe,
            parametros: {}
          }
        ]
      };
      
      const newEscenario = await createMutation.mutateAsync(payload);
      await simulateMutation.mutateAsync(newEscenario.id);
      
      toaster.positive('Simulación iniciada en background. Consulta el historial en unos minutos.');
      setSelectedPipe(null);
      if (mapInstance) {
        mapInstance.setFilter('tuberias-highlight', ['in', 'id', '']);
      }
      
    } catch (error) {
      toaster.negative('Error al crear o iniciar el escenario de cierre.');
      console.error(error);
    }
  };

  return (
    <PageLayout.Content style={{ padding: 0, height: '100%', display: 'flex', flexDirection: 'column' }}>
    <div style={{ flex: 1, position: 'relative' }}>
      <MapContainer
        center={[-75.80, 8.89]}
        zoom={14}
        onMapLoad={handleMapLoad}
      />
      
      <Surface elevation={2} style={{ position: 'absolute', top: '16px', left: '16px', width: '360px', maxHeight: 'calc(100% - 32px)', zIndex: 10, padding: '16px', borderRadius: '8px', backgroundColor: 'var(--iui-color-background-backdrop)', display: 'flex', flexDirection: 'column' }}>
        <Text variant="headline" style={{ marginBottom: '8px' }}>Watermain Shutdown</Text>
        <Text variant="body" style={{ marginBottom: '24px', color: 'var(--iui-color-text-muted)' }}>
          Selecciona una tubería en el mapa para simular su cierre y evaluar el impacto (caída de presión) en la red.
        </Text>
        
        <Surface elevation={1} style={{ padding: '16px', marginBottom: '24px', borderRadius: '4px' }}>
          <Text variant="subheading">Tubería Seleccionada</Text>
          <Text variant="headline" style={{ marginTop: '8px', color: selectedPipe ? 'var(--iui-color-text)' : 'var(--iui-color-text-muted)' }}>
            {selectedPipe || 'Ninguna'}
          </Text>
          <Flex gap="s" style={{ marginTop: '16px' }}>
            <Button 
              styleType="high-visibility" 
              style={{ flex: 1 }}
              disabled={!selectedPipe || createMutation.isPending || simulateMutation.isPending}
              onClick={handleSimularCierre}
            >
              {simulateMutation.isPending ? 'Iniciando...' : 'Simular Cierre'}
            </Button>
            {selectedScenarioId && (
              <Button onClick={() => setSelectedScenarioId(null)}>Limpiar</Button>
            )}
          </Flex>
        </Surface>

        {escenarioDetail && escenarioDetail.resumen_resultados && (
          <Surface elevation={1} style={{ padding: '16px', marginBottom: '24px', borderRadius: '4px', borderLeft: '4px solid #f59e0b' }}>
            <Text variant="subheading" style={{ marginBottom: '8px' }}>Impacto de {escenarioDetail.nombre}</Text>
            <Flex flexDirection="column" gap="xs">
              <Text>Nodos Críticos (Rojo): <strong style={{color: '#ef4444'}}>{escenarioDetail.resumen_resultados.nodos_criticos_rojo}</strong></Text>
              <Text>Nodos Afectados (Amarillo): <strong style={{color: '#f59e0b'}}>{escenarioDetail.resumen_resultados.nodos_leve_amarillo}</strong></Text>
              <Text>Caída Promedio: <strong>{escenarioDetail.resumen_resultados.delta_promedio_mca} mca</strong></Text>
            </Flex>
          </Surface>
        )}

        <Text variant="title" style={{ marginBottom: '16px', borderBottom: '1px solid var(--iui-color-border)', paddingBottom: '8px' }}>Historial de Escenarios</Text>
        
        <div style={{ flex: 1, overflowY: 'auto' }}>
          {isLoading ? (
            <Text>Cargando...</Text>
          ) : escenarios && escenarios.length > 0 ? (
            <Flex flexDirection="column" gap="s">
              {escenarios.map(esc => (
                <Tile 
                  key={esc.id} 
                  name={esc.nombre} 
                  description={`Estado: ${esc.estado}`}
                  metadata={new Date(esc.creado_en).toLocaleDateString()}
                  style={{ width: '100%', cursor: 'pointer', border: selectedScenarioId === esc.id ? '2px solid var(--iui-color-theme)' : undefined }}
                  onClick={() => setSelectedScenarioId(esc.id)}
                />
              ))}
            </Flex>
          ) : (
            <Text style={{ color: 'var(--iui-color-text-muted)' }}>No hay escenarios recientes.</Text>
          )}
        </div>
      </Surface>
    </div>
    </PageLayout.Content>
  );
}
