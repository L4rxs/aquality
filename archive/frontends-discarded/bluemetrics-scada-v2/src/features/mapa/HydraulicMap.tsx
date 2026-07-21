// Mapa principal del HMI SCADA — Mapbox GL con capas MVT de Martin (R14)
// Renderiza nodos y tuberías de la red hidráulica con data-driven styling
// Click en nodo abre el PropertiesPanel (filtrado en frontend, no API extra)

import { useEffect, useRef, useCallback } from 'react';
import mapboxgl from 'mapbox-gl';
import 'mapbox-gl/dist/mapbox-gl.css';
import { useScadaStore } from '@/store/scadaStore';
import { useUIStore } from '@/store/uiStore';
import {
  NODOS_SOURCE,
  TUBERIAS_SOURCE,
  NODOS_LAYER,
  NODOS_HIGHLIGHT_LAYER,
  TUBERIAS_LAYER,
  TUBERIAS_HIGHLIGHT_LAYER,
  SOURCE_IDS,
  LAYER_IDS,
} from '@/lib/mapbox/styles';

// Coordenadas de Cereté, Córdoba, Colombia (centro por defecto)
const DEFAULT_CENTER: [number, number] = [-75.79, 8.88];
const DEFAULT_ZOOM = 13;

export function HydraulicMap() {
  const mapContainer = useRef<HTMLDivElement>(null);
  const mapRef = useRef<mapboxgl.Map | null>(null);
  const selectNode = useScadaStore((s) => s.selectNode);
  const selectedNodeId = useScadaStore((s) => s.selectedNodeId);
  const setPropertiesPanelOpen = useUIStore((s) => s.setPropertiesPanelOpen);
  const loadRedHidraulica = useScadaStore((s) => s.loadRedHidraulica);
  const municipioId = useUIStore((s) => s.municipioId);

  // Callback para manejar el click en un nodo del mapa
  const handleNodeClick = useCallback(
    (e: mapboxgl.MapMouseEvent & { features?: mapboxgl.MapboxGeoJSONFeature[] }) => {
      const feature = e.features?.[0];
      if (!feature) return;

      const nodeId = feature.properties?.id as string;
      if (!nodeId) return;

      // Seleccionar nodo en el store (filtra del GeoJSON ya cargado)
      selectNode(nodeId);
      setPropertiesPanelOpen(true);

      // Actualizar capa de highlight para el nodo seleccionado
      const map = mapRef.current;
      if (map) {
        map.setFilter(LAYER_IDS.nodosHighlight, [
          '==',
          ['get', 'id'],
          nodeId,
        ]);
      }
    },
    [selectNode, setPropertiesPanelOpen]
  );

  // Inicialización del mapa
  useEffect(() => {
    if (!mapContainer.current || mapRef.current) return;

    console.log('[SCADA] Inicializando mapa Mapbox GL');

    // Token
    mapboxgl.accessToken = import.meta.env.VITE_MAPBOX_TOKEN || 'pk.eyJ1IjoiYmx1ZW1ldHJpY3MiLCJhIjoiY2xwYmgxN2FvMGh3NzJxbnFteTF6MGoxZiJ9.xxxxxx';

    const map = new mapboxgl.Map({
      container: mapContainer.current,
      // Estilo base de Mapbox Dark v11 u otro que encaje con la paleta SCADA
      style: 'mapbox://styles/mapbox/dark-v11',
      center: DEFAULT_CENTER,
      zoom: DEFAULT_ZOOM,
      maxZoom: 16,
      pitchWithRotate: false,       // Desactivar pitch para modo operador (R14)
      attributionControl: false,
    });

    // Controles de navegación (zoom +/-)
    map.addControl(new mapboxgl.NavigationControl({ showCompass: false }), 'top-right');

    // Cuando el mapa termina de cargar, agregar las capas MVT
    map.on('load', () => {
      console.log('[SCADA] Mapa cargado, agregando capas MVT');

      // Fuente MVT de tuberías
      map.addSource(SOURCE_IDS.tuberias, TUBERIAS_SOURCE);
      map.addLayer(TUBERIAS_LAYER as mapboxgl.AnyLayer);
      map.addLayer(TUBERIAS_HIGHLIGHT_LAYER as mapboxgl.AnyLayer);

      // Fuente MVT de nodos
      map.addSource(SOURCE_IDS.nodos, NODOS_SOURCE);
      map.addLayer(NODOS_LAYER as mapboxgl.AnyLayer);
      map.addLayer(NODOS_HIGHLIGHT_LAYER as mapboxgl.AnyLayer);

      // Click en nodo → seleccionar y abrir panel de propiedades
      map.on('click', LAYER_IDS.nodos, handleNodeClick);

      // Cursor pointer al pasar sobre nodos
      map.on('mouseenter', LAYER_IDS.nodos, () => {
        map.getCanvas().style.cursor = 'pointer';
      });
      map.on('mouseleave', LAYER_IDS.nodos, () => {
        map.getCanvas().style.cursor = '';
      });

      // Hover en tuberías: highlight
      map.on('mouseenter', LAYER_IDS.tuberias, (e) => {
        map.getCanvas().style.cursor = 'pointer';
        const featureId = e.features?.[0]?.properties?.id as string | undefined;
        if (featureId) {
          map.setFilter(LAYER_IDS.tuberiasHighlight, [
            '==',
            ['get', 'id'],
            featureId,
          ]);
        }
      });
      map.on('mouseleave', LAYER_IDS.tuberias, () => {
        map.getCanvas().style.cursor = '';
        map.setFilter(LAYER_IDS.tuberiasHighlight, [
          '==',
          ['get', 'id'],
          '',
        ]);
      });

      // Click en área vacía → limpiar selección
      map.on('click', (e) => {
        const features = map.queryRenderedFeatures(e.point, {
          layers: [LAYER_IDS.nodos],
        });
        if (features.length === 0) {
          selectNode(null);
          setPropertiesPanelOpen(false);
          map.setFilter(LAYER_IDS.nodosHighlight, [
            '==',
            ['get', 'id'],
            '',
          ]);
        }
      });

      console.log('[SCADA] Capas MVT agregadas correctamente');
    });

    mapRef.current = map;

    return () => {
      map.remove();
      mapRef.current = null;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  // Actualizar el highlight cuando cambia la selección desde otro componente
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !map.isStyleLoaded()) return;

    map.setFilter(LAYER_IDS.nodosHighlight, [
      '==',
      ['get', 'id'],
      selectedNodeId ?? '',
    ]);
  }, [selectedNodeId]);

  // Cargar datos de la red hidráulica al montar (para el PropertiesPanel)
  useEffect(() => {
    loadRedHidraulica(municipioId);
  }, [municipioId, loadRedHidraulica]);

  return (
    <div
      ref={mapContainer}
      className="absolute inset-0 w-full h-full"
    />
  );
}
