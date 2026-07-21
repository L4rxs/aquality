// Capa delta en el mapa: colorea nodos según presion_delta_mca
// Semáforo de 5 colores: verde intenso → verde claro → amarillo → naranja → rojo
// Se superpone sobre las capas MVT existentes

import { useEffect, useRef } from 'react';
import type { Map as MapboxMap } from 'mapbox-gl';
import type { EscenarioDetalle, ResultadoNodo } from '@/types/hydraulic';
import { DELTA_SEMAFORO } from '@/types/hydraulic';

interface DeltaLayerProps {
  map: MapboxMap | null;
  escenario: EscenarioDetalle | null;
  visible: boolean;
}

const DELTA_SOURCE_ID = 'delta-results';
const DELTA_LAYER_ID = 'delta-circles';

// Convierte los resultados del escenario en GeoJSON para MapLibre
function resultadosToGeoJSON(
  resultados: ResultadoNodo[],
  nodoPositions: Map<string, [number, number]>
): GeoJSON.FeatureCollection {
  // Agrupar por nodo y tomar el delta promedio
  const nodoDeltaMap = new Map<string, number[]>();
  for (const r of resultados) {
    if (r.delta_presion_mca !== null) {
      const existing = nodoDeltaMap.get(r.nodo_id) ?? [];
      existing.push(r.delta_presion_mca);
      nodoDeltaMap.set(r.nodo_id, existing);
    }
  }

  const features: GeoJSON.Feature[] = [];
  for (const [nodoId, deltas] of nodoDeltaMap) {
    const avgDelta = deltas.reduce((a, b) => a + b, 0) / deltas.length;
    const position = nodoPositions.get(nodoId);

    // Si no tenemos la posición del nodo, lo omitimos
    if (!position) continue;

    features.push({
      type: 'Feature',
      geometry: {
        type: 'Point',
        coordinates: position,
      },
      properties: {
        nodo_id: nodoId,
        delta_mca: parseFloat(avgDelta.toFixed(2)),
        color: getDeltaColor(avgDelta),
      },
    });
  }

  return {
    type: 'FeatureCollection',
    features,
  };
}

// Determina el color del semáforo según el delta de presión
function getDeltaColor(delta: number): string {
  if (delta >= DELTA_SEMAFORO.mejora_alta.min) return DELTA_SEMAFORO.mejora_alta.color;
  if (delta >= DELTA_SEMAFORO.mejora_leve.min) return DELTA_SEMAFORO.mejora_leve.color;
  if (delta >= DELTA_SEMAFORO.neutro.min) return DELTA_SEMAFORO.neutro.color;
  if (delta >= DELTA_SEMAFORO.degradacion.min) return DELTA_SEMAFORO.degradacion.color;
  return DELTA_SEMAFORO.critico.color;
}

export function DeltaLayer({ map, escenario, visible }: DeltaLayerProps) {
  const addedRef = useRef(false);

  useEffect(() => {
    if (!map || !map.isStyleLoaded()) return;

    // Si no hay escenario completado o no es visible, limpiar capa
    if (!escenario || !escenario.resultados || !visible) {
      if (addedRef.current) {
        if (map.getLayer(DELTA_LAYER_ID)) map.removeLayer(DELTA_LAYER_ID);
        if (map.getSource(DELTA_SOURCE_ID)) map.removeSource(DELTA_SOURCE_ID);
        addedRef.current = false;
      }
      return;
    }

    // Obtener posiciones de nodos desde las capas MVT existentes
    const nodoPositions = new Map<string, [number, number]>();
    const renderedFeatures = map.queryRenderedFeatures({
      layers: ['nodos-layer'],
    } as any);
    for (const f of renderedFeatures) {
      const id = f.properties?.id as string | undefined;
      if (id && f.geometry.type === 'Point') {
        nodoPositions.set(id, f.geometry.coordinates as [number, number]);
      }
    }

    const geojson = resultadosToGeoJSON(escenario.resultados, nodoPositions);

    if (geojson.features.length === 0) {
      console.warn('[SCADA] DeltaLayer: sin nodos con posición conocida');
      return;
    }

    // Actualizar o crear la fuente GeoJSON
    const existingSource = map.getSource(DELTA_SOURCE_ID) as mapboxgl.GeoJSONSource | undefined;
    if (existingSource) {
      existingSource.setData(geojson);
    } else {
      map.addSource(DELTA_SOURCE_ID, {
        type: 'geojson',
        data: geojson,
      });

      map.addLayer({
        id: DELTA_LAYER_ID,
        type: 'circle',
        source: DELTA_SOURCE_ID,
        paint: {
          'circle-radius': [
            'interpolate', ['linear'], ['zoom'],
            8, 5,
            12, 9,
            16, 14,
          ],
          // Color desde la propiedad precalculada
          'circle-color': ['get', 'color'],
          'circle-opacity': 0.85,
          'circle-stroke-width': 2,
          'circle-stroke-color': '#0a1628',
        },
      });

      addedRef.current = true;
    }

    console.log(
      '[SCADA] DeltaLayer renderizada:',
      geojson.features.length,
      'nodos con semáforo'
    );

    return () => {
      // Cleanup se maneja en el siguiente efecto o desmontaje
    };
  }, [map, escenario, visible]);

  // Cleanup al desmontar
  useEffect(() => {
    return () => {
      if (map && addedRef.current) {
        if (map.getLayer(DELTA_LAYER_ID)) map.removeLayer(DELTA_LAYER_ID);
        if (map.getSource(DELTA_SOURCE_ID)) map.removeSource(DELTA_SOURCE_ID);
        addedRef.current = false;
      }
    };
  }, [map]);

  // Leyenda del semáforo
  if (!visible || !escenario?.resultados) return null;

  return (
    <div style={legendStyle}>
      <span style={legendTitleStyle}>Delta Presión</span>
      {Object.values(DELTA_SEMAFORO).map((item) => (
        <div key={item.label} style={legendItemStyle}>
          <span style={{ ...legendDotStyle, backgroundColor: item.color }} />
          <span style={legendLabelStyle}>{item.label}</span>
        </div>
      ))}
    </div>
  );
}

// ── Estilos ─────────────────────────────────────────────────────────────

const legendStyle: React.CSSProperties = {
  position: 'absolute',
  bottom: 24,
  left: 16,
  display: 'flex',
  flexDirection: 'column',
  gap: 4,
  padding: '10px 14px',
  backgroundColor: 'rgba(10,22,40,0.9)',
  borderRadius: 6,
  border: '1px solid var(--scada-border)',
  zIndex: 10,
};

const legendTitleStyle: React.CSSProperties = {
  fontSize: 10,
  fontWeight: 600,
  textTransform: 'uppercase',
  letterSpacing: '0.06em',
  color: 'var(--scada-text-muted)',
  marginBottom: 2,
};

const legendItemStyle: React.CSSProperties = {
  display: 'flex',
  alignItems: 'center',
  gap: 6,
};

const legendDotStyle: React.CSSProperties = {
  width: 10,
  height: 10,
  borderRadius: '50%',
  flexShrink: 0,
};

const legendLabelStyle: React.CSSProperties = {
  fontSize: 10,
  color: 'var(--scada-text-secondary)',
};
