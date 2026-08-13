"use client";

import React, { useState, useEffect } from "react";
import { useUIStore } from "@/store/uiStore";
import { useMapStore } from "@/store/mapStore";
import { useAnomalias } from "@/hooks/useAnomalias";
import { useScenarioStore } from "@/store/scenarioStore";
import { MapPin, Search, Wifi, WifiOff, Bell, Clock } from "lucide-react";

// Barra de estado inferior flotante (estilo cápsula elíptica de Placemark)
export default function StatusBar() {
  const {
    cursorCoords,
    mapZoom,
    isBackendConnected,
    activeAlarmCount,
    setAlarmCount
  } = useUIStore();

  const { selectedNetworkId } = useMapStore();
  const { data: anomalias } = useAnomalias(selectedNetworkId || 1);
  const { simulationDate, simulationHour } = useScenarioStore();

  const [time, setTime] = useState("");

  // Sincronizar cantidad de alarmas con la Máquina del Tiempo (filtro temporal)
  useEffect(() => {
    if (anomalias) {
      const simTime = new Date(`${simulationDate}T00:00:00`);
      simTime.setMinutes(simTime.getMinutes() + simulationHour);

      const activeAnomalias = anomalias.filter((a) => {
        const createdAt = new Date(a.creada_en);
        return createdAt <= simTime;
      });

      setAlarmCount(activeAnomalias.length);
    }
  }, [anomalias, setAlarmCount, simulationDate, simulationHour]);

  // Reloj local en tiempo real con zona horaria de Colombia
  useEffect(() => {
    const updateTime = () => {
      const now = new Date();
      setTime(
        now.toLocaleTimeString("es-CO", {
          hour: "2-digit",
          minute: "2-digit",
          second: "2-digit",
          hour12: false,
        })
      );
    };

    updateTime();
    const interval = setInterval(updateTime, 1000);
    return () => clearInterval(interval);
  }, []);

  return (
    <div data-testid="status-bar" className="absolute top-6 left-1/2 -translate-x-1/2 z-50 flex items-center gap-3 px-4 py-1.5 rounded-full bg-[#111827]/85 border border-white/10 shadow-2xl backdrop-blur-md text-[10px] font-semibold text-[#9CA3AF] tracking-wider select-none">
      
      {/* Municipio de operación del Gemelo Digital */}
      <div className="flex items-center gap-1.5">
        <MapPin className="h-3 w-3 text-[#06B6D4]" />
        <span className="text-[#F9FAFB]">Cereté, CO</span>
      </div>

      <span className="h-3.5 w-[1px] bg-white/10" />

      {/* Geolocalización del Cursor en Vivo */}
      <div className="flex items-center gap-1.5 min-w-[130px]">
        <span className="text-[8px] uppercase text-white/40">Pos:</span>
        <span className="font-mono text-[#F9FAFB] tabular-nums">
          {cursorCoords 
            ? `${cursorCoords.lat.toFixed(5)}, ${cursorCoords.lon.toFixed(5)}`
            : "Fuera de mapa"}
        </span>
      </div>

      <span className="h-3.5 w-[1px] bg-white/10" />

      {/* Escala de Zoom */}
      <div className="flex items-center gap-1.5">
        <Search className="h-3 w-3 text-white/45" />
        <span className="text-white/40">Zoom:</span>
        <span className="font-mono text-[#F9FAFB] tabular-nums">
          {mapZoom.toFixed(1)}
        </span>
      </div>

      <span className="h-3.5 w-[1px] bg-white/10" />

      {/* Alarmas de Operación Activas */}
      <div className="flex items-center gap-1.5">
        <Bell className={`h-3 w-3 ${activeAlarmCount > 0 ? "text-[#EF4444] animate-bounce" : "text-white/45"}`} />
        <span className="text-white/40">Alarmas:</span>
        <span className={`font-mono font-bold tabular-nums ${activeAlarmCount > 0 ? "text-[#EF4444]" : "text-[#10B981]"}`}>
          {activeAlarmCount}
        </span>
      </div>

      <span className="h-3.5 w-[1px] bg-white/10" />

      {/* Estado del API del Gemelo Digital */}
      <div className="flex items-center gap-1.5">
        {isBackendConnected ? (
          <>
            <Wifi className="h-3 w-3 text-[#10B981]" />
            <span className="text-[#10B981] uppercase text-[9px] font-bold">Online</span>
          </>
        ) : (
          <>
            <WifiOff className="h-3 w-3 text-[#EF4444] animate-pulse" />
            <span className="text-[#EF4444] uppercase text-[9px] font-bold">Offline</span>
          </>
        )}
      </div>

      <span className="h-3.5 w-[1px] bg-white/10" />

      {/* Reloj de Servidor */}
      <div className="flex items-center gap-1.5">
        <Clock className="h-3 w-3 text-white/45" />
        <span className="font-mono text-[#F9FAFB] tabular-nums">{time}</span>
      </div>

    </div>
  );
}
