import { useEffect } from "react";
import maplibregl from "maplibre-gl";
import { Anomalia } from "@/hooks/useAnomalias";
import { useScenarioStore } from "@/store/scenarioStore";

export function useAnomaliesLayer(
  mapInstance: maplibregl.Map | null,
  anomalias: Anomalia[] | undefined
) {
  const { simulationDate, simulationHour } = useScenarioStore();

  useEffect(() => {
    if (!mapInstance || !anomalias) return;

    // 1. Filtrar anomalías usando la Máquina del Tiempo
    // Calculamos el timestamp actual de simulación
    const simTime = new Date(`${simulationDate}T00:00:00`);
    simTime.setMinutes(simTime.getMinutes() + simulationHour);

    const activeAnomalias = anomalias.filter((a) => {
      const createdAt = new Date(a.creada_en);
      return createdAt <= simTime;
    });

    let activePopup: maplibregl.Popup | null = null;

    const updateAnomaliasLayer = () => {
      if (!mapInstance.isStyleLoaded()) return;

      const sourceId = "anomalias-source";
      const geojson = {
        type: "FeatureCollection",
        features: activeAnomalias.map((a) => ({
          type: "Feature",
          geometry: { type: "Point", coordinates: [a.lon, a.lat] },
          properties: { ...a },
        })),
      };

      if (mapInstance.getSource(sourceId)) {
        (mapInstance.getSource(sourceId) as maplibregl.GeoJSONSource).setData(geojson as any);
      } else {
        mapInstance.addSource(sourceId, { type: "geojson", data: geojson as any });

        // Halo (Efecto de resplandor para alertar al operador)
        mapInstance.addLayer({
          id: "anomalias-halo",
          type: "circle",
          source: sourceId,
          paint: {
            "circle-radius": ["match", ["get", "severidad"], "critical", 25, "warning", 18, 12],
            "circle-color": ["match", ["get", "severidad"], "critical", "#EF4444", "warning", "#F59E0B", "#3B82F6"],
            "circle-opacity": 0.4,
            "circle-blur": 0.8,
          },
        });

        // Núcleo sólido interactiv
        mapInstance.addLayer({
          id: "anomalias-core",
          type: "circle",
          source: sourceId,
          paint: {
            "circle-radius": ["match", ["get", "severidad"], "critical", 6, "warning", 5, 4],
            "circle-color": ["match", ["get", "severidad"], "critical", "#EF4444", "warning", "#F59E0B", "#3B82F6"],
            "circle-stroke-width": 2,
            "circle-stroke-color": "#FFFFFF",
          },
        });
      }
    };

    updateAnomaliasLayer();

    // 2. Interacciones de Eventos (Hover y Clic)
    const handleMouseEnter = () => {
      mapInstance.getCanvas().style.cursor = "pointer";
    };

    const handleMouseLeave = () => {
      mapInstance.getCanvas().style.cursor = "";
    };

    const handleClick = (e: any) => {
      if (!e.features || e.features.length === 0) return;
      const feature = e.features[0];
      const props = feature.properties as Anomalia;

      if (activePopup) {
        activePopup.remove();
      }

      // Diseño HTML Premium estilo Glassmorphism Dark
      const severityColor = props.severidad === "critical" ? "text-red-400" : props.severidad === "warning" ? "text-amber-400" : "text-blue-400";
      
      const popupHtml = `
        <div class="bg-[#111827]/95 border border-white/10 rounded-lg p-3 text-[#F9FAFB] shadow-2xl backdrop-blur-md min-w-[220px] select-none font-sans">
          <div class="flex items-center justify-between mb-2 pb-2 border-b border-white/10">
            <span class="font-bold text-xs uppercase ${severityColor} tracking-widest">${props.severidad}</span>
            <span class="font-mono text-[10px] text-white/50">${props.nodo_id}</span>
          </div>
          <p class="text-xs text-[#D1D5DB] leading-relaxed mb-2">
            ${props.descripcion}
          </p>
          <div class="flex items-center gap-1.5 text-[10px]">
             <span class="text-white/40">Score:</span>
             <span class="font-mono text-cyan-400 font-bold">${props.discord_score.toFixed(1)}</span>
          </div>
        </div>
      `;

      activePopup = new maplibregl.Popup({
        closeButton: false,
        closeOnClick: true,
        offset: 12,
        maxWidth: "300px"
      })
        .setLngLat(feature.geometry.coordinates)
        .setHTML(popupHtml)
        .addTo(mapInstance);
      
      // Inject global CSS for popup to remove default white background from MapLibre
      const popupContent = activePopup.getElement()?.querySelector('.maplibregl-popup-content');
      if (popupContent) {
        (popupContent as HTMLElement).style.background = 'transparent';
        (popupContent as HTMLElement).style.padding = '0';
        (popupContent as HTMLElement).style.boxShadow = 'none';
      }
      const popupTip = activePopup.getElement()?.querySelector('.maplibregl-popup-tip');
      if (popupTip) {
        (popupTip as HTMLElement).style.display = 'none'; // Escondemos el triángulo por defecto para un look más limpio
      }
    };

    // Suscribir eventos
    mapInstance.on("styledata", updateAnomaliasLayer);
    mapInstance.on("mouseenter", "anomalias-core", handleMouseEnter);
    mapInstance.on("mouseleave", "anomalias-core", handleMouseLeave);
    mapInstance.on("click", "anomalias-core", handleClick);

    return () => {
      if (activePopup) activePopup.remove();
      mapInstance.off("styledata", updateAnomaliasLayer);
      mapInstance.off("mouseenter", "anomalias-core", handleMouseEnter);
      mapInstance.off("mouseleave", "anomalias-core", handleMouseLeave);
      mapInstance.off("click", "anomalias-core", handleClick);
    };
  }, [mapInstance, anomalias, simulationDate, simulationHour]);

  return null;
}
