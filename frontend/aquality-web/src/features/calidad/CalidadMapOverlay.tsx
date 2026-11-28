// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"use client";

// eslint-disable-next-line @typescript-eslint/no-unused-vars
import React, { useEffect } from "react";
import { useMapInstanceStore } from "@/store/mapInstanceStore";
import { useUIStore } from "@/store/uiStore";
import { useMapStore } from "@/store/mapStore";
import { useCalidadAgua } from "@/hooks/useCalidadAgua";
import { useCodigoMunicipio } from "@/hooks/useRedes";
import maplibregl from "maplibre-gl";
import { toast } from "sonner";

// Componente lógico de integración de capas MapLibre para Calidad del Agua (R6, R13, R23)
export default function CalidadMapOverlay() {
  const { mapInstance } = useMapInstanceStore();
  const { activeMunicipioId } = useUIStore();
  const { selectElement } = useMapStore();
  const municipioCodigo = useCodigoMunicipio(activeMunicipioId);
  const { data: calidad } = useCalidadAgua(municipioCodigo);

  useEffect(() => {
    if (!mapInstance || !mapInstance.style || !calidad || !calidad.datos) {
      // eslint-disable-next-line react-hooks/immutability
      cleanupLayers();
      return;
    }


    // ─── 1. Estructurar el GeoJSON de calidad cruzado con coordenadas ───
    const features = calidad.datos
      .map((item) => {
        // Coordenadas reales del nodo; sin geometría no se dibuja
        if (item.lat == null || item.lon == null) return null;
        const coords = { lat: item.lat, lon: item.lon };

        // Definir color y aura de neón según el nivel de cloro residual
        let statusColor = "#A8AFB7"; // Verde (Cumple)
        let glowColor = "rgba(16, 185, 129, 0.4)";
        let desc = "Cloro apto para consumo";

        if (item.alerta === "cloro_bajo") {
          statusColor = "#FF4D4D"; // Rojo (Alerta)
          glowColor = "rgba(239, 68, 68, 0.5)";
          desc = "Alerta: Concentración insuficiente (< 0.2 mg/L)";
        } else if (item.alerta === "cloro_alto") {
          statusColor = "#C6CBD1"; // Púrpura (Cloro alto)
          glowColor = "rgba(192, 132, 252, 0.5)";
          desc = "Advertencia: Concentración elevada (> 2.0 mg/L)";
        } else if (item.alerta === "edad_alta") {
          statusColor = "#F2B233"; // Ámbar (Estancamiento)
          glowColor = "rgba(245, 158, 11, 0.5)";
          desc = "Advertencia: Agua estancada (> 72 horas)";
        }

        return {
          type: "Feature" as const,
          properties: {
            id: item.nodo,
            cloro: item.cloro_mg,
            edad: item.edad_h,
            cumple: item.cumple ? 1 : 0,
            alerta: item.alerta || "ninguna",
            statusColor,
            glowColor,
            desc,
          },
          geometry: {
            type: "Point" as const,
            coordinates: [coords.lon, coords.lat],
          },
        };
      })
      // eslint-disable-next-line @typescript-eslint/no-explicit-any
      .filter(Boolean) as any[];

    const geojson = {
      type: "FeatureCollection" as const,
      features,
    };

    const updateCalidadLayers = () => {
      if (!mapInstance.isStyleLoaded()) return;
      try {
        // ─── 2. Cargar/Actualizar la fuente GeoJSON en MapLibre ───
        if (!mapInstance.getSource("calidad-source")) {
        mapInstance.addSource("calidad-source", {
          type: "geojson",
          data: geojson,
        });
      } else {
        const source = mapInstance.getSource("calidad-source") as maplibregl.GeoJSONSource;
        if (source) source.setData(geojson);
      }

      // ─── 3. Crear Capa: Resplandor Aura Neón (Glow) ───
      if (!mapInstance.getLayer("calidad-nodos-glow")) {
        mapInstance.addLayer({
          id: "calidad-nodos-glow",
          type: "circle",
          source: "calidad-source",
          paint: {
            // Radio amplio que difumina la luz
            "circle-radius": [
              "interpolate",
              ["linear"],
              ["zoom"],
              12, 14,
              16, 28
            ],
            "circle-color": ["get", "statusColor"],
            "circle-opacity": 0.4,
            "circle-blur": 0.85, // Efecto resplandor
          },
        });
      }

      // ─── 4. Crear Capa: Círculo Físico Central (HD Core) ───
      if (!mapInstance.getLayer("calidad-nodos-circle")) {
        mapInstance.addLayer({
          id: "calidad-nodos-circle",
          type: "circle",
          source: "calidad-source",
          paint: {
            "circle-radius": [
              "interpolate",
              ["linear"],
              ["zoom"],
              12, 5,
              16, 9
            ],
            "circle-color": ["get", "statusColor"],
            "circle-stroke-width": 2,
            "circle-stroke-color": "#FFFFFF",
          },
        });
      }

      } catch (err) {
        console.error("[AQUALITY] Fallo inyectando overlays de calidad en el mapa:", err);
      }
    };
    // ─── 5. Eventos de Ratón e Inspección lateral (R13, R23) ───
    const onMouseMove = () => {
      mapInstance.getCanvas().style.cursor = "pointer";
    };

    const onMouseLeave = () => {
      mapInstance.getCanvas().style.cursor = "";
    };

    // eslint-disable-next-line @typescript-eslint/no-explicit-any
    const onClick = (e: any) => {
      if (e.features && e.features.length > 0) {
        const props = e.features[0].properties;
        
        toast.info(`Nodo ${props.id} seleccionado`, {
          description: `Cloro: ${props.cloro} mg/L | Edad: ${props.edad} horas.`,
        });

        // Abrir PropertiesPanel
        selectElement({
          id: props.id,
          type: "nodo",
          properties: {
            id: props.id,
            tipo: "Junction (Punto de Consumo)",
            elevacion: 12.5,
            demanda_base: 1.2,
            presion_actual: "Operando",
            cloro_residual: `${props.cloro} mg/L`,
            edad_agua: `${props.edad} horas`,
            cumple_norma: props.cumple === 1 ? "Cumple Norma Potabilidad" : "Fuera de Límites",
          },
        });
      }
    };

    updateCalidadLayers();
    mapInstance.on("styledata", updateCalidadLayers);

    // Registrar listeners en la capa central
    mapInstance.on("mousemove", "calidad-nodos-circle", onMouseMove);
    mapInstance.on("mouseleave", "calidad-nodos-circle", onMouseLeave);
    mapInstance.on("click", "calidad-nodos-circle", onClick);

    // Limpiador al desmontar
    return () => {
      if (mapInstance) {
        mapInstance.off("styledata", updateCalidadLayers);
        mapInstance.off("mousemove", "calidad-nodos-circle", onMouseMove);
        mapInstance.off("mouseleave", "calidad-nodos-circle", onMouseLeave);
        mapInstance.off("click", "calidad-nodos-circle", onClick);
      }
      cleanupLayers();
    };
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [mapInstance, calidad]);

  // Limpieza segura de capas
  function cleanupLayers() {
    if (!mapInstance || !mapInstance.style) return;

    try {
      if (mapInstance.getLayer("calidad-nodos-circle")) {
        mapInstance.removeLayer("calidad-nodos-circle");
      }
      if (mapInstance.getLayer("calidad-nodos-glow")) {
        mapInstance.removeLayer("calidad-nodos-glow");
      }
      if (mapInstance.getSource("calidad-source")) {
        mapInstance.removeSource("calidad-source");
      }
      console.log("[AQUALITY] Capas de calidad de agua removidas.");
    } catch (e) {
      console.warn("[AQUALITY] Error limpiando capas de calidad:", e);
    }
  }

  return null;
}
