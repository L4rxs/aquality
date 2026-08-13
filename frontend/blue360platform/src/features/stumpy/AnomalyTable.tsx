"use client";

import React, { useMemo, useState, useRef } from "react";
import {
  useReactTable,
  getCoreRowModel,
  getSortedRowModel,
  getFilteredRowModel,
  ColumnDef,
  flexRender,
} from "@tanstack/react-table";
import { useVirtualizer } from "@tanstack/react-virtual";
import { Anomalia } from "@/hooks/useAnomalias";
import { Badge } from "@/components/ui/badge";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Input } from "@/components/ui/input";
import { format } from "date-fns";
import { es } from "date-fns/locale";
// eslint-disable-next-line @typescript-eslint/no-unused-vars
import { AlertOctagon, ShieldAlert, Info, Locate } from "lucide-react";

type AnomalyTableProps = {
  data: Anomalia[];
  onSelectAnomaly: (anomaly: Anomalia) => void;
};

// Tabla virtualizada de anomalías de alta densidad (R10)
export default function AnomalyTable({ data, onSelectAnomaly }: AnomalyTableProps) {
  const [globalFilter, setGlobalFilter] = useState("");
  const [severityFilter, setSeverityFilter] = useState<string>("all");

  const parentRef = useRef<HTMLDivElement>(null);

  // Columnas de la tabla
  const columns = useMemo<ColumnDef<Anomalia>[]>(
    () => [
      {
        accessorKey: "tipo",
        header: "Tipo",
        cell: ({ row }) => {
          const val = row.original.tipo;
          let label = "Anomalía";
          let color = "text-[#9CA3AF]";
          
          if (val === "presion_baja") {
            label = "Baja Presión";
            color = "text-[#EF4444]";
          } else if (val === "rotura_probable") {
            label = "Rotura Probable";
            color = "text-[#EF4444] font-bold";
          } else if (val === "demanda_anomala") {
            label = "Demanda Atípica";
            color = "text-[#F59E0B]";
          }

          return (
            <div className="flex items-center gap-2">
              <span className={`text-xs font-semibold ${color}`}>{label}</span>
            </div>
          );
        },
      },
      {
        accessorKey: "nodo_id",
        header: "Nodo",
        cell: ({ row }) => (
          <span className="font-mono text-xs font-bold text-[#F9FAFB]">
            {row.original.nodo_id}
          </span>
        ),
      },
      {
        accessorKey: "discord_score",
        header: "Discord Score",
        cell: ({ row }) => {
          const score = row.original.discord_score;
          let color = "text-[#10B981]"; // < 3
          if (score >= 6) color = "text-[#EF4444]"; // > 6
          else if (score >= 3) color = "text-[#F59E0B]"; // 3 - 6

          return (
            <span className={`font-mono font-bold text-xs tabular-nums ${color}`}>
              {score.toFixed(1)}
            </span>
          );
        },
      },
      {
        accessorKey: "severidad",
        header: "Severidad",
        cell: ({ row }) => {
          const sev = row.original.severidad;
          if (sev === "critical") {
            return (
              <Badge className="bg-[#EF4444]/15 text-[#EF4444] border border-[#EF4444]/25 text-[10px] uppercase font-bold py-0.5 px-2 hover:bg-[#EF4444]/15">
                Crítica
              </Badge>
            );
          }
          if (sev === "warning") {
            return (
              <Badge className="bg-[#F59E0B]/15 text-[#F59E0B] border border-[#F59E0B]/25 text-[10px] uppercase font-bold py-0.5 px-2 hover:bg-[#F59E0B]/15">
                Media
              </Badge>
            );
          }
          return (
            <Badge className="bg-[#6B7280]/15 text-[#9CA3AF] border border-white/10 text-[10px] uppercase font-bold py-0.5 px-2 hover:bg-[#6B7280]/15">
              Baja
            </Badge>
          );
        },
      },
      {
        accessorKey: "creada_en",
        header: "Detectada",
        cell: ({ row }) => {
          const date = new Date(row.original.creada_en);
          return (
            <span className="text-[10px] text-[#9CA3AF] font-mono">
              {format(date, "HH:mm:ss (dd/MMM)", { locale: es })}
            </span>
          );
        },
      },
      {
        id: "actions",
        header: "Foco",
        cell: ({ row }) => (
          <button
            type="button"
            onClick={(e) => {
              e.stopPropagation(); // Evitar click en la fila
              onSelectAnomaly(row.original);
            }}
            className="p-1 rounded bg-[#06B6D4]/10 hover:bg-[#06B6D4] text-[#06B6D4] hover:text-[#0A0E1A] border border-[#06B6D4]/20 transition-all"
            title="Localizar en Mapa"
          >
            <Locate className="h-3.5 w-3.5" />
          </button>
        ),
      },
    ],
    [onSelectAnomaly]
  );

  // Filtrado personalizado por severidad y global
  const filteredData = useMemo(() => {
    return data.filter((item) => {
      // Filtro de severidad
      if (severityFilter !== "all" && item.severidad !== severityFilter) {
        return false;
      }
      // Filtro global de texto (búsqueda por ID de nodo o descripción)
      if (globalFilter) {
        const query = globalFilter.toLowerCase();
        const inNode = item.nodo_id.toLowerCase().includes(query);
        const inDesc = item.descripcion.toLowerCase().includes(query);
        const inType = item.tipo.toLowerCase().includes(query);
        return inNode || inDesc || inType;
      }
      return true;
    });
  }, [data, severityFilter, globalFilter]);

  // Instancia de TanStack Table
  // eslint-disable-next-line react-hooks/incompatible-library
  const table = useReactTable({
    data: filteredData,
    columns,
    state: {
      globalFilter,
    },
    onGlobalFilterChange: setGlobalFilter,
    getCoreRowModel: getCoreRowModel(),
    getSortedRowModel: getSortedRowModel(),
    getFilteredRowModel: getFilteredRowModel(),
    initialState: {
      sorting: [{ id: "discord_score", desc: true }], // Ordenar por score descendente por defecto
    },
  });

  const { rows } = table.getRowModel();

  // Virtualizador de filas (@tanstack/react-virtual) para R10
  const rowVirtualizer = useVirtualizer({
    count: rows.length,
    getScrollElement: () => parentRef.current,
    estimateSize: () => 40, // Altura estimada de fila en px
    overscan: 10,
  });

  return (
    <div className="flex flex-col gap-3 h-full select-none">
      {/* Controles de Búsqueda y Filtros */}
      <div className="flex gap-2 w-full">
        <Input
          placeholder="Buscar nodo o tipo..."
          value={globalFilter}
          onChange={(e) => setGlobalFilter(e.target.value)}
          className="flex-1 bg-[#0A0E1A]/40 border-white/10 text-xs placeholder-[#9CA3AF] h-8 text-[#F9FAFB] focus-visible:ring-[#06B6D4]"
        />
        <Select value={severityFilter} onValueChange={(val) => setSeverityFilter(val ?? "all")}>
          <SelectTrigger className="w-32 bg-[#0A0E1A]/40 border-white/10 text-xs text-[#F9FAFB] h-8 focus:ring-[#06B6D4]">
            <SelectValue placeholder="Severidad" />
          </SelectTrigger>
          <SelectContent className="bg-[#111827] text-[#F9FAFB] border-white/10 text-xs">
            <SelectItem value="all">Todas</SelectItem>
            <SelectItem value="critical">Crítica</SelectItem>
            <SelectItem value="warning">Media</SelectItem>
            <SelectItem value="info">Baja</SelectItem>
          </SelectContent>
        </Select>
      </div>

      {/* Tabla Virtualizada */}
      <div className="flex-1 border border-white/10 bg-[#0A0E1A]/35 rounded-xl overflow-hidden flex flex-col" data-testid="anomaly-table">
        {/* Cabecera Estática */}
        <div className="bg-[#0A0E1A]/60 border-b border-white/10 text-[10px] font-bold text-[#9CA3AF] uppercase tracking-wider grid grid-cols-[100px_70px_80px_70px_1fr_40px] px-4 py-2 text-left">
          {table.getFlatHeaders().map((header) => (
            <div key={header.id} className="truncate">
              {header.isPlaceholder
                ? null
                : flexRender(header.column.columnDef.header, header.getContext())}
            </div>
          ))}
        </div>

        {/* Contenedor del Cuerpo Virtualizado */}
        <div
          ref={parentRef}
          className="flex-1 overflow-y-auto"
          style={{ height: "100%" }}
        >
          {rows.length === 0 ? (
            <div className="h-full flex items-center justify-center text-xs text-[#9CA3AF]">
              Ninguna anomalía coincide con los filtros
            </div>
          ) : (
            <div
              style={{
                height: `${rowVirtualizer.getTotalSize()}px`,
                width: "100%",
                position: "relative",
              }}
            >
              {rowVirtualizer.getVirtualItems().map((virtualRow) => {
                const row = rows[virtualRow.index];
                return (
                  <div
                    key={row.id}
                    onClick={() => onSelectAnomaly(row.original)}
                    data-testid={`anomaly-row-${virtualRow.index}`}
                    className="absolute left-0 top-0 w-full grid grid-cols-[100px_70px_80px_70px_1fr_40px] px-4 items-center border-b border-white/5 hover:bg-white/5 text-xs text-[#F9FAFB] cursor-pointer transition-colors"
                    style={{
                      height: `${virtualRow.size}px`,
                      transform: `translateY(${virtualRow.start}px)`,
                    }}
                  >
                    {row.getVisibleCells().map((cell) => (
                      <div key={cell.id} className="truncate pr-2">
                        {flexRender(cell.column.columnDef.cell, cell.getContext())}
                      </div>
                    ))}
                  </div>
                );
              })}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
