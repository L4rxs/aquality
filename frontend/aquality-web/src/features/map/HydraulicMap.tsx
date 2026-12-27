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
  MAP_MAX_ZOOM,
  tileRequest,
} from "@/lib/maplibre/styles";

/** Layers that depend on the visibility of the pipes (F24a: flow, valves, pumps and their labels). */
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
/** Layers that depend on the visibility of the nodes. */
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

/** Organization of the user (F13), for the tiles without a chosen network; the component sets it. */
let mapOrganization: number | null = null;

/** Joint version of the tiles of every loaded network (it changes if one is reimported). */
function versionOfAll(): string {
  const { networkConfigs } = useMapStore.getState();
  return Object.keys(networkConfigs)
    .sort()
    .map((id) => networkConfigs[Number(id)]?.tilesVersion ?? "0")
    .join("-");
}

/**
 * Source of the tiles, read from the store at that moment (to add the sources): the chosen network
 * with its version or, without a network (F13), all those of the user's organization.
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

  // Query the active hydraulic anomalies
  const { data: anomalies } = useAnomalies(selectedNetworkId);

  // Hook specialised in the dynamic interactive anomaly layer (SRP)
  const { thresholds } = usePressureThresholds(selectedNetworkId);
  const { data: pressureStatus } = usePressureStatus(selectedNetworkId);
  useAnomaliesLayer(mapInstance, anomalies, thresholds, pressureStatus);
  // F24a: animated flow of the last simulation (with reduced motion, fixed arrows)
  useAnimatedFlow(mapInstance, activeLayers.includes("tuberias"));

  useEffect(() => {
    if (!mapContainerRef.current) return;

    // Demo mode: serve the synthetic network without the API
    if (DEMO_MODE) registerDemoTileProtocol();

    const map = new maplibregl.Map({
      container: mapContainerRef.current,
      // F24a: the style is set below with `transformStyle` (own glyphs)
      center: activeNetworkConfig?.center || [-75.7924, 8.8842],
      zoom: activeNetworkConfig?.zoom || 15.0,
      maxZoom: MAP_MAX_ZOOM,
      // Plan view by default: it is the most readable one to operate. 3D is turned on from the
      // controls.
      pitch: 0,
      bearing: 0,
      pitchWithRotate: true,
      canvasContextAttributes: { preserveDrawingBuffer: true },
      // F27b: the attribution is drawn by MapAttribution above the panels (always visible)
      attributionControl: false,
      transformRequest: tileRequest,
    });

    // Network layers (pipes and nodes), always below the results of each screen: they are inserted
    // in the "red" slot (see lib/maplibre/layers.ts). They are added once per style: in
    // `style.load` (initial and after changing the base map), never on each `styledata`.
    map.setStyle(DARK_STYLE_URL, { transformStyle: transformStyle });
    registerNumbersOnDemand(map);
    // Reference for the layer E2E tests (e2e/map-layers.spec.ts): it lets them read the order of
    // the layers and their sources. It gives no access to anything the browser does not already
    // have.
    (window as unknown as { __aqMap?: maplibregl.Map }).__aqMap = map;
    let loadStyle = 0;
    const addNetwork = async () => {
      const is = ++loadStyle;
      prepareStyle(map); // slots and ■/▲ shapes, synchronous
      registerHydraulicIcons(map); // hydraulic iconography (F24a), synchronous
      // Base of the tiles of the deployment (/config.json, read once per page).
      const { martinUrl } = await loadExecutionConfig();
      // Another `style.load` arrived while waiting: that one takes care of it.
      if (is !== loadStyle || !layersReady(map) || map.getSource("nodos")) return;

      // Step 0A of F27: tiles of the chosen network with its version (see tilesUrl)
      const tiledNetwork = currentTiledNetwork();
      map.addSource("nodos", { ...nodesSourceSpec(martinUrl, tiledNetwork), promoteId: "id" });
      map.addSource("tuberias", { ...pipesSourceSpec(martinUrl, tiledNetwork), promoteId: "id" });

      // Filter of the chosen network from the moment the layer is created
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

      // Order inside the "red" group: pipes, flow, valves and pumps, halo, junctions, assets,
      // labels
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

      // Restore the current visibility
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

    // MapLibre only fires `load` when it draws a frame, and a tile that fails does not ask for one: if
    // every tile fails after the last frame (without a chosen network, until the organization is
    // known), `load` never came and the map stayed empty.
    map.on("error", (e) => {
      console.error("[AQUALITY] Error del mapa:", e.error);
      map.triggerRepaint();
    });

    map.on("load", () => {
      setMapInstance(map);
      setMapZoom(map.getZoom());
    });

    map.on("zoom", () => setMapZoom(map.getZoom()));
    map.on("mousemove", (e) => setCursorCoords({ lat: e.lngLat.lat, lon: e.lngLat.lng }));
    map.on("mouseleave", () => setCursorCoords(null));

    // Interactive layers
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

    // CLICK (selection)
    map.on("click", (e) => {
      // While measuring, clicks place measuring points and do not select assets
      if (useUIStore.getState().activeTool === "measure") return;

      const features = map.queryRenderedFeatures(e.point, { layers: interactiveLayers });

      if (features.length > 0) {
        const feature = features[0];
        
        // Clear the previous selection visually
        if (selectedFeatureId.current) {
          map.setFeatureState(selectedFeatureId.current, { selected: false });
        }

        // Mark the new selection visually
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

  // If selectedElement is cleared from the UI (e.g. closing the panel), the FeatureState is removed
  useEffect(() => {
    if (!selectedElement && mapInstance && selectedFeatureId.current) {
      mapInstance.setFeatureState(selectedFeatureId.current, { selected: false });
      selectedFeatureId.current = null;
    }
  }, [selectedElement, mapInstance]);

  // Handle the manual layer toggle from the store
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
          // Ignore the error if the style is in transition and no style is loaded yet
        }
      });
    };

    toggleLayers(NODE_LAYERS, showNodes);
    toggleLayers(PIPE_LAYERS, showPipes);
  }, [activeLayers, mapInstance]);

  // Step 0A of F27: when the network changes or is reimported (new version), the sources ask for
  // other URLs; MapLibre discards the tiles of the previous one.
  const tileVersion = activeNetworkConfig?.tilesVersion ?? null;
  // F13: without a chosen network, the tiles are those of the user's organization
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

  // Handle the filter by network (network_id)
  useEffect(() => {
    if (!mapInstance || !layersReady(mapInstance)) return;

    try {
      const applyNetworkFilter = (layerId: string, baseFilter?: NetworkFilter) => {
        if (!mapInstance.getLayer(layerId)) return;
        
        if (selectedNetworkId === null) {
          // Restore the base filter if there is one
          mapInstance.setFilter(layerId, baseFilter || null);
        } else {
          // Combine the base filter with the network filter, making sure of the cast to number
          const networkFilter: NetworkFilter = ["==", ["to-number", ["get", "network_id"]], selectedNetworkId];
          if (baseFilter) {
            mapInstance.setFilter(layerId, ["all", baseFilter, networkFilter]);
          } else {
            mapInstance.setFilter(layerId, networkFilter);
          }
        }
      };

      // Update dynamic filters (simulation of anomalies/leaks)
      const activeLayer = mapInstance.getLayer("nodos-point");
      if (activeLayer) {
        const networkFilter: NetworkFilter | null = selectedNetworkId !== null ? ["==", ["get", "state"], "alert"] : null;
        mapInstance.setFilter("nodos-point", networkFilter);
        
        // Apply the highlighted style
        mapInstance.setPaintProperty(
          "nodos-point",
          "circle-color",
          selectedNetworkId !== null 
            ? (["match", ["get", "state"], "alert", "#FF4D4D", "#8FB8DE"] as NetworkFilter)
            : (["match", ["get", "type"], "Tank", "#A8AFB7", "Reservoir", "#8FB8DE", "Junction", "#8FB8DE", "#C6CBD1"] as NetworkFilter)
        );
      }

      // Apply to layers
      applyNetworkFilter("tuberias-casing-layer");
      applyNetworkFilter("tuberias-core-layer");
      // F24a: cartography layers with their own filter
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

      // Move the camera according to the configuration of the current network (multi-tenancy) (only
      // once per network and without undoing a framing: see networkCamera)
      if (shouldFlyToNetwork(mapInstance, selectedNetworkId, activeNetworkConfig !== null) && activeNetworkConfig) {
        mapInstance.flyTo({ center: activeNetworkConfig.center, zoom: activeNetworkConfig.zoom, duration: 1500 });
      }

    } catch (err) {
      console.error("[AQUALITY] Error aplicando filtro de red:", err);
    }
  }, [selectedNetworkId, activeNetworkConfig, mapInstance, layersLoaded]);

  // Fly to the target requested from outside the map (e.g. "Ir al activo" in the hub). It goes
  // after the network effect so this flight prevails.
  useEffect(() => {
    if (!mapInstance || !layersLoaded || !mapFocusTarget) return;
    markFramed(mapInstance);
    mapInstance.flyTo({ center: mapFocusTarget.center, zoom: mapFocusTarget.zoom, duration: 1500 });
    setMapFocusTarget(null);
  }, [mapFocusTarget, mapInstance, layersLoaded, setMapFocusTarget]);

  // Handle the change of base map. The initial style is already the dark one: it is only reloaded
  // if the user chooses another (it used to reload on mount and delete the layers just added).
  // `diff: false` forces a full reload, which fires `style.load` and adds slots, network and
  // results again; with the diff, MapLibre removed our own layers without notice.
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

      {/* ── LOADING SCREEN OF THE DIGITAL TWIN ── */}
      <AnimatePresence>
        {!layersLoaded && (
          <motion.div
            initial={{ opacity: 1 }}
            exit={{ opacity: 0 }}
            transition={{ duration: 0.8, ease: "easeInOut" }}
            className="absolute inset-0 z-50 flex flex-col items-center justify-center bg-surface-base"
            // Centred in the part of the map not covered by the module panel
            style={{ paddingLeft: "var(--ancho-panel-modulo, 0px)" }}
          >
            <div className="relative flex flex-col items-center">
              <AqualityMark size={88} className="mb-5" />

              <h2 className="mb-5 text-xl font-bold text-fg">AQUALITY</h2>

              <p className="text-[15px] text-fg-muted" role="status">Cargando la red…</p>
              {/* Indeterminate progress bar: shows activity without a spinner */}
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
