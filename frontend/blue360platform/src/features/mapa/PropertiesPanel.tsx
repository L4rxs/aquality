"use client";

import React from "react";
import { useMapStore } from "@/store/mapStore";
import { useRouter } from "next/navigation";
import {
  Sheet,
  SheetContent,
  SheetHeader,
  SheetTitle,
} from "@/components/ui/sheet";
import { Button } from "@/components/ui/button";
import { Sliders, Scissors, MapPin, Activity, Calendar, Award } from "lucide-react";
import dynamic from "next/dynamic";

const NodeChartsCarousel = dynamic(() => import("./NodeChartsCarousel"), { ssr: false });

// Panel lateral derecho para visualizar atributos del elemento seleccionado (nodos/tuberías - R13)
export default function PropertiesPanel() {
  const { selectedElement, selectElement } = useMapStore();
  const router = useRouter();

  const isOpen = selectedElement !== null;

  // Cerrar el panel al conmutar el estado del Sheet
  const handleOpenChange = (open: boolean) => {
    if (!open) {
      selectElement(null);
    }
  };

  if (!selectedElement) return null;

  const { id, type, properties } = selectedElement;

  // Acciones rápidas de redirección con parámetros en la URL
  const handleCreateScenario = () => {
    console.log(`[BLUE360] Redirigiendo a escenarios con elemento preseleccionado: ${id}`);
    router.push(`/escenarios?elementId=${id}&type=${type}`);
  };

  const handleAnalyzeShutdown = () => {
    console.log(`[BLUE360] Redirigiendo a análisis de cierres con tubería preseleccionada: ${id}`);
    router.push(`/watermain?pipeId=${id}`);
  };

  return (
    <Sheet open={isOpen} onOpenChange={handleOpenChange}>
      <SheetContent 
        data-testid="properties-panel"
        className="w-full max-w-[420px] sm:max-w-[420px] bg-[#111827]/95 border-l border-white/10 text-[#F9FAFB] shadow-2xl backdrop-blur-md flex flex-col p-6 z-50 focus-visible:outline-none"
        style={{ height: "100vh" }}
      >
        {/* Cabecera del Panel */}
        <SheetHeader className="border-b border-white/5 pb-4 select-none">
          <div className="flex items-center gap-2 text-[#06B6D4] mb-1">
            {type === "nodo" ? <MapPin className="h-4.5 w-4.5" /> : <Activity className="h-4.5 w-4.5" />}
            <span className="text-[10px] font-bold uppercase tracking-wider">
              {type === "nodo" ? "Nodo de Red" : "Tubería de Distribución"}
            </span>
          </div>
          <SheetTitle className="text-lg font-bold text-[#F9FAFB] truncate">
            ID: {id}
          </SheetTitle>
        </SheetHeader>

        {/* Cuerpo del Atributos */}
        <div className="flex-1 overflow-y-auto py-4 select-text scrollbar-thin scrollbar-thumb-white/10">
          <div className="flex flex-col gap-4">
            <span className="text-[10px] font-bold text-[#9CA3AF] uppercase tracking-wider select-none">
              Propiedades Hidráulicas
            </span>

            {type === "nodo" ? (
              // Atributos de Nodo
              <div className="flex flex-col gap-4">
                <div className="grid grid-cols-1 gap-3.5 bg-[#0A0E1A]/40 p-4 rounded-xl border border-white/5 font-mono text-xs">
                  <div className="flex items-center justify-between">
                    <span className="text-[#9CA3AF]">Tipo Nodo:</span>
                    <span className="text-[#F9FAFB] font-bold">{properties.tipo ?? properties.type ?? "Junta"}</span>
                  </div>
                  <div className="flex items-center justify-between">
                    <span className="text-[#9CA3AF]">Elevación:</span>
                    <span className="text-[#F9FAFB] font-bold">{Number(properties.elevacion ?? 0).toFixed(2)} m</span>
                  </div>
                  <div className="flex items-center justify-between">
                    <span className="text-[#9CA3AF]">Demanda Base:</span>
                    <span className="text-[#F9FAFB] font-bold">{Number(properties.demanda_base ?? 0).toFixed(2)} L/s</span>
                  </div>
                  <div className="flex items-center justify-between border-t border-white/5 pt-2.5">
                    <span className="text-[#06B6D4] font-bold">Presión Actual:</span>
                    <span className="text-[#10B981] font-bold font-sans text-sm tabular-nums">
                      {Number(properties.presion_actual ?? 12.4).toFixed(2)} mca
                    </span>
                  </div>
                </div>
                
                {/* Carrusel de Gráficas para Nodos */}
                <NodeChartsCarousel nodeId={id} properties={properties} />
              </div>
            ) : (
              // Atributos de Tubería
              <div className="grid grid-cols-1 gap-3.5 bg-[#0A0E1A]/40 p-4 rounded-xl border border-white/5 font-mono text-xs">
                <div className="flex items-center justify-between">
                  <span className="text-[#9CA3AF]">Diámetro:</span>
                  <span className="text-[#F9FAFB] font-bold">{properties.diametro_mm ?? 100} mm</span>
                </div>
                <div className="flex items-center justify-between">
                  <span className="text-[#9CA3AF]">Longitud:</span>
                  <span className="text-[#F9FAFB] font-bold">{Number(properties.longitud_m ?? properties.length ?? 0).toFixed(1)} m</span>
                </div>
                <div className="flex items-center justify-between">
                  <span className="text-[#9CA3AF]">Material:</span>
                  <span className="text-[#F9FAFB] font-bold">{properties.material ?? "PVC"}</span>
                </div>
                <div className="flex items-center justify-between">
                  <span className="text-[#9CA3AF]">Año Inst.:</span>
                  <span className="text-[#F9FAFB] font-bold flex items-center gap-1">
                    <Calendar className="h-3 w-3 text-[#9CA3AF]" />
                    {properties.ano_instalacion ?? "2010"}
                  </span>
                </div>
                <div className="flex items-center justify-between">
                  <span className="text-[#9CA3AF]">Roturas Hist.:</span>
                  <span className="text-[#F9FAFB] font-bold flex items-center gap-1">
                    <Award className="h-3 w-3 text-[#9CA3AF]" />
                    {properties.roturas_historicas ?? "0"}
                  </span>
                </div>
                <div className="flex items-center justify-between border-t border-white/5 pt-2.5">
                  <span className="text-[#06B6D4] font-bold">Presión Prom.:</span>
                  <span className="text-[#10B981] font-bold font-sans text-sm tabular-nums">
                    {Number(properties.presion_prom ?? 18.2).toFixed(2)} mca
                  </span>
                </div>
              </div>
            )}

            {/* Acciones Rápidas (Movidas dentro del scroll) */}
            <div className="pt-2 flex flex-col gap-3.5 select-none">
              {/* Botón: Crear Escenario What-If */}
              <Button
                onClick={handleCreateScenario}
                className="w-full bg-[#1F2937] hover:bg-white/5 border border-white/10 hover:border-white/20 text-[#F9FAFB] flex items-center gap-2 text-xs font-semibold py-2"
              >
                <Sliders className="h-4 w-4 text-[#06B6D4]" />
                Crear Escenario What-If
              </Button>

              {/* Botón: Analizar Impacto (Solo disponible para Tuberías) */}
              {type === "tuberia" && (
                <Button
                  onClick={handleAnalyzeShutdown}
                  className="w-full bg-[#EF4444]/10 hover:bg-[#EF4444]/25 border border-[#EF4444]/20 hover:border-[#EF4444]/40 text-[#EF4444] flex items-center gap-2 text-xs font-semibold py-2"
                >
                  <Scissors className="h-4 w-4" />
                  Analizar Cierre (Shutdown)
                </Button>
              )}
            </div>
          </div>
        </div>
      </SheetContent>
    </Sheet>
  );
}
