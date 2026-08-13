"use client";

import React, { useState } from "react";
import { useMapStore } from "@/store/mapStore";
import { useMapInstanceStore } from "@/store/mapInstanceStore";
import { MousePointer2, Ruler, Layers, Download, Check, Map } from "lucide-react";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { toast } from "sonner";
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip";
import MapLegend from "./MapLegend";

// Barra de herramientas flotante sobre el mapa (Select, Measure, Layers, Export - R13)
export default function MapToolbar() {
  const { activeLayers, toggleLayer, selectedNetworkId, setNetworkId } = useMapStore();
  const { mapInstance } = useMapInstanceStore();
  
  const [activeTool, setActiveTool] = useState<"select" | "measure">("select");

  // Activar la herramienta de Selección o Medición
  const handleToolChange = (tool: "select" | "measure") => {
    setActiveTool(tool);
    if (tool === "measure") {
      toast.info("Modo Medición Activo: Haz clic en dos puntos del mapa para calcular la distancia.");
      console.log("[BLUE360] Modo de medición geométrica iniciado.");
    } else {
      toast.info("Modo Selección Activo: Haz clic en nodos o tuberías para inspeccionar sus atributos.");
      console.log("[BLUE360] Modo de inspección de red activo.");
    }
  };

  // Exportar vista del lienzo del mapa (Canvas) a imagen PNG
  const handleExportMap = () => {
    if (!mapInstance) {
      toast.error("No se pudo exportar: El mapa no se ha cargado completamente.");
      return;
    }

    try {
      console.log("[BLUE360] Preparando captura del lienzo del mapa...");
      const canvas = mapInstance.getCanvas();
      const imgUrl = canvas.toDataURL("image/png");
      
      // Crear un elemento a para descargar de forma automática
      const link = document.createElement("a");
      link.href = imgUrl;
      link.download = `blue360-gemelo-digital-${new Date().toISOString().split('T')[0]}.png`;
      document.body.appendChild(link);
      link.click();
      document.body.removeChild(link);
      
      toast.success("Mapa exportado y descargado exitosamente como imagen PNG.");
    } catch (err) {
      console.error("[BLUE360] Error exportando canvas del mapa:", err);
      toast.error("Error al exportar el mapa. Verifica la configuración de dibujo.");
    }
  };

  const baseBtnClass = "p-1.5 rounded-md transition-colors border border-white/10 shadow-lg backdrop-blur-md flex items-center justify-center bg-[#111827]/90";

  return (
    <>
      <div className="absolute top-24 right-4 z-40 flex flex-col gap-2 select-none animate-fade-in">
        
        {/* Botón: Selección */}
        <Tooltip>
          <TooltipTrigger
            type="button"
            onClick={() => handleToolChange("select")}
            className={`${baseBtnClass} ${
              activeTool === "select"
                ? "bg-[#06B6D4]/20 border-[#06B6D4]/50 text-[#06B6D4]"
                : "text-[#9CA3AF] hover:text-[#F9FAFB] hover:bg-white/10"
            }`}
          >
            <MousePointer2 className="h-4 w-4" />
          </TooltipTrigger>
          <TooltipContent side="left" className="bg-[#111827] border border-white/10">
            <p className="text-[10px] font-medium text-white">Herramienta de Selección (Inspección)</p>
          </TooltipContent>
        </Tooltip>

        {/* Botón: Medición */}
        <Tooltip>
          <TooltipTrigger
            type="button"
            onClick={() => handleToolChange("measure")}
            className={`${baseBtnClass} ${
              activeTool === "measure"
                ? "bg-[#06B6D4]/20 border-[#06B6D4]/50 text-[#06B6D4]"
                : "text-[#9CA3AF] hover:text-[#F9FAFB] hover:bg-white/10"
            }`}
          >
            <Ruler className="h-4 w-4" />
          </TooltipTrigger>
          <TooltipContent side="left" className="bg-[#111827] border border-white/10">
            <p className="text-[10px] font-medium text-white">Regla de Medición Geodésica</p>
          </TooltipContent>
        </Tooltip>

        {/* Dropdown: Selección de Red (Municipio) */}
        <DropdownMenu>
          <Tooltip>
            <TooltipTrigger asChild>
              <div className="flex">
                <DropdownMenuTrigger
                  className={`${baseBtnClass} cursor-pointer focus-visible:outline-none ${
                    selectedNetworkId !== null 
                      ? "bg-[#06B6D4]/20 border-[#06B6D4]/50 text-[#06B6D4]" 
                      : "text-[#9CA3AF] hover:text-[#F9FAFB] hover:bg-white/10"
                  }`}
                >
                  <Map className="h-4 w-4" />
                </DropdownMenuTrigger>
              </div>
            </TooltipTrigger>
            <TooltipContent side="left" className="bg-[#111827] border border-white/10">
              <p className="text-[10px] font-medium text-white">Seleccionar Red Municipal</p>
            </TooltipContent>
          </Tooltip>
          <DropdownMenuContent className="bg-[#111827] text-[#F9FAFB] border border-white/10 text-xs shadow-xl backdrop-blur-md w-48 mr-4 mt-2">
            <div className="px-2 py-1.5 text-[10px] font-bold text-[#9CA3AF] uppercase tracking-wider">
              Redes Hidráulicas
            </div>
            <DropdownMenuSeparator className="bg-white/5" />
            
            <DropdownMenuItem onClick={() => setNetworkId(null)} className="flex items-center justify-between cursor-pointer focus:bg-white/5 px-2 py-1.5">
              <span>Todas las Redes</span>
              {selectedNetworkId === null && <Check className="h-3.5 w-3.5 text-[#10B981]" />}
            </DropdownMenuItem>
            
            <DropdownMenuItem onClick={() => setNetworkId(1)} className="flex items-center justify-between cursor-pointer focus:bg-white/5 px-2 py-1.5">
              <span>Cereté</span>
              {selectedNetworkId === 1 && <Check className="h-3.5 w-3.5 text-[#10B981]" />}
            </DropdownMenuItem>

            <DropdownMenuItem onClick={() => setNetworkId(2)} className="flex items-center justify-between cursor-pointer focus:bg-white/5 px-2 py-1.5">
              <span>Ciénaga de Oro</span>
              {selectedNetworkId === 2 && <Check className="h-3.5 w-3.5 text-[#10B981]" />}
            </DropdownMenuItem>

            <DropdownMenuItem onClick={() => setNetworkId(3)} className="flex items-center justify-between cursor-pointer focus:bg-white/5 px-2 py-1.5">
              <span>Sahagún</span>
              {selectedNetworkId === 3 && <Check className="h-3.5 w-3.5 text-[#10B981]" />}
            </DropdownMenuItem>

            <DropdownMenuItem onClick={() => setNetworkId(4)} className="flex items-center justify-between cursor-pointer focus:bg-white/5 px-2 py-1.5">
              <span>San Carlos</span>
              {selectedNetworkId === 4 && <Check className="h-3.5 w-3.5 text-[#10B981]" />}
            </DropdownMenuItem>
          </DropdownMenuContent>
        </DropdownMenu>

        {/* Dropdown: Toggle de Capas */}
        <DropdownMenu>
          <Tooltip>
            <TooltipTrigger asChild>
              <div className="flex">
                <DropdownMenuTrigger
                  className={`${baseBtnClass} text-[#9CA3AF] hover:text-[#F9FAFB] hover:bg-white/10 cursor-pointer focus-visible:outline-none`}
                >
                  <Layers className="h-4 w-4" />
                </DropdownMenuTrigger>
              </div>
            </TooltipTrigger>
            <TooltipContent side="left" className="bg-[#111827] border border-white/10">
              <p className="text-[10px] font-medium text-white">Capas del Mapa</p>
            </TooltipContent>
          </Tooltip>
          <DropdownMenuContent className="bg-[#111827] text-[#F9FAFB] border border-white/10 text-xs shadow-xl backdrop-blur-md w-44 mr-4 mt-2">
            <div className="px-2 py-1.5 text-[10px] font-bold text-[#9CA3AF] uppercase tracking-wider">
              Capas del Gemelo
            </div>
            <DropdownMenuSeparator className="bg-white/5" />
            
            {/* Capa: Nodos */}
            <DropdownMenuItem
              onClick={() => toggleLayer("nodos")}
              className="flex items-center justify-between cursor-pointer focus:bg-white/5 px-2 py-1.5"
            >
              <span>Nodos de Red</span>
              {activeLayers.includes("nodos") && <Check className="h-3.5 w-3.5 text-[#10B981]" />}
            </DropdownMenuItem>

            {/* Capa: Tuberías */}
            <DropdownMenuItem
              onClick={() => toggleLayer("tuberias")}
              className="flex items-center justify-between cursor-pointer focus:bg-white/5 px-2 py-1.5"
            >
              <span>Tuberías de Distribución</span>
              {activeLayers.includes("tuberias") && <Check className="h-3.5 w-3.5 text-[#10B981]" />}
            </DropdownMenuItem>
          </DropdownMenuContent>
        </DropdownMenu>

        {/* Botón: Exportar PNG */}
        <Tooltip>
          <TooltipTrigger
            type="button"
            onClick={handleExportMap}
            className={`${baseBtnClass} text-[#9CA3AF] hover:text-[#F9FAFB] hover:bg-white/10`}
          >
            <Download className="h-4 w-4" />
          </TooltipTrigger>
          <TooltipContent side="left" className="bg-[#111827] border border-white/10">
            <p className="text-[10px] font-medium text-white">Exportar Captura del Mapa como PNG</p>
          </TooltipContent>
        </Tooltip>

      </div>
    </>
  );
}
