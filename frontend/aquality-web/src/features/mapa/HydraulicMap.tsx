// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"use client";

import React, { useEffect, useRef } from "react";
import { DEMO_MODE } from "@/lib/demo";
import { cargarConfigEjecucion } from "@/lib/config/runtime";
import { registerDemoTileProtocol } from "@/lib/demo/tileProtocol";
import { motion, AnimatePresence } from "framer-motion";
import maplibregl from "maplibre-gl";
import "maplibre-gl/dist/maplibre-gl.css";
import { useUIStore } from "@/store/uiStore";
import { useMapStore } from "@/store/mapStore";
import { markFramed, shouldFlyToNetwork } from "@/lib/maplibre/networkCamera";
import { useMapInstanceStore } from "@/store/mapInstanceStore";
import { useAnomalias } from "@/hooks/useAnomalias";
import { useAnomaliesLayer } from "./hooks/useAnomaliesLayer";
import { useUmbralesPresion } from "@/hooks/useUmbralesPresion";
import { useEstadoPresion } from "@/hooks/useEstadoPresion";
import { useUsuarioActual } from "@/hooks/useUsuarioActual";
import { registrarIconosHidraulicos } from "@/lib/maplibre/iconosHidraulicos";
import { ESTILO_OSCURO_URL, ESTILO_SATELITE, transformarEstilo } from "@/lib/maplibre/estiloBase";
import { useFlujoAnimado } from "./hooks/useFlujoAnimado";
import LeyendaMapa from "./LeyendaMapa";
import { agregarCapa, capasListas, EVENTO_RED_LISTA, prepararEstilo, registrarNumerosBajoDemanda } from "@/lib/maplibre/capas";
import {
  nodosSourceSpec,
  tuberiasSourceSpec,
  urlTeselas,
  type OrganizacionTeselas,
  type RedTeselas,
  tuberiasCasingLayerSpec,
  tuberiasCoreLayerSpec,
  nodosHaloLayerSpec,
  nodosJunctionLayerSpec,
  nodosSymbolLayerSpec,
  nodosIconLayerSpec,
  tuberiasCerradasLayerSpec,
  capasFlujo,
  flujoFlechasLayerSpec,
  capasValvulas,
  bombasFichaLayerSpec,
  bombasIconoLayerSpec,
  etiquetasActivosLayerSpec,
  etiquetasEnlacesLayerSpec,
  etiquetasUnionesLayerSpec,
  filtroDe,
} from "@/lib/maplibre/styles";

/** Capas que dependen de la visibilidad de las tuberías (F24a: flujo, válvulas, bombas y sus etiquetas). */
const CAPAS_TUBERIAS = [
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
const CAPAS_NODOS = [
  "nodos-halo-layer",
  "nodos-junction-layer",
  "nodos-symbol-layer",
  "nodos-icon-layer",
  "etiquetas-activos",
  "etiquetas-uniones",
];
import MapControls from "./MapControls";
import { AqualityMark } from "@/components/brand/AqualityLogo";

/** Organización del usuario (F13), para las teselas sin red elegida; la fija el componente. */
let organizacionDelMapa: number | null = null;

/** Versión conjunta de las teselas de todas las redes cargadas (cambia si se reimporta alguna). */
function versionDeTodas(): string {
  const { networkConfigs } = useMapStore.getState();
  return Object.keys(networkConfigs)
    .sort()
    .map((id) => networkConfigs[Number(id)]?.teselasVersion ?? "0")
    .join("-");
}

/**
 * Fuente de las teselas, leída del store en el momento (para el alta de las fuentes): la red
 * elegida con su versión o, sin red (F13), todas las de la organización del usuario.
 */
function redTeselasActual(): RedTeselas | OrganizacionTeselas {
  const { selectedNetworkId, networkConfigs } = useMapStore.getState();
  if (selectedNetworkId == null) return { organizacionId: organizacionDelMapa, version: versionDeTodas() };
  return { id: selectedNetworkId, version: networkConfigs[selectedNetworkId]?.teselasVersion ?? null };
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
  const { data: anomalias } = useAnomalias(selectedNetworkId);

  // Hook especializado para la capa dinámica de anomalías interactiva (SRP)
  const { umbrales } = useUmbralesPresion(selectedNetworkId);
  const { data: estadoPresion } = useEstadoPresion(selectedNetworkId);
  useAnomaliesLayer(mapInstance, anomalias, umbrales, estadoPresion);
  // F24a: flujo animado de la última simulación (con movimiento reducido, flechas fijas)
  useFlujoAnimado(mapInstance, activeLayers.includes("tuberias"));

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
      preserveDrawingBuffer: true,
      // F27b: la atribución la dibuja AtribucionMapa por encima de los paneles (siempre visible)
      attributionControl: false,
    // eslint-disable-next-line @typescript-eslint/no-explicit-any
    } as any);

    // Capas de la red (tuberías y nodos), siempre debajo de los resultados de
    // cada pantalla: se insertan en la ranura "red" (ver lib/maplibre/capas.ts).
    // Se agregan una sola vez por estilo: en `style.load` (inicial y tras cambiar
    // el mapa base), nunca en cada `styledata`.
    map.setStyle(ESTILO_OSCURO_URL, { transformStyle: transformarEstilo });
    registrarNumerosBajoDemanda(map);
    // Referencia para los E2E de capas (e2e/capas-mapa.spec.ts): permite leer el
    // orden de las capas y sus fuentes. No da acceso a nada que el navegador no
    // tenga ya.
    (window as unknown as { __aqMapa?: maplibregl.Map }).__aqMapa = map;
    let cargaEstilo = 0;
    const agregarRed = async () => {
      const esta = ++cargaEstilo;
      prepararEstilo(map); // ranuras y formas ■/▲, síncrono
      registrarIconosHidraulicos(map); // iconografía hidráulica (F24a), síncrona
      // URL de Martin del despliegue (/config.json, leída una vez por página).
      const { martinUrl } = await cargarConfigEjecucion();
      // Otro `style.load` llegó mientras se esperaba: ese se encarga.
      if (esta !== cargaEstilo || !capasListas(map) || map.getSource("nodos")) return;

      // Paso 0A de F27: teselas de la red elegida con su versión (ver urlTeselas)
      const redTeselas = redTeselasActual();
      // eslint-disable-next-line @typescript-eslint/no-explicit-any
      map.addSource("nodos", { ...nodosSourceSpec(martinUrl, redTeselas), promoteId: "id" } as any);
      // eslint-disable-next-line @typescript-eslint/no-explicit-any
      map.addSource("tuberias", { ...tuberiasSourceSpec(martinUrl, redTeselas), promoteId: "id" } as any);

      // Filtro de la red elegida desde el nacimiento de la capa
      const initialNetworkId = useMapStore.getState().selectedNetworkId;
      const initialNetworkFilter = initialNetworkId !== null
        ? ["==", ["to-number", ["get", "red_id"]], initialNetworkId]
        : null;

      // eslint-disable-next-line @typescript-eslint/no-explicit-any
      const addLayerWithFilter = (layerSpec: any, baseFilter?: any[]) => {
        let filterToApply = baseFilter || null;
        if (initialNetworkFilter) {
          filterToApply = filterToApply ? ["all", filterToApply, initialNetworkFilter] : initialNetworkFilter;
        }
        agregarCapa(map, filterToApply ? { ...layerSpec, filter: filterToApply } : layerSpec, "red");
      };

      // Orden dentro del grupo "red": tuberías, flujo, válvulas y bombas, halo, uniones, activos, etiquetas
      addLayerWithFilter(tuberiasCasingLayerSpec);
      addLayerWithFilter(tuberiasCoreLayerSpec);
      addLayerWithFilter(tuberiasCerradasLayerSpec, filtroDe(tuberiasCerradasLayerSpec));
      for (const capa of capasFlujo) addLayerWithFilter(capa, filtroDe(capa));
      addLayerWithFilter(flujoFlechasLayerSpec, filtroDe(flujoFlechasLayerSpec));
      for (const capa of capasValvulas) addLayerWithFilter(capa, filtroDe(capa));
      addLayerWithFilter(bombasFichaLayerSpec, filtroDe(bombasFichaLayerSpec));
      addLayerWithFilter(bombasIconoLayerSpec, filtroDe(bombasIconoLayerSpec));
      addLayerWithFilter(nodosHaloLayerSpec);
      addLayerWithFilter(nodosJunctionLayerSpec, [
        "==", ["downcase", ["coalesce", ["get", "tipo"], ["get", "type"], "junction"]], "junction"
      ]);
      addLayerWithFilter(nodosSymbolLayerSpec, [
        "!=", ["downcase", ["coalesce", ["get", "tipo"], ["get", "type"], "junction"]], "junction"
      ]);
      addLayerWithFilter(nodosIconLayerSpec, [
        "!=", ["downcase", ["coalesce", ["get", "tipo"], ["get", "type"], "junction"]], "junction"
      ]);
      addLayerWithFilter(etiquetasActivosLayerSpec, filtroDe(etiquetasActivosLayerSpec));
      addLayerWithFilter(etiquetasEnlacesLayerSpec, filtroDe(etiquetasEnlacesLayerSpec));
      addLayerWithFilter(etiquetasUnionesLayerSpec, filtroDe(etiquetasUnionesLayerSpec));

      // Restaurar estado de visibilidad actual
      const currentActiveLayers = useMapStore.getState().activeLayers;
      const toggleLayers = (layersList: string[], isVisible: boolean) => {
        layersList.forEach(id => {
          if (map.getLayer(id)) map.setLayoutProperty(id, "visibility", isVisible ? "visible" : "none");
        });
      };
      toggleLayers(CAPAS_NODOS, currentActiveLayers.includes("nodos"));
      toggleLayers(CAPAS_TUBERIAS, currentActiveLayers.includes("tuberias"));

      map.fire(EVENTO_RED_LISTA);
      setLayersLoaded(true);
    };

    map.on("style.load", () => {
      agregarRed().catch((err) => console.error("[AQUALITY] No se pudieron agregar las capas de la red:", err));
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
    if (!mapInstance || !capasListas(mapInstance)) return;

    const showNodos = activeLayers.includes("nodos");
    const showTuberias = activeLayers.includes("tuberias");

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

    toggleLayers(CAPAS_NODOS, showNodos);
    toggleLayers(CAPAS_TUBERIAS, showTuberias);
  }, [activeLayers, mapInstance]);

  // Paso 0A de F27: al cambiar de red o al reimportarla (versión nueva), las
  // fuentes piden otras URL; MapLibre descarta las teselas de la anterior.
  const versionTeselas = activeNetworkConfig?.teselasVersion ?? null;
  // F13: sin red elegida, las teselas son las de la organización del usuario
  const { data: usuario } = useUsuarioActual();
  const organizacionId = usuario?.organizacion_id ?? null;
  useEffect(() => {
    organizacionDelMapa = organizacionId;
  }, [organizacionId]);
  useEffect(() => {
    if (!mapInstance || !capasListas(mapInstance)) return;
    let cancelado = false;
    void cargarConfigEjecucion().then(({ martinUrl }) => {
      if (cancelado) return;
      const red = selectedNetworkId != null ? { id: selectedNetworkId, version: versionTeselas } : redTeselasActual();
      for (const capa of ["nodos", "tuberias"] as const) {
        const fuente = mapInstance.getSource(capa) as maplibregl.VectorTileSource | undefined;
        const url = urlTeselas(martinUrl, capa, red);
        if (fuente && fuente.tiles?.[0] !== url) fuente.setTiles([url]);
      }
    });
    return () => {
      cancelado = true;
    };
  }, [mapInstance, selectedNetworkId, versionTeselas, organizacionId]);

  // Manejar el filtrado por red (red_id)
  useEffect(() => {
    if (!mapInstance || !capasListas(mapInstance)) return;

    try {
      // eslint-disable-next-line @typescript-eslint/no-explicit-any
      const applyNetworkFilter = (layerId: string, baseFilter?: any[]) => {
        if (!mapInstance.getLayer(layerId)) return;
        
        if (selectedNetworkId === null) {
          // Restaurar filtro base si existe
          // eslint-disable-next-line @typescript-eslint/no-explicit-any
          mapInstance.setFilter(layerId, (baseFilter as any) || null);
        } else {
          // Combinar filtro base con el filtro de red asegurando casteo a número
          const networkFilter = ["==", ["to-number", ["get", "red_id"]], selectedNetworkId];
          if (baseFilter) {
            // eslint-disable-next-line @typescript-eslint/no-explicit-any
            mapInstance.setFilter(layerId, ["all", baseFilter, networkFilter] as any);
          } else {
            // eslint-disable-next-line @typescript-eslint/no-explicit-any
            mapInstance.setFilter(layerId, networkFilter as any);
          }
        }
      };

      // Actualizar filtros dinámicos (Simulación de anomalías/fugas)
      const activeLayer = mapInstance.getLayer("nodos-point");
      if (activeLayer) {
        const networkFilter = selectedNetworkId !== null ? ["==", ["get", "state"], "alert"] : null;
        // eslint-disable-next-line @typescript-eslint/no-explicit-any
        mapInstance.setFilter("nodos-point", networkFilter as any);
        
        // Aplicar estilo resaltado
        mapInstance.setPaintProperty(
          "nodos-point",
          "circle-color",
          selectedNetworkId !== null 
            // eslint-disable-next-line @typescript-eslint/no-explicit-any
            ? (["match", ["get", "state"], "alert", "#FF4D4D", "#8FB8DE"] as any)
            // eslint-disable-next-line @typescript-eslint/no-explicit-any
            : (["match", ["get", "type"], "Tank", "#A8AFB7", "Reservoir", "#8FB8DE", "Junction", "#8FB8DE", "#C6CBD1"] as any)
        );
      }

      // Aplicar a capas
      applyNetworkFilter("tuberias-casing-layer");
      applyNetworkFilter("tuberias-core-layer");
      // F24a: capas de la cartografía con su filtro propio
      for (const capa of [tuberiasCerradasLayerSpec, ...capasFlujo, flujoFlechasLayerSpec, ...capasValvulas,
        bombasFichaLayerSpec, bombasIconoLayerSpec, etiquetasActivosLayerSpec, etiquetasEnlacesLayerSpec,
        etiquetasUnionesLayerSpec]) {
        applyNetworkFilter(capa.id, filtroDe(capa));
      }
      applyNetworkFilter("nodos-halo-layer");
      applyNetworkFilter("nodos-junction-layer", [
        "==", ["downcase", ["coalesce", ["get", "tipo"], ["get", "type"], "junction"]], "junction"
      ]);
      applyNetworkFilter("nodos-symbol-layer", [
        "!=", ["downcase", ["coalesce", ["get", "tipo"], ["get", "type"], "junction"]], "junction"
      ]);
      applyNetworkFilter("nodos-icon-layer", [
        "!=", ["downcase", ["coalesce", ["get", "tipo"], ["get", "type"], "junction"]], "junction"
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
  const mapaBaseAplicado = useRef<string>("dark");
  useEffect(() => {
    if (!mapInstance || mapaBaseAplicado.current === baseMap) return;
    mapaBaseAplicado.current = baseMap;
    setLayersLoaded(false);
    mapInstance.setStyle(baseMap === "satellite" ? ESTILO_SATELITE : ESTILO_OSCURO_URL, {
      diff: false,
      transformStyle: transformarEstilo,
    });
  }, [baseMap, mapInstance]);

  return (
    <div className="w-full h-full relative">
      <div ref={mapContainerRef} className="w-full h-full" />
      <MapControls />
      <LeyendaMapa map={layersLoaded ? mapInstance : null} umbrales={umbrales} />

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
