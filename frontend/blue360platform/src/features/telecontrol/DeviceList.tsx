"use client";

import React, { useState, useMemo, useRef, useEffect } from "react";
import { useMapInstanceStore } from "@/store/mapInstanceStore";
import { useMapStore } from "@/store/mapStore";
import { Dispositivo, TipoDispositivo } from "@/hooks/useTelecontrol";
import { Search, Droplet, Zap, Filter, MapPin } from "lucide-react";

type DeviceListProps = {
  dispositivos: Dispositivo[];
  isLoading: boolean;
  selectedDeviceId: string | null;
  onSelectDevice: (deviceId: string) => void;
};

// ──────────────────────────────────────────────────────────────────────
// Tabla de dispositivos de tele-control con filtrado y búsqueda (R13, R23)
// ──────────────────────────────────────────────────────────────────────

export default function DeviceList({
  dispositivos,
  isLoading,
  selectedDeviceId,
  onSelectDevice,
}: DeviceListProps) {
  const [searchQuery, setSearchQuery] = useState("");
  const [filterTipo, setFilterTipo] = useState<TipoDispositivo | "todos">("todos");
  const scrollRef = useRef<HTMLDivElement>(null);

  // Zustand: Instancia del mapa para flyTo (R7)
  const { mapInstance } = useMapInstanceStore();
  const { selectedElement } = useMapStore();

  // Sincronización GIS → DeviceList: Al seleccionar en el mapa, resaltar dispositivo (R23)
  useEffect(() => {
    if (selectedElement && selectedElement.type === "nodo") {
      const match = dispositivos.find((d) => d.id === selectedElement.id);
      if (match && match.id !== selectedDeviceId) {
        console.log(`[BLUE360] Sincronizando DeviceList con selección GIS: ${match.id}`);
        onSelectDevice(match.id);
      }
    }
  }, [selectedElement, dispositivos, selectedDeviceId, onSelectDevice]);

  // Filtrado y búsqueda reactiva
  const filteredDevices = useMemo(() => {
    return dispositivos.filter((d) => {
      const matchesTipo = filterTipo === "todos" || d.tipo === filterTipo;
      const matchesSearch =
        searchQuery === "" ||
        d.id.toLowerCase().includes(searchQuery.toLowerCase()) ||
        d.zona.toLowerCase().includes(searchQuery.toLowerCase());
      return matchesTipo && matchesSearch;
    });
  }, [dispositivos, filterTipo, searchQuery]);

  // Centrar mapa en dispositivo seleccionado (R13)
  const handleFlyToDevice = (device: Dispositivo) => {
    if (!mapInstance) return;
    console.log(`[BLUE360] Centrando mapa en dispositivo: ${device.id}`);
    mapInstance.flyTo({
      center: [device.lon, device.lat],
      zoom: 16,
      duration: 1600,
      essential: true,
    });
  };

  const handleRowClick = (device: Dispositivo) => {
    onSelectDevice(device.id);
    handleFlyToDevice(device);
  };

  // Estado de carga
  if (isLoading) {
    return (
      <div className="flex-1 flex flex-col items-center justify-center text-[#9CA3AF] gap-2">
        <div className="h-5 w-5 animate-spin rounded-full border-2 border-[#3B82F6] border-t-transparent" />
        <span className="text-[10px] font-mono">Consultando dispositivos...</span>
      </div>
    );
  }

  return (
    <div className="flex flex-col h-full gap-2 overflow-hidden">
      {/* ─── Barra de búsqueda y filtros ─── */}
      <div className="flex items-center gap-1.5 shrink-0">
        {/* Buscador */}
        <div className="relative flex-1">
          <Search className="absolute left-2 top-1/2 -translate-y-1/2 h-3 w-3 text-[#6B7280]" />
          <input
            type="text"
            placeholder="Buscar por ID o zona..."
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
            className="w-full pl-7 pr-2 py-1.5 rounded-lg bg-[#0A0E1A]/60 border border-white/10 text-[10px] text-[#F9FAFB] placeholder-[#6B7280] outline-none focus:border-[#3B82F6]/50 transition-colors"
          />
        </div>

        {/* Filtros rápidos de tipo */}
        <div className="flex items-center gap-0.5 shrink-0">
          {(["todos", "valve", "pump"] as const).map((tipo) => (
            <button
              key={tipo}
              type="button"
              onClick={() => setFilterTipo(tipo)}
              className={`px-2 py-1.5 rounded-md text-[9px] font-bold uppercase tracking-wide transition-all cursor-pointer border ${
                filterTipo === tipo
                  ? "bg-[#3B82F6]/20 border-[#3B82F6]/50 text-[#3B82F6]"
                  : "bg-transparent border-white/5 text-[#6B7280] hover:text-[#9CA3AF] hover:border-white/10"
              }`}
            >
              {tipo === "todos" ? (
                <Filter className="h-3 w-3" />
              ) : tipo === "valve" ? (
                <Droplet className="h-3 w-3" />
              ) : (
                <Zap className="h-3 w-3" />
              )}
            </button>
          ))}
        </div>
      </div>

      {/* ─── Encabezados de la tabla ─── */}
      <div className="grid grid-cols-[1fr_60px_60px_56px_32px] gap-1 text-[8px] uppercase tracking-widest text-[#6B7280] font-bold px-2 shrink-0">
        <span>Dispositivo</span>
        <span className="text-center">Tipo</span>
        <span className="text-center">Estado</span>
        <span className="text-right">mca</span>
        <span />
      </div>

      {/* ─── Lista virtualizada simple de dispositivos ─── */}
      <div ref={scrollRef} className="flex-1 overflow-y-auto overflow-x-hidden min-h-0 scrollbar-thin scrollbar-thumb-white/10">
        {filteredDevices.length === 0 ? (
          <div className="flex items-center justify-center h-full text-[10px] text-[#6B7280]">
            Ningún dispositivo coincide con el filtro
          </div>
        ) : (
          <div className="flex flex-col gap-0.5">
            {filteredDevices.map((device, index) => {
              const isSelected = selectedDeviceId === device.id;
              const isOpen = device.estado === "open";

              return (
                <button
                  key={device.id}
                  type="button"
                  onClick={() => handleRowClick(device)}
                  data-testid={`device-row-${index}`}
                  className={`grid grid-cols-[1fr_60px_60px_56px_32px] gap-1 items-center px-2 py-2 rounded-lg text-left transition-all cursor-pointer ${
                    isSelected
                      ? "bg-[#3B82F6]/15 border border-[#3B82F6]/40 shadow-[0_0_12px_rgba(59,130,246,0.15)]"
                      : "bg-transparent border border-transparent hover:bg-white/[0.03] hover:border-white/5"
                  }`}
                >
                  {/* Columna 1: ID + Zona */}
                  <div className="flex flex-col gap-0.5 truncate">
                    <span className={`font-mono font-bold text-[11px] ${isSelected ? "text-[#3B82F6]" : "text-[#F9FAFB]"}`}>
                      {device.id}
                    </span>
                    <span className="text-[9px] text-[#6B7280] truncate">{device.zona}</span>
                  </div>

                  {/* Columna 2: Tipo */}
                  <div className="flex items-center justify-center">
                    {device.tipo === "valve" ? (
                      <div className="flex items-center gap-1 text-[#60A5FA]">
                        <Droplet className="h-3 w-3" />
                        <span className="text-[9px] font-bold">VLV</span>
                      </div>
                    ) : (
                      <div className="flex items-center gap-1 text-[#A78BFA]">
                        <Zap className="h-3 w-3" />
                        <span className="text-[9px] font-bold">BOM</span>
                      </div>
                    )}
                  </div>

                  {/* Columna 3: Estado (Badge) */}
                  <div className="flex items-center justify-center">
                    <span
                      className={`inline-flex items-center gap-1 px-1.5 py-0.5 rounded-full text-[8px] font-bold uppercase ${
                        isOpen
                          ? "bg-[#10B981]/15 text-[#10B981] border border-[#10B981]/20"
                          : "bg-[#EF4444]/15 text-[#EF4444] border border-[#EF4444]/20"
                      }`}
                    >
                      <span className={`h-1.5 w-1.5 rounded-full ${isOpen ? "bg-[#10B981]" : "bg-[#EF4444]"}`} />
                      {isOpen ? "ABR" : "CER"}
                    </span>
                  </div>

                  {/* Columna 4: Presión */}
                  <span className={`text-right font-mono text-[10px] font-bold ${
                    device.presion_mca === 0
                      ? "text-[#6B7280]"
                      : device.presion_mca < 10
                      ? "text-[#EF4444]"
                      : device.presion_mca < 20
                      ? "text-[#F59E0B]"
                      : "text-[#10B981]"
                  }`}>
                    {device.presion_mca.toFixed(1)}
                  </span>

                  {/* Columna 5: Localización en mapa */}
                  <div className="flex items-center justify-center">
                    <MapPin className={`h-3 w-3 ${isSelected ? "text-[#3B82F6]" : "text-[#4B5563]"}`} />
                  </div>
                </button>
              );
            })}
          </div>
        )}
      </div>

      {/* ─── Contador inferior ─── */}
      <div className="flex items-center justify-between px-2 py-1 text-[9px] text-[#6B7280] shrink-0 border-t border-white/5">
        <span>
          {filteredDevices.length} de {dispositivos.length} dispositivos
        </span>
        <span>
          {dispositivos.filter((d) => d.tipo === "valve").length} válvulas · {dispositivos.filter((d) => d.tipo === "pump").length} bombas
        </span>
      </div>
    </div>
  );
}
