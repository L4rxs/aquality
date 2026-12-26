// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"use client";

import React, { useEffect, useRef } from "react";
import { DEMO_MODE } from "@/lib/demo";
import { loadExecutionConfig } from "@/lib/config/runtime";
import { registerDemoTileProtocol } from "@/lib/demo/tileProtocol";
import { motion, AnimatePresence } from "framer-motion";
import maplibregl from "maplibre-gl";
import "maplibre-gl/dist/maplibre-gl.css";
import { useUIStore } from "@/store/uiStore";
import { useMapStore } from "@/store/mapStore";
import { markFramed, shouldFlyToNetwork } from "@/lib/maplibre/networkCamera";
import { useMapInstanceStore } from "@/store/mapInstanceStore";
import { useAnomalies } from "@/hooks/useAnomalies";
import { useAnomaliesLayer } from "./hooks/useAnomaliesLayer";
import { usePressureThresholds } from "@/hooks/usePressureThresholds";
import { usePressureStatus } from "@/hooks/usePressureStatus";
import { useCurrentUser } from "@/hooks/useCurrentUser";
import { registerHydraulicIcons } from "@/lib/maplibre/hydraulicIcons";
import { DARK_STYLE_URL, SATELLITE_STYLE, transformStyle } from "@/lib/maplibre/baseStyle";
import { useAnimatedFlow } from "./hooks/useAnimatedFlow";
import MapLegend from "./MapLegend";
import { addLayer, layersReady, NETWORK_READY_EVENT, prepareStyle, registerNumbersOnDemand } from "@/lib/maplibre/layers";
import {
  nodesSourceSpec,
  pipesSourceSpec,
  tilesUrl,
  type TileOrganization,
  type TiledNetwork,
  pipesCasingLayerSpec,
  pipesCoreLayerSpec,
  nodesHaloLayerSpec,
  nodesJunctionLayerSpec,
  nodesSymbolLayerSpec,
  nodesIconLayerSpec,
  pipesClosedLayerSpec,
  flowLayers,
  flowArrowsLayerSpec,
  valveLayers,
  pumpsPlateLayerSpec,
  pumpsIconLayerSpec,
  assetsLabelsLayerSpec,
  linksLabelsLayerSpec,
  junctionsLabelsLayerSpec,
  filterOf,
} from "@/lib/maplibre/styles";

/** Capas que dependen de la visibilidad de las tuberías (F24a: flujo, válvulas, bombas y sus etiquetas). */
const PIPE_LAYERS = [
  "tuberias-casing-layer",
  "tuberias-core-layer",
  "tuberias-cerradas-layer",
  "valvulas-regulacion",
  "valvulas-cierre",
  "bombas-ficha-layer",
  "bombas-icono-layer",
  "etiquetas-enlaces",
];
/** Capas que dependen de la visibilidad de los nodos. */
const NODE_LAYERS = [
  "nodos-halo-layer",
  "nodos-junction-layer",
  "nodos-symbol-layer",
  "nodos-icon-layer",
  "etiquetas-activos",
  "etiquetas-uniones",
];
import MapControls from "./MapControls";
import { AqualityMark } from "@/components/brand/AqualityLogo";

type NetworkFilter = maplibregl.ExpressionSpecification;

/** Organización del usuario (F13), para las teselas sin red elegida; la fija el componente. */
let mapOrganization: number | null = null;

/** Versión conjunta de las teselas de todas las redes cargadas (cambia si se reimporta alguna). */
function versionOfAll(): string {
  const { networkConfigs } = useMapStore.getState();
  return Object.keys(networkConfigs)
    .sort()
    .map((id) => networkConfigs[Number(id)]?.tilesVersion ?? "0")
    .join("-");
}

/**
 * Fuente de las teselas, leída del store en el momento (para el alta de las fuentes): la red
 * elegida con su versión o, sin red (F13), todas las de la organización del usuario.
 */
function currentTiledNetwork(): TiledNetwork | TileOrganization {
  const { selectedNetworkId, networkConfigs } = useMapStore.getState();
  if (selectedNetworkId == null) return { organizationId: mapOrganization, version: versionOfAll() };
  return { id: selectedNetworkId, version: networkConfigs[selectedNetworkId]?.tilesVersion ?? null };
}

export default function HydraulicMap() {
  const mapContainerRef = useRef<HTMLDivElement>(null);
  const hoveredFeatureId = useRef<{ id: string | number; source: string; sourceLayer: string } | null>(null);
  const selectedFeatureId = useRef<{ id: string | number; source: string; sourceLayer: string } | null>(null);

  const { setCursorCoords, setMapZoom, mapFocusTarget, setMapFocusTarget } = useUIStore();
  const { mapInstance, setMapInstance } = useMapInstanceStore();
  const { activeLayers, selectElement, selectedElement, baseMap, selectedNetworkId, activeNetworkConfig } = useMapStore();
  
  const [layersLoaded, setLayersLoaded] = React.useState(false);

  // Consultar anomalías hidráulicas activas
  const { data: anomalies } = useAnomalies(selectedNetworkId);

  // Hook especializado para la capa dinámica de anomalías interactiva (SRP)
  const { thresholds } = usePressureThresholds(selectedNetworkId);
  const { data: pressureStatus } = usePressureStatus(selectedNetworkId);
  useAnomaliesLayer(mapInstance, anomalies, thresholds, pressureStatus);
  // F24a: flujo animado de la última simulación (con movimiento reducido, flechas fijas)
  useAnimatedFlow(mapInstance, activeLayers.includes("tuberias"));

  useEffect(() => {
    if (!mapContainerRef.current) return;

    // Modo demo: servir la red sintética sin Martin
    if (DEMO_MODE) registerDemoTileProtocol();

    const map = new maplibregl.Map({
      container: mapContainerRef.current,
      // F24a: el estilo se pone abajo con `transformarEstilo` (glifos propios)
      center: activeNetworkConfig?.center || [-75.7924, 8.8842],
      zoom: activeNetworkConfig?.zoom || 15.0,
      maxZoom: 16.0,
      // Vista en planta por defecto: es la más legible para operar. El 3D se activa desde los controles.
      pitch: 0,
      bearing: 0,
      pitchWithRotate: true,
      canvasContextAttributes: { preserveDrawingBuffer: true },
      // F27b: la atribución la dibuja AtribucionMapa por encima de los paneles (siempre visible)
      attributionControl: false,
    });

    // Capas de la red (tuberías y nodos), siempre debajo de los resultados de
    // cada pantalla: se insertan en la ranura "red" (ver lib/maplibre/layers.ts).
    // Se agregan una sola vez por estilo: en `style.load` (inicial y tras cambiar
    // el mapa base), nunca en cada `styledata`.
    map.setStyle(DARK_STYLE_URL, { transformStyle: transformStyle });
    registerNumbersOnDemand(map);
    // Referencia para los E2E de capas (e2e/map-layers.spec.ts): permite leer el
    // orden de las capas y sus fuentes. No da acceso a nada que el navegador no
    // tenga ya.
    (window as unknown as { __aqMap?: maplibregl.Map }).__aqMap = map;
    let loadStyle = 0;
    const addNetwork = async () => {
      const is = ++loadStyle;
      prepareStyle(map); // ranuras y formas ■/▲, síncrono
      registerHydraulicIcons(map); // iconografía hidráulica (F24a), síncrona
      // URL de Martin del despliegue (/config.json, leída una vez por página).
      const { martinUrl } = await loadExecutionConfig();
      // Otro `style.load` llegó mientras se esperaba: ese se encarga.
      if (is !== loadStyle || !layersReady(map) || map.getSource("nodos")) return;

      // Paso 0A de F27: teselas de la red elegida con su versión (ver urlTeselas)
      const tiledNetwork = currentTiledNetwork();
      map.addSource("nodos", { ...nodesSourceSpec(martinUrl, tiledNetwork), promoteId: "id" });
      map.addSource("tuberias", { ...pipesSourceSpec(martinUrl, tiledNetwork), promoteId: "id" });

      // Filtro de la red elegida desde el nacimiento de la capa
      const initialNetworkId = useMapStore.getState().selectedNetworkId;
      const initialNetworkFilter: NetworkFilter | null = initialNetworkId !== null
        ? ["==", ["to-number", ["get", "network_id"]], initialNetworkId]
        : null;

      const addLayerWithFilter = (layerSpec: maplibregl.LayerSpecification, baseFilter?: NetworkFilter) => {
        let filterToApply: NetworkFilter | null = baseFilter || null;
        if (initialNetworkFilter) {
          filterToApply = filterToApply ? ["all", filterToApply, initialNetworkFilter] : initialNetworkFilter;
        }
        addLayer(map, filterToApply ? ({ ...layerSpec, filter: filterToApply } as maplibregl.LayerSpecification) : layerSpec, "red");
      };

      // Orden dentro del grupo "red": tuberías, flujo, válvulas y bombas, halo, uniones, activos, etiquetas
      addLayerWithFilter(pipesCasingLayerSpec);
      addLayerWithFilter(pipesCoreLayerSpec);
      addLayerWithFilter(pipesClosedLayerSpec, filterOf(pipesClosedLayerSpec));
      for (const layer of flowLayers) addLayerWithFilter(layer, filterOf(layer));
      addLayerWithFilter(flowArrowsLayerSpec, filterOf(flowArrowsLayerSpec));
      for (const layer of valveLayers) addLayerWithFilter(layer, filterOf(layer));
      addLayerWithFilter(pumpsPlateLayerSpec, filterOf(pumpsPlateLayerSpec));
      addLayerWithFilter(pumpsIconLayerSpec, filterOf(pumpsIconLayerSpec));
      addLayerWithFilter(nodesHaloLayerSpec);
      addLayerWithFilter(nodesJunctionLayerSpec, [
        "==", ["downcase", ["coalesce", ["get", "type"], "junction"]], "junction"
      ]);
      addLayerWithFilter(nodesSymbolLayerSpec, [
        "!=", ["downcase", ["coalesce", ["get", "type"], "junction"]], "junction"
      ]);
      addLayerWithFilter(nodesIconLayerSpec, [
        "!=", ["downcase", ["coalesce", ["get", "type"], "junction"]], "junction"
      ]);
      addLayerWithFilter(assetsLabelsLayerSpec, filterOf(assetsLabelsLayerSpec));
      addLayerWithFilter(linksLabelsLayerSpec, filterOf(linksLabelsLayerSpec));
      addLayerWithFilter(junctionsLabelsLayerSpec, filterOf(junctionsLabelsLayerSpec));

      // Restaurar estado de visibilidad actual
      const currentActiveLayers = useMapStore.getState().activeLayers;
      const toggleLayers = (layersList: string[], isVisible: boolean) => {
        layersList.forEach(id => {
          if (map.getLayer(id)) map.setLayoutProperty(id, "visibility", isVisible ? "visible" : "none");
        });
      };
      toggleLayers(NODE_LAYERS, currentActiveLayers.includes("nodos"));
      toggleLayers(PIPE_LAYERS, currentActiveLayers.includes("tuberias"));

      map.fire(NETWORK_READY_EVENT);
      setLayersLoaded(true);
    };

    map.on("style.load", () => {
      addNetwork().catch((err) => console.error("[AQUALITY] No se pudieron agregar las capas de la red:", err));
    });

    map.on("load", () => {
      setMapInstance(map);
      setMapZoom(map.getZoom());
    });

    map.on("zoom", () => setMapZoom(map.getZoom()));
    map.on("mousemove", (e) => setCursorCoords({ lat: e.lngLat.lat, lon: e.lngLat.lng }));
    map.on("mouseleave", () => setCursorCoords(null));

    // Capas interactivas
    const interactiveLayers = ["tuberias-casing-layer", "nodos-junction-layer", "nodos-symbol-layer"];

    interactiveLayers.forEach((layer) => {
      // HOVER IN
      map.on("mousemove", layer, (e) => {
        if (e.features && e.features.length > 0) {
          map.getCanvas().style.cursor = "pointer";
          const feature = e.features[0];

          if (hoveredFeatureId.current && hoveredFeatureId.current.id !== feature.id) {
            map.setFeatureState(hoveredFeatureId.current, { hover: false });
          }

          if (feature.id) {
            hoveredFeatureId.current = { id: feature.id, source: feature.source, sourceLayer: feature.sourceLayer || "" };
            map.setFeatureState(hoveredFeatureId.current, { hover: true });
          }
        }
      });

      // HOVER OUT
      map.on("mouseleave", layer, () => {
        map.getCanvas().style.cursor = "";
        if (hoveredFeatureId.current) {
          map.setFeatureState(hoveredFeatureId.current, { hover: false });
          hoveredFeatureId.current = null;
        }
      });
    });

    // CLICK (Selección)
    map.on("click", (e) => {
      // Mientras se mide, los clics colocan puntos de medición y no seleccionan activos
      if (useUIStore.getState().activeTool === "measure") return;

      const features = map.queryRenderedFeatures(e.point, { layers: interactiveLayers });

      if (features.length > 0) {
        const feature = features[0];
        
        // Limpiar selección previa visualmente
        if (selectedFeatureId.current) {
          map.setFeatureState(selectedFeatureId.current, { selected: false });
        }

        // Marcar nueva selección visualmente
        if (feature.id) {
          selectedFeatureId.current = { id: feature.id, source: feature.source, sourceLayer: feature.sourceLayer || "" };
          map.setFeatureState(selectedFeatureId.current, { selected: true });
        }

        const type = feature.layer.id.includes("nodos") ? "nodo" : "tuberia";
        selectElement({
          id: feature.properties.id?.toString() || feature.id?.toString(),
          type,
          properties: feature.properties,
        });
      } else {
        if (selectedFeatureId.current) {
          map.setFeatureState(selectedFeatureId.current, { selected: false });
          selectedFeatureId.current = null;
        }
        selectElement(null);
      }
    });

    return () => {
      map.remove();
      setMapInstance(null);
    };
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [setCursorCoords, setMapZoom, setMapInstance, selectElement]);

  // Si se limpia el selectedElement desde la UI (ej. cerrando el panel), quitamos el FeatureState
  useEffect(() => {
    if (!selectedElement && mapInstance && selectedFeatureId.current) {
      mapInstance.setFeatureState(selectedFeatureId.current, { selected: false });
      selectedFeatureId.current = null;
    }
  }, [selectedElement, mapInstance]);

  // Manejar el toggle manual de capas desde el store
  useEffect(() => {
    if (!mapInstance || !layersReady(mapInstance)) return;

    const showNodes = activeLayers.includes("nodos");
    const showPipes = activeLayers.includes("tuberias");

    const toggleLayers = (layersList: string[], isVisible: boolean) => {
      layersList.forEach(id => {
        try {
          if (mapInstance.getLayer(id)) {
            mapInstance.setLayoutProperty(id, "visibility", isVisible ? "visible" : "none");
          }
        // eslint-disable-next-line @typescript-eslint/no-unused-vars
        } catch (e) {
          // Ignorar error si el estilo está transicionando y no hay estilo cargado aún
        }
      });
    };

    toggleLayers(NODE_LAYERS, showNodes);
    toggleLayers(PIPE_LAYERS, showPipes);
  }, [activeLayers, mapInstance]);

  // Paso 0A de F27: al cambiar de red o al reimportarla (versión nueva), las
  // fuentes piden otras URL; MapLibre descarta las teselas de la anterior.
  const tileVersion = activeNetworkConfig?.tilesVersion ?? null;
  // F13: sin red elegida, las teselas son las de la organización del usuario
  const { data: user } = useCurrentUser();
  const organizationId = user?.organization_id ?? null;
  useEffect(() => {
    mapOrganization = organizationId;
  }, [organizationId]);
  useEffect(() => {
    if (!mapInstance || !layersReady(mapInstance)) return;
    let cancelled = false;
    void loadExecutionConfig().then(({ martinUrl }) => {
      if (cancelled) return;
      const network = selectedNetworkId != null ? { id: selectedNetworkId, version: tileVersion } : currentTiledNetwork();
      for (const layer of ["nodos", "tuberias"] as const) {
        const source = mapInstance.getSource(layer) as maplibregl.VectorTileSource | undefined;
        const url = tilesUrl(martinUrl, layer, network);
        if (source && source.tiles?.[0] !== url) source.setTiles([url]);
      }
    });
    return () => {
      cancelled = true;
    };
  }, [mapInstance, selectedNetworkId, tileVersion, organizationId]);

  // Manejar el filtrado por red (red_id)
  useEffect(() => {
    if (!mapInstance || !layersReady(mapInstance)) return;

    try {
      const applyNetworkFilter = (layerId: string, baseFilter?: NetworkFilter) => {
        if (!mapInstance.getLayer(layerId)) return;
        
        if (selectedNetworkId === null) {
          // Restaurar filtro base si existe
          mapInstance.setFilter(layerId, baseFilter || null);
        } else {
          // Combinar filtro base con el filtro de red asegurando casteo a número
          const networkFilter: NetworkFilter = ["==", ["to-number", ["get", "network_id"]], selectedNetworkId];
          if (baseFilter) {
            mapInstance.setFilter(layerId, ["all", baseFilter, networkFilter]);
          } else {
            mapInstance.setFilter(layerId, networkFilter);
          }
        }
      };

      // Actualizar filtros dinámicos (Simulación de anomalías/fugas)
      const activeLayer = mapInstance.getLayer("nodos-point");
      if (activeLayer) {
        const networkFilter: NetworkFilter | null = selectedNetworkId !== null ? ["==", ["get", "state"], "alert"] : null;
        mapInstance.setFilter("nodos-point", networkFilter);
        
        // Aplicar estilo resaltado
        mapInstance.setPaintProperty(
          "nodos-point",
          "circle-color",
          selectedNetworkId !== null 
            ? (["match", ["get", "state"], "alert", "#FF4D4D", "#8FB8DE"] as NetworkFilter)
            : (["match", ["get", "type"], "Tank", "#A8AFB7", "Reservoir", "#8FB8DE", "Junction", "#8FB8DE", "#C6CBD1"] as NetworkFilter)
        );
      }

      // Aplicar a capas
      applyNetworkFilter("tuberias-casing-layer");
      applyNetworkFilter("tuberias-core-layer");
      // F24a: capas de la cartografía con su filtro propio
      for (const layer of [pipesClosedLayerSpec, ...flowLayers, flowArrowsLayerSpec, ...valveLayers,
        pumpsPlateLayerSpec, pumpsIconLayerSpec, assetsLabelsLayerSpec, linksLabelsLayerSpec,
        junctionsLabelsLayerSpec]) {
        applyNetworkFilter(layer.id, filterOf(layer));
      }
      applyNetworkFilter("nodos-halo-layer");
      applyNetworkFilter("nodos-junction-layer", [
        "==", ["downcase", ["coalesce", ["get", "type"], "junction"]], "junction"
      ]);
      applyNetworkFilter("nodos-symbol-layer", [
        "!=", ["downcase", ["coalesce", ["get", "type"], "junction"]], "junction"
      ]);
      applyNetworkFilter("nodos-icon-layer", [
        "!=", ["downcase", ["coalesce", ["get", "type"], "junction"]], "junction"
      ]);

      // Mover la cámara dinámicamente según la configuración de la red actual (Multi-tenancy)
      // (solo una vez por red y sin deshacer un encuadre: ver networkCamera)
      if (shouldFlyToNetwork(mapInstance, selectedNetworkId, activeNetworkConfig !== null) && activeNetworkConfig) {
        mapInstance.flyTo({ center: activeNetworkConfig.center, zoom: activeNetworkConfig.zoom, duration: 1500 });
      }

    } catch (err) {
      console.error("[AQUALITY] Error aplicando filtro de red:", err);
    }
  }, [selectedNetworkId, activeNetworkConfig, mapInstance, layersLoaded]);

  // Volar al destino pedido desde fuera del mapa (p. ej. "Ir al activo" en el hub).
  // Va despues del efecto de red para que este vuelo sea el que prevalece.
  useEffect(() => {
    if (!mapInstance || !layersLoaded || !mapFocusTarget) return;
    markFramed(mapInstance);
    mapInstance.flyTo({ center: mapFocusTarget.center, zoom: mapFocusTarget.zoom, duration: 1500 });
    setMapFocusTarget(null);
  }, [mapFocusTarget, mapInstance, layersLoaded, setMapFocusTarget]);

  // Manejar cambio de mapa base. El estilo inicial ya es el oscuro: solo se
  // recarga si el usuario elige otro (antes se recargaba al montar y borraba
  // las capas recién agregadas). `diff: false` fuerza una recarga completa, que
  // dispara `style.load` y vuelve a agregar ranuras, red y resultados; con el
  // diff, MapLibre quitaba las capas propias sin avisar.
  const appliedBaseMap = useRef<string>("dark");
  useEffect(() => {
    if (!mapInstance || appliedBaseMap.current === baseMap) return;
    appliedBaseMap.current = baseMap;
    setLayersLoaded(false);
    mapInstance.setStyle(baseMap === "satellite" ? SATELLITE_STYLE : DARK_STYLE_URL, {
      diff: false,
      transformStyle: transformStyle,
    });
  }, [baseMap, mapInstance]);

  return (
    <div className="w-full h-full relative">
      <div ref={mapContainerRef} className="w-full h-full" />
      <MapControls />
      <MapLegend map={layersLoaded ? mapInstance : null} thresholds={thresholds} />

      {/* ── PANTALLA DE CARGA DEL GEMELO DIGITAL ── */}
      <AnimatePresence>
        {!layersLoaded && (
          <motion.div
            initial={{ opacity: 1 }}
            exit={{ opacity: 0 }}
            transition={{ duration: 0.8, ease: "easeInOut" }}
            className="absolute inset-0 z-50 flex flex-col items-center justify-center bg-surface-base"
            // Centrada en la parte del mapa que no tapa el panel del módulo
            style={{ paddingLeft: "var(--ancho-panel-modulo, 0px)" }}
          >
            <div className="relative flex flex-col items-center">
              <AqualityMark size={88} className="mb-5" />

              <h2 className="mb-5 text-xl font-bold text-fg">AQUALITY</h2>

              <p className="text-[15px] text-fg-muted" role="status">Cargando la red…</p>
              {/* Barra de progreso indeterminada: indica actividad sin spinner */}
              <div className="mt-3 h-0.5 w-40 overflow-hidden bg-line" aria-hidden>
                <motion.div
                  className="h-full w-1/3 bg-fg-muted"
                  animate={{ x: ["-100%", "300%"] }}
                  transition={{ duration: 1.4, repeat: Infinity, ease: "easeInOut" }}
                />
              </div>
            </div>
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  );
}
