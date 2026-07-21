import { useState, useEffect } from 'react';
import { MapContainer } from '@/core/map/MapContainer';
import { useNodos, useTuberias } from '@/lib/api/hooks/useRedHidraulica';
import { Surface, Flex, Text, Button, IconButton, ButtonGroup, useToaster, Input } from '@itwin/itwinui-react';
import { PageLayout } from '@itwin/itwinui-layouts-react';
import type { Map as MapboxMap } from 'mapbox-gl';
import type { Feature } from 'geojson';
import { Plus, Edit, Trash2, MousePointer2 } from 'lucide-react';

type ToolMode = 'select' | 'add_node' | 'add_pipe' | 'delete';

export function EditorView() {
  const toaster = useToaster();
  const { data: tuberias } = useTuberias();
  const { data: nodos } = useNodos();

  const [mapInstance, setMapInstance] = useState<MapboxMap | null>(null);
  const [toolMode, setToolMode] = useState<ToolMode>('select');
  const [selectedElement, setSelectedElement] = useState<{ type: 'nodo' | 'tuberia', id: string, props: any } | null>(null);

  const handleMapLoad = (map: MapboxMap) => {
    setMapInstance(map);

    // Clic events
    map.on('click', 'editor-tuberias-layer', (e) => {
      if ((window as any).editorToolMode !== 'select') return;
      if (e.features && e.features.length > 0) {
        const feature = e.features[0] as unknown as Feature<GeoJSON.Geometry, any>;
        (window as any).setSelectedElement({ type: 'tuberia', id: feature.properties.id, props: feature.properties });
      }
    });

    map.on('click', 'editor-nodos-layer', (e) => {
      if ((window as any).editorToolMode !== 'select') return;
      if (e.features && e.features.length > 0) {
        const feature = e.features[0] as unknown as Feature<GeoJSON.Geometry, any>;
        (window as any).setSelectedElement({ type: 'nodo', id: feature.properties.id, props: feature.properties });
      }
    });
    
    map.on('click', (e) => {
      if ((window as any).editorToolMode === 'add_node') {
        toaster.informational(`Agregado nodo en lat: ${e.lngLat.lat.toFixed(4)}, lng: ${e.lngLat.lng.toFixed(4)}`);
      }
    });

    map.on('mouseenter', 'editor-nodos-layer', () => map.getCanvas().style.cursor = 'pointer');
    map.on('mouseleave', 'editor-nodos-layer', () => map.getCanvas().style.cursor = '');
    map.on('mouseenter', 'editor-tuberias-layer', () => map.getCanvas().style.cursor = 'pointer');
    map.on('mouseleave', 'editor-tuberias-layer', () => map.getCanvas().style.cursor = '');
  };

  useEffect(() => {
    if (!mapInstance || !mapInstance.isStyleLoaded()) return;

    if (tuberias) {
      if (!mapInstance.getSource('editor-tuberias-source')) {
        mapInstance.addSource('editor-tuberias-source', { type: 'geojson', data: tuberias });
        mapInstance.addLayer({
          id: 'editor-tuberias-layer',
          type: 'line',
          source: 'editor-tuberias-source',
          paint: { 'line-color': '#3b82f6', 'line-width': 3 },
        });
        mapInstance.addLayer({
          id: 'editor-tuberias-highlight',
          type: 'line',
          source: 'editor-tuberias-source',
          paint: { 'line-color': '#f59e0b', 'line-width': 5 },
          filter: ['in', 'id', '']
        });
      } else {
        (mapInstance.getSource('editor-tuberias-source') as mapboxgl.GeoJSONSource).setData(tuberias);
      }
    }

    if (nodos) {
      if (!mapInstance.getSource('editor-nodos-source')) {
        mapInstance.addSource('editor-nodos-source', { type: 'geojson', data: nodos });
        mapInstance.addLayer({
          id: 'editor-nodos-layer',
          type: 'circle',
          source: 'editor-nodos-source',
          paint: { 'circle-radius': 5, 'circle-color': '#64748b', 'circle-stroke-width': 1, 'circle-stroke-color': '#ffffff' },
        });
        mapInstance.addLayer({
          id: 'editor-nodos-highlight',
          type: 'circle',
          source: 'editor-nodos-source',
          paint: { 'circle-radius': 7, 'circle-color': '#f59e0b' },
          filter: ['in', 'id', '']
        });
      } else {
        (mapInstance.getSource('editor-nodos-source') as mapboxgl.GeoJSONSource).setData(nodos);
      }
    }
  }, [mapInstance, tuberias, nodos]);

  // Hack for mapbox events inside react
  useEffect(() => {
    (window as any).editorToolMode = toolMode;
  }, [toolMode]);

  useEffect(() => {
    (window as any).setSelectedElement = setSelectedElement;
  }, [setSelectedElement]);

  useEffect(() => {
    if (mapInstance && mapInstance.getStyle() && mapInstance.getLayer('editor-tuberias-highlight')) {
      if (selectedElement?.type === 'tuberia') {
        mapInstance.setFilter('editor-tuberias-highlight', ['in', 'id', selectedElement.id]);
        mapInstance.setFilter('editor-nodos-highlight', ['in', 'id', '']);
      } else if (selectedElement?.type === 'nodo') {
        mapInstance.setFilter('editor-nodos-highlight', ['in', 'id', selectedElement.id]);
        mapInstance.setFilter('editor-tuberias-highlight', ['in', 'id', '']);
      } else {
        mapInstance.setFilter('editor-tuberias-highlight', ['in', 'id', '']);
        mapInstance.setFilter('editor-nodos-highlight', ['in', 'id', '']);
      }
    }
  }, [selectedElement, mapInstance]);

  const handleSave = () => {
    toaster.positive('Cambios guardados en el escenario temporal (What-If).');
  };

  return (
    <PageLayout.Content style={{ padding: 0, height: '100%', display: 'flex', flexDirection: 'column' }}>
    <div style={{ flex: 1, position: 'relative' }}>
      
      {/* Map en el fondo */}
      <MapContainer
        center={[-75.80, 8.89]}
        zoom={14}
        onMapLoad={handleMapLoad}
      />
      
      {/* Floating Toolbar (Top Center) */}
      <Surface 
        elevation={2} 
        style={{ 
          position: 'absolute', top: 16, left: '50%', transform: 'translateX(-50%)', zIndex: 10, 
          padding: '8px', borderRadius: '8px', backgroundColor: 'var(--iui-color-background-backdrop)',
          backdropFilter: 'blur(10px)'
        }}
      >
        <ButtonGroup>
          <IconButton 
            isActive={toolMode === 'select'} 
            onClick={() => setToolMode('select')}
            title="Seleccionar"
          >
            <MousePointer2 size={18} />
          </IconButton>
          <IconButton 
            isActive={toolMode === 'add_node'} 
            onClick={() => { setToolMode('add_node'); setSelectedElement(null); }}
            title="Agregar Nodo"
          >
            <Plus size={18} />
          </IconButton>
          <IconButton 
            isActive={toolMode === 'add_pipe'} 
            onClick={() => { setToolMode('add_pipe'); setSelectedElement(null); }}
            title="Agregar Tubería"
          >
            <Edit size={18} />
          </IconButton>
          <IconButton 
            isActive={toolMode === 'delete'} 
            onClick={() => { setToolMode('delete'); setSelectedElement(null); }}
            title="Eliminar"
          >
            <Trash2 size={18} />
          </IconButton>
        </ButtonGroup>
      </Surface>

      {/* Left Panel: Estructura de Red (EpanetJS style) */}
      <Surface 
        elevation={2}
        style={{ 
          position: 'absolute', top: 80, left: 16, width: '250px', maxHeight: 'calc(100% - 96px)', zIndex: 10, padding: '16px', 
          borderRadius: '8px', backgroundColor: 'var(--iui-color-background-backdrop)',
          display: 'flex', flexDirection: 'column', overflowY: 'auto'
        }}
      >
        <Text variant="headline" style={{ marginBottom: '16px' }}>Estructura de Red</Text>
        <Flex flexDirection="column" gap="xs">
          <div style={{ padding: '8px', cursor: 'pointer', borderRadius: '4px', backgroundColor: 'var(--iui-color-background-hover)' }}>
            <Text variant="body">Nodos ({nodos?.features.length || 0})</Text>
          </div>
          <div style={{ padding: '8px', cursor: 'pointer', borderRadius: '4px' }}>
            <Text variant="body">Tuberías ({tuberias?.features.length || 0})</Text>
          </div>
          <div style={{ padding: '8px', cursor: 'pointer', borderRadius: '4px' }}>
            <Text variant="body">Bombas (0)</Text>
          </div>
          <div style={{ padding: '8px', cursor: 'pointer', borderRadius: '4px' }}>
            <Text variant="body">Tanques (0)</Text>
          </div>
          <div style={{ padding: '8px', cursor: 'pointer', borderRadius: '4px' }}>
            <Text variant="body">Válvulas (0)</Text>
          </div>
        </Flex>
      </Surface>

      {/* Right Properties Panel (Floating) */}
      <Surface 
        elevation={2}
        style={{ 
          position: 'absolute', top: 16, right: 16, width: '320px', maxHeight: 'calc(100% - 32px)', zIndex: 10, padding: '16px', 
          borderRadius: '8px', backgroundColor: 'var(--iui-color-background-backdrop)',
          display: 'flex', flexDirection: 'column', overflowY: 'auto'
        }}
      >
        <Text variant="headline" style={{ marginBottom: '16px' }}>Propiedades</Text>
        
        {selectedElement ? (
          <Flex flexDirection="column" gap="m">
            <Text variant="subheading">Elemento: {selectedElement.id}</Text>
            <Text variant="body" style={{ color: 'var(--iui-color-text-muted)', marginBottom: '8px' }}>
              Tipo: {selectedElement.type.toUpperCase()}
            </Text>
            
            {Object.keys(selectedElement.props).filter(k => k !== 'id' && k !== 'tipo' && k !== 'municipio_id').map(key => (
              <Flex flexDirection="column" gap="xs" key={key}>
                <Text variant="small">{key.replace('_', ' ').toUpperCase()}</Text>
                <Input defaultValue={selectedElement.props[key] || ''} />
              </Flex>
            ))}

            <Button styleType="high-visibility" style={{ marginTop: '16px' }} onClick={handleSave}>
              Guardar Cambios
            </Button>
          </Flex>
        ) : (
          <Text style={{ color: 'var(--iui-color-text-muted)' }}>
            Selecciona un elemento en el mapa usando la herramienta de flecha para ver o editar sus propiedades.
          </Text>
        )}
      </Surface>

    </div>
    </PageLayout.Content>
  );
}
