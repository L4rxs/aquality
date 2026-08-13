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

      const criticalIds = activeAnomalias.filter(a => a.severidad === "critical").map(a => a.nodo_id);
      const warningIds = activeAnomalias.filter(a => a.severidad === "warning").map(a => a.nodo_id);

      // Expresión por defecto de MapLibre (Semáforo de Presión)
      const defaultColorExpression = [
        "step",
        ["coalesce", ["get", "presion_prom"], ["get", "presion_actual"], 25.0],
        "#EF4444", 10, "#F59E0B", 20, "#10B981"
      ];

      // Expresión dinámica que intercepta los IDs con anomalías para sobreescribir el color
      // eslint-disable-next-line @typescript-eslint/no-explicit-any
      let colorExpression: any;

      if (criticalIds.length === 0 && warningIds.length === 0) {
        colorExpression = defaultColorExpression;
      } else {
        colorExpression = ["match", ["coalesce", ["get", "id"], ["id"]]];
        
        if (criticalIds.length > 0) {
          colorExpression.push(criticalIds);
          colorExpression.push("#EF4444");
        }
        
        if (warningIds.length > 0) {
          colorExpression.push(warningIds);
          colorExpression.push("#F59E0B");
        }

        colorExpression.push(defaultColorExpression);
      }

      try {
        if (mapInstance.getLayer("nodos-junction-layer")) {
          mapInstance.setPaintProperty("nodos-junction-layer", "icon-color", colorExpression);
        }
        if (mapInstance.getLayer("nodos-symbol-layer")) {
          mapInstance.setPaintProperty("nodos-symbol-layer", "icon-color", colorExpression);
        }
      } catch (e) {
        console.warn("[BLUE360] Error inyectando color dinámico a los hexágonos:", e);
      }
    };

    updateAnomaliasLayer();

    // 2. Interacciones de Eventos (Hover y Clic en Hexágonos Anómalos)
    const handleMouseEnter = () => {
      mapInstance.getCanvas().style.cursor = "pointer";
    };

    const handleMouseLeave = () => {
      mapInstance.getCanvas().style.cursor = "";
    };

    // eslint-disable-next-line @typescript-eslint/no-explicit-any
    const handleClick = (e: any) => {
      if (!e.features || e.features.length === 0) return;
      const feature = e.features[0];
      const nodeId = feature.properties.id || feature.id;

      // Buscar si el nodo clickeado tiene una anomalía activa
      const props = activeAnomalias.find(a => a.nodo_id === nodeId);
      if (!props) return; // Si no es un nodo con alerta, no mostrar el popup especial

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
        .setLngLat(e.lngLat) // Usar coordenadas exactas del clic para el popup
        .setHTML(popupHtml)
        .addTo(mapInstance);
      
      const popupContent = activePopup.getElement()?.querySelector('.maplibregl-popup-content');
      if (popupContent) {
        (popupContent as HTMLElement).style.background = 'transparent';
        (popupContent as HTMLElement).style.padding = '0';
        (popupContent as HTMLElement).style.boxShadow = 'none';
      }
      const popupTip = activePopup.getElement()?.querySelector('.maplibregl-popup-tip');
      if (popupTip) {
        (popupTip as HTMLElement).style.display = 'none';
      }
    };

    // Suscribir eventos a las capas nativas
    const interactiveLayers = ["nodos-junction-layer", "nodos-symbol-layer"];
    
    mapInstance.on("styledata", updateAnomaliasLayer);
    mapInstance.on("idle", updateAnomaliasLayer);
    interactiveLayers.forEach(layer => {
      mapInstance.on("mouseenter", layer, handleMouseEnter);
      mapInstance.on("mouseleave", layer, handleMouseLeave);
      mapInstance.on("click", layer, handleClick);
    });

    return () => {
      if (activePopup) activePopup.remove();
      mapInstance.off("styledata", updateAnomaliasLayer);
      mapInstance.off("idle", updateAnomaliasLayer);
      interactiveLayers.forEach(layer => {
        mapInstance.off("mouseenter", layer, handleMouseEnter);
        mapInstance.off("mouseleave", layer, handleMouseLeave);
        mapInstance.off("click", layer, handleClick);
      });
    };
  }, [mapInstance, anomalias, simulationDate, simulationHour]);

  return null;
}
