// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"use client";

import React, { useState, useMemo, useRef, useEffect } from "react";
import { useMapInstanceStore } from "@/store/mapInstanceStore";
import { useMapStore } from "@/store/mapStore";
import { Device, DeviceType } from "@/hooks/useRemoteControl";
import { Search, Droplet, Zap, Filter, MapPin } from "lucide-react";
import { BusyInline } from "@/components/status/Busy";

type DeviceListProps = {
  devices: Device[];
  isLoading: boolean;
  selectedDeviceId: string | null;
  onSelectDevice: (deviceId: string) => void;
};

// ──────────────────────────────────────────────────────────────────────
// Table of remote control devices with filtering and search (R13, R23)
// F25: no cap on devices; the table draws ROW_STEP rows at a time
// (a real network can have thousands of valves).
// ──────────────────────────────────────────────────────────────────────

export const ROW_STEP = 200;

/** Rows to draw: the first `n` and, if it is further down, the selected one. */
export function visibleRows(filtered: Device[], n: number, selected: string | null): Device[] {
  const first = filtered.slice(0, n);
  if (selected && !first.some((d) => d.id === selected)) {
    const sel = filtered.find((d) => d.id === selected);
    if (sel) first.push(sel);
  }
  return first;
}

export default function DeviceList({
  devices,
  isLoading,
  selectedDeviceId,
  onSelectDevice,
}: DeviceListProps) {
  const [searchQuery, setSearchQuery] = useState("");
  const [typeFilter, setTypeFilter] = useState<DeviceType | "todos">("todos");
  const scrollRef = useRef<HTMLDivElement>(null);

  // Zustand: map instance for flyTo (R7)
  const { mapInstance } = useMapInstanceStore();
  const { selectedElement } = useMapStore();

  // GIS → DeviceList sync: when selecting on the map, highlight the device (R23)
  useEffect(() => {
    if (selectedElement) {
      const match = devices.find((d) => d.id === selectedElement.id);
      if (match && match.id !== selectedDeviceId) {
        onSelectDevice(match.id);
      }
    }
  }, [selectedElement, devices, selectedDeviceId, onSelectDevice]);

  // Reactive filtering and search
  const filteredDevices = useMemo(() => {
    return devices.filter((d) => {
      const typeMatches = typeFilter === "todos" || d.type === typeFilter;
      const matchesSearch =
        searchQuery === "" ||
        d.id.toLowerCase().includes(searchQuery.toLowerCase()) ||
        d.zone.toLowerCase().includes(searchQuery.toLowerCase());
      return typeMatches && matchesSearch;
    });
  }, [devices, typeFilter, searchQuery]);

  // Drawn in stretches: it restarts when the filter or the search changes
  const filterKey = `${typeFilter}|${searchQuery}`;
  const [stretch, setStretch] = useState({ key: filterKey, n: ROW_STEP });
  const howMany = stretch.key === filterKey ? stretch.n : ROW_STEP;
  const visible = useMemo(
    () => visibleRows(filteredDevices, howMany, selectedDeviceId),
    [filteredDevices, howMany, selectedDeviceId]
  );
  const remaining = Math.max(0, filteredDevices.length - howMany);

  // Centre the map on the selected device (R13)
  const handleFlyToDevice = (device: Device) => {
    if (!mapInstance || device.lon == null || device.lat == null) return;
    mapInstance.flyTo({
      center: [device.lon, device.lat],
      zoom: 16,
      duration: 1600,
      essential: true,
    });
  };

  const handleRowClick = (device: Device) => {
    onSelectDevice(device.id);
    handleFlyToDevice(device);
  };

  // Loading state
  if (isLoading) {
    return (
      <div className="flex-1 flex flex-col items-center justify-center text-fg-muted gap-2">
        <BusyInline className=" w-10 text-fg-muted" />
        <span className="text-xs tabular-nums">Consultando dispositivos...</span>
      </div>
    );
  }

  return (
    <div className="flex flex-col h-full gap-2 overflow-hidden">
      {/* ─── Search bar and filters ─── */}
      <div className="flex items-center gap-1.5 shrink-0">
        {/* Search box */}
        <div className="relative flex-1">
          <Search className="absolute left-2 top-1/2 -translate-y-1/2 h-3 w-3 text-fg-subtle" />
          <input
            type="text"
            placeholder="Buscar por ID o zona..."
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
            className="w-full pl-7 pr-2 py-1.5 rounded-lg bg-surface-base/60 border border-fg/10 text-xs text-fg placeholder-fg-subtle outline-none focus:border-status-info/50 transition-colors"
          />
        </div>

        {/* Quick type filters */}
        <div className="flex items-center gap-0.5 shrink-0">
          {(["todos", "valve", "pump"] as const).map((type) => (
            <button
              key={type}
              type="button"
              onClick={() => setTypeFilter(type)}
              aria-label={type === "todos" ? "Todos los dispositivos" : type === "valve" ? "Solo válvulas" : "Solo bombas"}
              title={type === "todos" ? "Todos los dispositivos" : type === "valve" ? "Solo válvulas" : "Solo bombas"}
              aria-pressed={typeFilter === type}
              className={`px-2 py-1.5 rounded-md text-xs font-bold   transition-all cursor-pointer border ${
                typeFilter === type
                  ? "bg-status-info/20 border-status-info/50 text-status-info"
                  : "bg-transparent border-fg/5 text-fg-subtle hover:text-fg-muted hover:border-fg/10"
              }`}
            >
              {type === "todos" ? (
                <Filter className="h-3 w-3" />
              ) : type === "valve" ? (
                <Droplet className="h-3 w-3" />
              ) : (
                <Zap className="h-3 w-3" />
              )}
            </button>
          ))}
        </div>
      </div>

      {/* ─── Table headers ─── */}
      <div className="grid grid-cols-[1fr_60px_60px_56px_32px] gap-1 text-xs text-fg-subtle font-bold px-2 shrink-0">
        <span>Dispositivo</span>
        <span className="text-center">Tipo</span>
        <span className="text-center">Estado</span>
        <span className="text-right" title="Diámetro del enlace (mm)">Ø mm</span>
        <span />
      </div>

      {/* ─── Simple virtualised device list ─── */}
      <div ref={scrollRef} className="flex-1 overflow-y-auto overflow-x-hidden min-h-0 scrollbar-thin scrollbar-thumb-white/10">
        {filteredDevices.length === 0 ? (
          <div className="flex items-center justify-center h-full text-xs text-fg-subtle">
            {devices.length === 0
              ? "Esta red no tiene válvulas ni bombas en el modelo"
              : "Ningún dispositivo coincide con el filtro"}
          </div>
        ) : (
          <div className="flex flex-col gap-0.5">
            {visible.map((device, index) => {
              const isSelected = selectedDeviceId === device.id;
              const isOpen = device.status === "open";

              return (
                <button
                  key={device.id}
                  type="button"
                  onClick={() => handleRowClick(device)}
                  data-testid={`device-row-${index}`}
                  className={`grid grid-cols-[1fr_60px_60px_56px_32px] gap-1 items-center px-2 py-2 rounded-lg text-left transition-all cursor-pointer ${
                    isSelected
                      ? "bg-status-info/15 border border-status-info/40 "
                      : "bg-transparent border border-transparent hover:bg-fg/[0.03] hover:border-fg/5"
                  }`}
                >
                  {/* Column 1: id + zone */}
                  <div className="flex flex-col gap-0.5 truncate">
                    <span className={`tabular-nums font-bold text-xs ${isSelected ? "text-status-info" : "text-fg"}`}>
                      {device.id}
                    </span>
                    <span className="text-xs text-fg-subtle truncate">{device.zone}</span>
                  </div>

                  {/* Column 2: type */}
                  <div className="flex items-center justify-center">
                    {device.type === "valve" ? (
                      <div className="flex items-center gap-1 text-status-info">
                        <Droplet className="h-3 w-3" />
                        <span className="text-xs font-bold">VLV</span>
                      </div>
                    ) : (
                      <div className="flex items-center gap-1 text-data-alt">
                        <Zap className="h-3 w-3" />
                        <span className="text-xs font-bold">BOM</span>
                      </div>
                    )}
                  </div>

                  {/* Column 3: status (badge) */}
                  <div className="flex items-center justify-center">
                    <span
                      className={`inline-flex items-center gap-1 px-1.5 py-0.5 rounded-full text-xs font-bold  ${
                        isOpen
                          ? "bg-fg/15 text-fg border border-line-strong"
                          : "bg-transparent text-fg-muted border border-line-strong"
                      }`}
                    >
                      {/* Closed is not an alarm (DESIGN.md): hollow dot and neutral text, not red */}
                      <span className={`h-1.5 w-1.5 rounded-full ${isOpen ? "bg-fg" : "border border-fg-muted"}`} />
                      {isOpen ? "ABR" : "CER"}
                    </span>
                  </div>

                  {/* Column 4: real diameter of the link (a link has no pressure) */}
                  <span className="text-right tabular-nums text-xs font-bold text-fg-muted">
                    {device.diameter_mm != null ? Math.round(device.diameter_mm) : "—"}
                  </span>

                  {/* Column 5: location on the map */}
                  <div className="flex items-center justify-center">
                    <MapPin className={`h-3 w-3 ${isSelected ? "text-status-info" : "text-line-strong"}`} />
                  </div>
                </button>
              );
            })}
            {remaining > 0 && (
              <button
                type="button"
                onClick={() => setStretch({ key: filterKey, n: howMany + ROW_STEP })}
                className="mt-1 px-2 py-1.5 rounded-lg text-xs font-bold text-status-info border border-status-info/30 hover:bg-status-info/10 cursor-pointer"
              >
                Mostrar {Math.min(ROW_STEP, remaining).toLocaleString("es-CO")} más (quedan{" "}
                {remaining.toLocaleString("es-CO")})
              </button>
            )}
          </div>
        )}
      </div>

      {/* ─── Bottom counter ─── */}
      <div className="flex items-center justify-between px-2 py-1 text-xs text-fg-subtle shrink-0 border-t border-fg/5">
        <span>
          {filteredDevices.length} de {devices.length} dispositivos
        </span>
        <span>
          {devices.filter((d) => d.type === "valve").length} válvulas · {devices.filter((d) => d.type === "pump").length} bombas
        </span>
      </div>
    </div>
  );
}
