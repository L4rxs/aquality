// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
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
// eslint-disable-next-line @typescript-eslint/no-unused-vars
import { AlertOctagon, ShieldAlert, Info, Locate } from "lucide-react";
import { fmtHoraSegundosDia } from "@/lib/format";

type AnomalyTableProps = {
  data: Anomalia[];
  onSelectAnomaly: (anomaly: Anomalia) => void;
};

// Tabla virtualizada de anomalías de alta densidad (R10)
// Etiqueta visible de cada valor del filtro de severidad
const SEVERIDAD_FILTRO: Record<string, string> = {
  all: "Todas",
  critical: "Crítica",
  warning: "Media",
  info: "Baja",
};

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
          let color = "text-fg-muted";
          
          if (val === "presion_baja") {
            label = "Presión baja";
            color = "text-status-alarm";
          } else if (val === "rotura_probable") {
            label = "Rotura probable";
            color = "text-status-alarm font-bold";
          } else if (val === "demanda_anomala") {
            label = "Demanda anómala";
            color = "text-status-warning";
          } else if (val === "patron_atipico") {
            label = "Patrón atípico";
            color = "text-status-warning";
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
          <span className="font-mono text-xs font-bold text-fg">
            {row.original.nodo_id}
          </span>
        ),
      },
      {
        accessorKey: "discord_score",
        header: "Puntaje",
        cell: ({ row }) => {
          const score = row.original.discord_score;
          if (score == null) {
            return <span className="text-xs text-fg-subtle" title="El backend aún no persiste el puntaje STUMPY">—</span>;
          }
          let color = "text-fg"; // < 3
          if (score >= 6) color = "text-status-alarm"; // > 6
          else if (score >= 3) color = "text-status-warning"; // 3 - 6

          return (
            <span className={`tabular-nums font-bold text-xs tabular-nums ${color}`}>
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
              <Badge className="bg-status-alarm/15 text-status-alarm border border-status-alarm/25 text-xs font-bold py-0.5 px-2 hover:bg-status-alarm/15">
                Crítica
              </Badge>
            );
          }
          if (sev === "warning") {
            return (
              <Badge className="bg-status-warning/15 text-status-warning border border-status-warning/25 text-xs font-bold py-0.5 px-2 hover:bg-status-warning/15">
                Media
              </Badge>
            );
          }
          return (
            <Badge className="bg-fg-subtle/15 text-fg-muted border border-fg/10 text-xs font-bold py-0.5 px-2 hover:bg-fg-subtle/15">
              Baja
            </Badge>
          );
        },
      },
      {
        accessorKey: "creada_en",
        header: "Detectada",
        cell: ({ row }) => {
          return (
            <span className="text-xs text-fg-muted tabular-nums">
              {fmtHoraSegundosDia(row.original.creada_en)}
            </span>
          );
        },
      },
      {
        id: "actions",
        header: "Ir",
        cell: ({ row }) => (
          <button
            type="button"
            onClick={(e) => {
              e.stopPropagation(); // Evitar click en la fila
              onSelectAnomaly(row.original);
            }}
            className="p-1 rounded bg-steel/10 hover:bg-steel text-steel hover:text-surface-base border border-steel/20 transition-all"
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
          className="flex-1 bg-surface-base/40 border-fg/10 text-xs placeholder-fg-muted h-8 text-fg focus-visible:ring-steel"
        />
        <Select value={severityFilter} onValueChange={(val) => setSeverityFilter(val ?? "all")}>
          <SelectTrigger className="w-32 bg-surface-base/40 border-fg/10 text-xs text-fg h-8 focus:ring-steel">
            <SelectValue placeholder="Severidad">
              {(value: string) => SEVERIDAD_FILTRO[value] ?? "Todas"}
            </SelectValue>
          </SelectTrigger>
          <SelectContent className="bg-surface-card text-fg border-fg/10 text-xs">
            <SelectItem value="all">Todas</SelectItem>
            <SelectItem value="critical">Crítica</SelectItem>
            <SelectItem value="warning">Media</SelectItem>
            <SelectItem value="info">Baja</SelectItem>
          </SelectContent>
        </Select>
      </div>

      {/* Tabla Virtualizada */}
      <div className="flex-1 border border-fg/10 bg-surface-base/35 rounded-lg overflow-hidden flex flex-col" data-testid="anomaly-table">
        {/* Cabecera Estática */}
        <div className="bg-surface-base/60 border-b border-fg/10 text-xs font-bold text-fg-muted grid grid-cols-[1.1fr_1.6fr_0.6fr_0.8fr_1.2fr_44px] px-4 py-2 text-left">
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
            <div className="h-full flex items-center justify-center text-xs text-fg-muted">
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
                    className="absolute left-0 top-0 w-full grid grid-cols-[1.1fr_1.6fr_0.6fr_0.8fr_1.2fr_44px] px-4 items-center border-b border-fg/5 hover:bg-fg/5 text-xs text-fg cursor-pointer transition-colors"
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
