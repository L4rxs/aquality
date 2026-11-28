// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"use client";

// eslint-disable-next-line @typescript-eslint/no-unused-vars
import React, { useEffect } from "react";
import { useMapInstanceStore } from "@/store/mapInstanceStore";
import { useUIStore } from "@/store/uiStore";
import { useBalanceHidrico } from "@/hooks/useBalanceHidrico";
import { useCodigoMunicipio } from "@/hooks/useRedes";
import maplibregl from "maplibre-gl";
import { toast } from "sonner";

// Componente lógico de integración de capas MapLibre para Sectores (R6, R13, R23)
export default function BalanceMapOverlay() {
  const { mapInstance } = useMapInstanceStore();
  const { activeMunicipioId } = useUIStore();
  const municipioCodigo = useCodigoMunicipio(activeMunicipioId);
  const { data: balance } = useBalanceHidrico(municipioCodigo);

  useEffect(() => {
    // Sin sectores reales (el backend no sectoriza) no se dibujan polígonos
    if (!mapInstance || !mapInstance.style || !balance || balance.sectores.length === 0) {
      // eslint-disable-next-line react-hooks/immutability
      cleanupLayers();
      return;
    }


    // ─── 1. Definir los 4 polígonos correspondientes a los sectores en Cereté ───
    const geojson = {
      type: "FeatureCollection" as const,
      features: [
        {
          type: "Feature",
          properties: {
            id: "SEC-CENTRO",
            nombre: "Centro",
            ianc: 15.20,
            color: "rgba(16, 185, 129, 0.15)", // Verde traslúcido
            borderColor: "#A8AFB7",
          },
          geometry: {
            type: "Polygon",
            coordinates: [[
              [-75.8050, 8.8800],
              [-75.7870, 8.8800],
              [-75.7870, 8.8890],
              [-75.8050, 8.8890],
              [-75.8050, 8.8800]
            ]]
          }
        },
        {
          type: "Feature",
          properties: {
            id: "SEC-NORTE",
            nombre: "Norte",
            ianc: 42.30,
            color: "rgba(239, 68, 68, 0.22)", // Rojo traslúcido (Alerta)
            borderColor: "#FF4D4D",
          },
          geometry: {
            type: "Polygon",
            coordinates: [[
              [-75.8150, 8.8890],
              [-75.7600, 8.8890],
              [-75.7600, 8.9100],
              [-75.8150, 8.9100],
              [-75.8150, 8.8890]
            ]]
          }
        },
        {
          type: "Feature",
          properties: {
            id: "SEC-SUR",
            nombre: "Sur",
            ianc: 7.80,
            color: "rgba(16, 185, 129, 0.15)", // Verde traslúcido
            borderColor: "#A8AFB7",
          },
          geometry: {
            type: "Polygon",
            coordinates: [[
              [-75.8150, 8.8600],
              [-75.7600, 8.8600],
              [-75.7600, 8.8800],
              [-75.8150, 8.8800],
              [-75.8150, 8.8600]
            ]]
          }
        },
        {
          type: "Feature",
          properties: {
            id: "SEC-ORIENTE",
            nombre: "Oriente",
            ianc: 26.50,
            color: "rgba(245, 158, 11, 0.15)", // Ámbar traslúcido (Advertencia)
            borderColor: "#F2B233",
          },
          geometry: {
            type: "Polygon",
            coordinates: [[
              [-75.7870, 8.8800],
              [-75.7600, 8.8800],
              [-75.7600, 8.8890],
              [-75.7870, 8.8890],
              [-75.7870, 8.8800]
            ]]
          }
        }
      ]
    };

    try {
      // ─── 2. Cargar/Actualizar la fuente GeoJSON de sectores ───
      if (!mapInstance.getSource("balance-sectores")) {
        mapInstance.addSource("balance-sectores", {
          type: "geojson",
          // eslint-disable-next-line @typescript-eslint/no-explicit-any
          data: geojson as any,
        });
      } else {
        const source = mapInstance.getSource("balance-sectores") as maplibregl.GeoJSONSource;
        // eslint-disable-next-line @typescript-eslint/no-explicit-any
        if (source) source.setData(geojson as any);
      }

      // ─── 3. Capa de relleno (Fill) para los sectores ───
      if (!mapInstance.getLayer("balance-sectores-fill")) {
        mapInstance.addLayer({
          id: "balance-sectores-fill",
          type: "fill",
          source: "balance-sectores",
          paint: {
            "fill-color": ["get", "color"],
            "fill-opacity": [
              "case",
              ["boolean", ["feature-state", "hover"], false],
              0.5, // Resaltar a 50% en hover
              0.9  // Opacidad base (ya atenuada en el color rgba)
            ],
          },
        });
      }

      // ─── 4. Capa de borde punteado para delimitación de zonas sectoriales ───
      if (!mapInstance.getLayer("balance-sectores-line")) {
        mapInstance.addLayer({
          id: "balance-sectores-line",
          type: "line",
          source: "balance-sectores",
          paint: {
            "line-color": ["get", "borderColor"],
            "line-width": 2.0,
            "line-dasharray": [2, 2], // Línea punteada profesional
          },
        });
      }

      // ─── 5. Handlers de Eventos de Interacción (Hover/Click) ───
      let hoveredSectorId: string | null = null;

      // eslint-disable-next-line @typescript-eslint/no-explicit-any
      const onMouseMove = (e: any) => {
        if (e.features && e.features.length > 0) {
          mapInstance.getCanvas().style.cursor = "pointer";
          const currentId = e.features[0].properties.id;

          if (hoveredSectorId !== currentId) {
            if (hoveredSectorId) {
              mapInstance.setFeatureState(
                { source: "balance-sectores", id: hoveredSectorId },
                { hover: false }
              );
            }
            hoveredSectorId = currentId;
            mapInstance.setFeatureState(
              { source: "balance-sectores", id: currentId },
              { hover: true }
            );
          }
        }
      };

      const onMouseLeave = () => {
        mapInstance.getCanvas().style.cursor = "";
        if (hoveredSectorId) {
          mapInstance.setFeatureState(
            { source: "balance-sectores", id: hoveredSectorId },
            { hover: false }
          );
          hoveredSectorId = null;
        }
      };

      // eslint-disable-next-line @typescript-eslint/no-explicit-any
      const onClick = (e: any) => {
        if (e.features && e.features.length > 0) {
          const props = e.features[0].properties;
          toast.success(`Sector ${props.nombre} seleccionado. IANC actual: ${props.ianc}%.`, {
            description: props.ianc > 30 
              ? "Excede el límite regulatorio SSPD (30%). Requiere intervención en red."
              : "Operando dentro del rango normativo admisible.",
          });
        }
      };

      // Registrar listeners
      mapInstance.on("mousemove", "balance-sectores-fill", onMouseMove);
      mapInstance.on("mouseleave", "balance-sectores-fill", onMouseLeave);
      mapInstance.on("click", "balance-sectores-fill", onClick);

      // Guardar limpiador
      return () => {
        if (mapInstance && mapInstance.style) {
          mapInstance.off("mousemove", "balance-sectores-fill", onMouseMove);
          mapInstance.off("mouseleave", "balance-sectores-fill", onMouseLeave);
          mapInstance.off("click", "balance-sectores-fill", onClick);
        }
        cleanupLayers();
      };

    } catch (err) {
      console.error("[AQUALITY] Fallo inyectando capas de balance hidráulico:", err);
    }
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [mapInstance, balance]);

  // Función defensiva de limpieza para desmontar capas de MapLibre (R6)
  function cleanupLayers() {
    if (!mapInstance || !mapInstance.style) return;

    try {
      if (mapInstance.getLayer("balance-sectores-fill")) {
        mapInstance.removeLayer("balance-sectores-fill");
      }
      if (mapInstance.getLayer("balance-sectores-line")) {
        mapInstance.removeLayer("balance-sectores-line");
      }
      if (mapInstance.getSource("balance-sectores")) {
        mapInstance.removeSource("balance-sectores");
      }
      console.log("[AQUALITY] Capas poligonales de sectores removidas.");
    } catch (e) {
      console.warn("[AQUALITY] Error limpiando capas de balance hídrico:", e);
    }
  }

  return null; // Componente lógico, no renderiza DOM
}
