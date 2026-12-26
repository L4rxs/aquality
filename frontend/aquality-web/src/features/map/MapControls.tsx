// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"use client";

import React, { useEffect, useRef, useState } from "react";
import type { GeoJSONSource, MapMouseEvent } from "maplibre-gl";
import { Plus, Minus, Maximize, Compass, Ruler, Layers, Download, Check } from "lucide-react";
import { toast } from "sonner";
import { useMapInstanceStore } from "@/store/mapInstanceStore";
import { useMapStore } from "@/store/mapStore";
import { useUIStore } from "@/store/uiStore";
import { MAP_COLORS } from "@/lib/maplibre/styles";
import { fmtNum, hoyColombia } from "@/lib/format";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { INSPECTOR_WIDTH } from "./PropertiesPanel";

const MEASURE_SOURCE = "medicion-src";
const MEASURE_LINE = "medicion-linea";
const MEASURE_POINTS = "medicion-puntos";

/** Distancia sobre el terreno entre dos puntos [lon, lat], en metros (haversine). */
function distanciaMetros(a: [number, number], b: [number, number]): number {
  const R = 6371008.8;
  const rad = (d: number) => (d * Math.PI) / 180;
  const dLat = rad(b[1] - a[1]);
  const dLon = rad(b[0] - a[0]);
  const h = Math.sin(dLat / 2) ** 2 + Math.cos(rad(a[1])) * Math.cos(rad(b[1])) * Math.sin(dLon / 2) ** 2;
  return 2 * R * Math.asin(Math.sqrt(h));
}

const btn =
  "grid h-11 w-11 place-items-center border-t border-line text-fg transition-colors first:border-t-0 hover:bg-surface-raised";
const btnActive = "bg-fg text-surface-base hover:bg-fg";

/**
 * Controles del mapa en un solo grupo: zoom, encuadre, orientación, vista 3D,
 * medición, capas y exportación. Se desplazan cuando el inspector está abierto.
 */
export default function MapControls() {
  const mapInstance = useMapInstanceStore((s) => s.mapInstance);
  const { activeNetworkConfig, baseMap, setBaseMap, activeLayers, toggleLayer, selectedElement } = useMapStore();
  const activeTool = useUIStore((s) => s.activeTool);
  const setActiveTool = useUIStore((s) => s.setActiveTool);

  const [is3D, setIs3D] = useState(false);
  const [distancia, setDistancia] = useState<number | null>(null);
  const [nPuntos, setNPuntos] = useState(0);
  const puntos = useRef<[number, number][]>([]);

  const midiendo = activeTool === "measure";

  // Reflejar la inclinación real del mapa en el botón 3D
  useEffect(() => {
    if (!mapInstance) return;
    const onPitch = () => setIs3D(mapInstance.getPitch() > 10);
    mapInstance.on("pitch", onPitch);
    return () => {
      mapInstance.off("pitch", onPitch);
    };
  }, [mapInstance]);

  // Herramienta de medición: dos clics definen un tramo y se muestra su longitud
  useEffect(() => {
    if (!mapInstance || !midiendo) return;

    const dibujar = () => {
      const pts = puntos.current;
      const data = {
        type: "FeatureCollection" as const,
        features: [
          ...pts.map((p) => ({ type: "Feature" as const, properties: {}, geometry: { type: "Point" as const, coordinates: p } })),
          ...(pts.length === 2
            ? [{ type: "Feature" as const, properties: {}, geometry: { type: "LineString" as const, coordinates: pts } }]
            : []),
        ],
      };
      const source = mapInstance.getSource(MEASURE_SOURCE) as GeoJSONSource | undefined;
      if (source) {
        source.setData(data);
        return;
      }
      mapInstance.addSource(MEASURE_SOURCE, { type: "geojson", data });
      mapInstance.addLayer({
        id: MEASURE_LINE,
        type: "line",
        source: MEASURE_SOURCE,
        filter: ["==", ["geometry-type"], "LineString"],
        paint: { "line-color": MAP_COLORS.focus, "line-width": 2, "line-dasharray": [2, 1.5] },
      });
      mapInstance.addLayer({
        id: MEASURE_POINTS,
        type: "circle",
        source: MEASURE_SOURCE,
        filter: ["==", ["geometry-type"], "Point"],
        paint: {
          "circle-radius": 5,
          "circle-color": MAP_COLORS.base,
          "circle-stroke-color": MAP_COLORS.focus,
          "circle-stroke-width": 2,
        },
      });
    };

    const onClick = (e: MapMouseEvent) => {
      const p: [number, number] = [e.lngLat.lng, e.lngLat.lat];
      // Con un tramo ya medido, el siguiente clic empieza uno nuevo
      puntos.current = puntos.current.length >= 2 ? [p] : [...puntos.current, p];
      setNPuntos(puntos.current.length);
      setDistancia(puntos.current.length === 2 ? distanciaMetros(puntos.current[0], puntos.current[1]) : null);
      dibujar();
    };

    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") setActiveTool("select");
    };

    const canvas = mapInstance.getCanvas();
    canvas.style.cursor = "crosshair";
    mapInstance.on("click", onClick);
    window.addEventListener("keydown", onKey);

    return () => {
      mapInstance.off("click", onClick);
      window.removeEventListener("keydown", onKey);
      canvas.style.cursor = "";
      puntos.current = [];
      try {
        if (mapInstance.getLayer(MEASURE_LINE)) mapInstance.removeLayer(MEASURE_LINE);
        if (mapInstance.getLayer(MEASURE_POINTS)) mapInstance.removeLayer(MEASURE_POINTS);
        if (mapInstance.getSource(MEASURE_SOURCE)) mapInstance.removeSource(MEASURE_SOURCE);
      } catch {
        // El estilo puede estar cambiando; las capas de medición ya no existen
      }
    };
  }, [mapInstance, midiendo, setActiveTool]);

  const encuadrar = () => {
    if (!mapInstance) return;
    mapInstance.flyTo({
      center: activeNetworkConfig?.center ?? [-75.7924, 8.8842],
      zoom: activeNetworkConfig?.zoom ?? 13,
      pitch: 0,
      bearing: 0,
      duration: 1200,
    });
  };

  // Al entrar o salir de la medición se descarta el tramo anterior
  const alternarMedicion = () => {
    setDistancia(null);
    setNPuntos(0);
    setActiveTool(midiendo ? "select" : "measure");
  };

  const alNorte = () => mapInstance?.easeTo({ bearing: 0, pitch: 0, duration: 600 });

  const alternar3D = () => {
    if (!mapInstance) return;
    mapInstance.easeTo({ pitch: mapInstance.getPitch() > 10 ? 0 : 60, duration: 600 });
  };

  const exportar = () => {
    if (!mapInstance) {
      toast.error("El mapa aún no terminó de cargar. Inténtalo en unos segundos.");
      return;
    }
    try {
      const link = document.createElement("a");
      link.href = mapInstance.getCanvas().toDataURL("image/png");
      link.download = `aquality-mapa-${hoyColombia()}.png`;
      document.body.appendChild(link);
      link.click();
      document.body.removeChild(link);
      toast.success("Imagen del mapa descargada.");
    } catch (err) {
      console.error("[AQUALITY] Error exportando el mapa:", err);
      toast.error("No se pudo exportar el mapa. Vuelve a intentarlo.");
    }
  };

  const right = (selectedElement ? INSPECTOR_WIDTH : 0) + 16;

  return (
    <>
      <div
        role="group"
        aria-label="Controles del mapa"
        className="absolute top-[72px] z-40 flex flex-col overflow-hidden rounded-md border border-line bg-surface-card transition-[right] duration-300 select-none"
        style={{ right }}
      >
        <button type="button" onClick={() => mapInstance?.zoomIn({ duration: 300 })} aria-label="Acercar" title="Acercar" className={btn}>
          <Plus className="h-[18px] w-[18px]" aria-hidden />
        </button>
        <button type="button" onClick={() => mapInstance?.zoomOut({ duration: 300 })} aria-label="Alejar" title="Alejar" className={btn}>
          <Minus className="h-[18px] w-[18px]" aria-hidden />
        </button>
        <button type="button" onClick={encuadrar} aria-label="Encuadrar la red" title="Encuadrar la red" className={btn}>
          <Maximize className="h-[18px] w-[18px]" aria-hidden />
        </button>
        <button type="button" onClick={alNorte} aria-label="Orientar al norte" title="Orientar al norte" className={btn}>
          <Compass className="h-[18px] w-[18px]" aria-hidden />
        </button>
        <button
          type="button"
          onClick={alternar3D}
          aria-pressed={is3D}
          aria-label="Vista 3D"
          title={is3D ? "Volver a la vista en planta" : "Vista 3D"}
          className={`${btn} text-[13px] font-bold ${is3D ? btnActive : ""}`}
        >
          3D
        </button>
        <button
          type="button"
          onClick={alternarMedicion}
          aria-pressed={midiendo}
          aria-label="Medir distancia"
          title={midiendo ? "Salir de la medición" : "Medir distancia"}
          className={`${btn} ${midiendo ? btnActive : ""}`}
        >
          <Ruler className="h-[18px] w-[18px]" aria-hidden />
        </button>

        <DropdownMenu>
          <DropdownMenuTrigger aria-label="Capas y mapa base" title="Capas y mapa base" className={`${btn} cursor-pointer`}>
            <Layers className="h-[18px] w-[18px]" aria-hidden />
          </DropdownMenuTrigger>
          <DropdownMenuContent side="left" align="start" className="w-52 border border-line bg-surface-raised text-sm text-fg">
            <div className="px-2 py-1.5 text-fg-muted">Capas</div>
            <DropdownMenuItem onClick={() => toggleLayer("tuberias")} className="flex cursor-pointer items-center justify-between px-2 py-2">
              <span>Tuberías</span>
              {activeLayers.includes("tuberias") && <Check className="h-4 w-4" aria-hidden />}
            </DropdownMenuItem>
            <DropdownMenuItem onClick={() => toggleLayer("nodos")} className="flex cursor-pointer items-center justify-between px-2 py-2">
              <span>Nodos y activos</span>
              {activeLayers.includes("nodos") && <Check className="h-4 w-4" aria-hidden />}
            </DropdownMenuItem>
            <DropdownMenuItem onClick={() => toggleLayer("sectores")} className="flex cursor-pointer items-center justify-between px-2 py-2">
              <span>Sectores</span>
              {activeLayers.includes("sectores") && <Check className="h-4 w-4" aria-hidden />}
            </DropdownMenuItem>
            <DropdownMenuItem onClick={() => toggleLayer("confianza")} className="flex cursor-pointer items-center justify-between px-2 py-2">
              <span>Confianza del modelo</span>
              {activeLayers.includes("confianza") && <Check className="h-4 w-4" aria-hidden />}
            </DropdownMenuItem>
            <DropdownMenuSeparator className="bg-line" />
            <div className="px-2 py-1.5 text-fg-muted">Mapa base</div>
            <DropdownMenuItem onClick={() => setBaseMap("dark")} className="flex cursor-pointer items-center justify-between px-2 py-2">
              <span>Plano oscuro</span>
              {baseMap === "dark" && <Check className="h-4 w-4" aria-hidden />}
            </DropdownMenuItem>
            <DropdownMenuItem onClick={() => setBaseMap("satellite")} className="flex cursor-pointer items-center justify-between px-2 py-2">
              <span>Satélite</span>
              {baseMap === "satellite" && <Check className="h-4 w-4" aria-hidden />}
            </DropdownMenuItem>
          </DropdownMenuContent>
        </DropdownMenu>

        <button type="button" onClick={exportar} aria-label="Exportar imagen del mapa" title="Exportar imagen del mapa" className={btn}>
          <Download className="h-[18px] w-[18px]" aria-hidden />
        </button>
      </div>

      {midiendo && (
        <div
          role="status"
          className="absolute top-[72px] left-1/2 z-40 -translate-x-1/2 rounded-md border border-line bg-surface-card px-4 py-2.5 text-[15px] text-fg select-none"
        >
          {distancia !== null ? (
            <>
              <span className="metric-value font-bold">
                {distancia >= 1000 ? `${fmtNum(distancia / 1000, 2)} km` : `${fmtNum(distancia, 0)} m`}
              </span>
              <span className="text-fg-muted"> · haz clic para medir otro tramo · Esc para salir</span>
            </>
          ) : (
            <span className="text-fg-muted">
              {nPuntos === 1 ? "Haz clic en el segundo punto" : "Haz clic en el primer punto"} · Esc para salir
            </span>
          )}
        </div>
      )}
    </>
  );
}
