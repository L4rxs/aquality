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
import { Anomaly } from "@/hooks/useAnomalies";
import { alertTypeName } from "@/hooks/useActiveAlerts";
import { Badge } from "@/components/ui/badge";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Input } from "@/components/ui/input";
// eslint-disable-next-line @typescript-eslint/no-unused-vars
import { AlertOctagon, ShieldAlert, Info, Locate } from "lucide-react";
import { fmtNum, fmtTimeOfDay } from "@/lib/format";

type AnomalyTableProps = {
  data: Anomaly[];
  onSelectAnomaly: (anomaly: Anomaly) => void;
};

// High-density virtualised anomaly table (R10). Visible label of each value of the severity filter
const SEVERITY_FILTER: Record<string, string> = {
  all: "Todas",
  critical: "Crítica",
  warning: "Media",
  info: "Baja",
};

export default function AnomalyTable({ data, onSelectAnomaly }: AnomalyTableProps) {
  const [globalFilter, setGlobalFilter] = useState("");
  const [severityFilter, setSeverityFilter] = useState<string>("all");

  const parentRef = useRef<HTMLDivElement>(null);

  // Table columns
  const columns = useMemo<ColumnDef<Anomaly>[]>(
    () => [
      {
        accessorKey: "type",
        header: "Tipo",
        cell: ({ row }) => {
          const val = row.original.type;
          const label = alertTypeName(val);
          let color = "text-fg-muted";

          if (val === "presion_baja") {
            color = "text-status-alarm";
          } else if (val === "rotura_probable") {
            color = "text-status-alarm font-bold";
          } else if (
            val === "demanda_anomala" ||
            val === "patron_atipico" ||
            val === "caudal_nocturno_alto" ||
            val === "residuo_persistente"
          ) {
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
        accessorKey: "node_id",
        header: "Nodo",
        cell: ({ row }) => (
          <span className="font-mono text-xs font-bold text-fg">
            {row.original.node_id}
          </span>
        ),
      },
      {
        accessorKey: "discord_score",
        header: "Puntaje / CUSUM",
        cell: ({ row }) => {
          const score = row.original.discord_score;
          if (score == null) {
            return <span className="text-xs text-fg-subtle" title="El backend aún no persiste el puntaje">—</span>;
          }
          const isAnalytics = row.original.origin === "analitica";
          let color = "text-fg";
          if (isAnalytics) {
            color = row.original.reference != null && score > row.original.reference ? "text-status-warning" : "text-fg";
          } else if (score >= 6) {
            color = "text-status-alarm";
          } else if (score >= 3) {
            color = "text-status-warning";
          }

          return (
            <span className={`tabular-nums font-bold text-xs ${color}`}>
              {fmtNum(score, 1)}
            </span>
          );
        },
      },
      {
        accessorKey: "severity",
        header: "Severidad",
        cell: ({ row }) => {
          const sev = row.original.severity;
          if (sev === "critical") {
            return (
              <Badge className="bg-status-alarm/15 text-status-alarm border border-status-alarm/25 text-xs font-bold py-0.5 px-2 hover:bg-status-alarm/15">
                ■ Crítica
              </Badge>
            );
          }
          if (sev === "warning") {
            return (
              <Badge className="bg-status-warning/15 text-status-warning border border-status-warning/25 text-xs font-bold py-0.5 px-2 hover:bg-status-warning/15">
                ▲ Media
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
        accessorKey: "created_at",
        header: "Detectada",
        cell: ({ row }) => {
          return (
            <span className="text-xs text-fg-muted tabular-nums">
              {fmtTimeOfDay(row.original.created_at)}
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
              e.stopPropagation(); // Avoid the click on the row
              onSelectAnomaly(row.original);
            }}
            className="grid h-11 w-11 place-items-center rounded bg-steel/10 hover:bg-steel text-steel hover:text-surface-base border border-steel/20 transition-all"
            title="Localizar en Mapa"
            aria-label={`Localizar ${row.original.node_id} en el mapa`}
          >
            <Locate className="h-3.5 w-3.5" />
          </button>
        ),
      },
    ],
    [onSelectAnomaly]
  );

  // Custom filtering by severity and global
  const filteredData = useMemo(() => {
    return data.filter((item) => {
      // Severity filter
      if (severityFilter !== "all" && item.severity !== severityFilter) {
        return false;
      }
      // Global text filter (search by node id, description, raw type or label)
      if (globalFilter) {
        const query = globalFilter.toLowerCase();
        const inNode = item.node_id.toLowerCase().includes(query);
        const inDesc = item.description.toLowerCase().includes(query);
        const inType = item.type.toLowerCase().includes(query);
        const inLabel = alertTypeName(item.type).toLowerCase().includes(query);
        return inNode || inDesc || inType || inLabel;
      }
      return true;
    });
  }, [data, severityFilter, globalFilter]);

  // TanStack Table instance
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
      sorting: [{ id: "discord_score", desc: true }], // Sort by score descending by default
    },
  });

  const { rows } = table.getRowModel();

  // Row virtualiser (@tanstack/react-virtual) for R10
  const rowVirtualizer = useVirtualizer({
    count: rows.length,
    getScrollElement: () => parentRef.current,
    estimateSize: () => 50,
    overscan: 10,
  });

  return (
    <div className="flex flex-col gap-3 h-full select-none">
      {/* Search and filter controls */}
      <div className="flex gap-2 w-full">
        <Input
          placeholder="Buscar nodo o tipo..."
          value={globalFilter}
          onChange={(e) => setGlobalFilter(e.target.value)}
          className="flex-1 bg-surface-base/40 border-fg/10 text-xs placeholder-fg-muted min-h-11 text-fg focus-visible:ring-steel"
        />
        <Select value={severityFilter} onValueChange={(val) => setSeverityFilter(val ?? "all")}>
          <SelectTrigger className="w-32 bg-surface-base/40 border-fg/10 text-xs text-fg min-h-11 focus:ring-steel">
            <SelectValue placeholder="Severidad">
              {(value: string) => SEVERITY_FILTER[value] ?? "Todas"}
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

      {/* Virtualised table */}
      <div className="flex-1 border border-fg/10 bg-surface-base/35 rounded-lg overflow-hidden flex flex-col" data-testid="anomaly-table">
        {/* Static header */}
        <div className="bg-surface-base/60 border-b border-fg/10 text-xs font-bold text-fg-muted grid grid-cols-[1.3fr_1.3fr_0.8fr_0.8fr_1.1fr_52px] px-4 py-2 text-left">
          {table.getFlatHeaders().map((header) => (
            <div key={header.id} className="truncate">
              {header.isPlaceholder
                ? null
                : flexRender(header.column.columnDef.header, header.getContext())}
            </div>
          ))}
        </div>

        {/* Container of the virtualised body */}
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
                    className="absolute left-0 top-0 w-full grid grid-cols-[1.3fr_1.3fr_0.8fr_0.8fr_1.1fr_52px] px-4 items-center border-b border-fg/5 hover:bg-fg/5 text-xs text-fg cursor-pointer transition-colors"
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
