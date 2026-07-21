// Tabla virtualizada de anomalías STUMPY — TanStack Table + Virtual (R7)
// Virtualiza 1000+ filas sin scroll nativo del browser
// Click en fila → centra el mapa en el nodo correspondiente

import { useMemo, useRef, useCallback, useState } from 'react';
import {
  useReactTable,
  getCoreRowModel,
  getSortedRowModel,
  flexRender,
  createColumnHelper,
  type SortingState,
} from '@tanstack/react-table';
import { useVirtualizer } from '@tanstack/react-virtual';
import type { Alerta } from '@/types/hydraulic';
import {
  SEVERIDAD_COLORS,
  SEVERIDAD_LABELS,
  ALERTA_TIPO_LABELS,
} from '@/types/hydraulic';
import { Check } from 'lucide-react';
import { cn } from '@/lib/utils';

interface AnomalyTableProps {
  alertas: Alerta[];
  onRowClick?: (alerta: Alerta) => void;
  onReconocer?: (alertaId: number) => void;
}

const columnHelper = createColumnHelper<Alerta>();

export function AnomalyTable({
  alertas,
  onRowClick,
  onReconocer,
}: AnomalyTableProps) {
  const [sorting, setSorting] = useState<SortingState>([
    { id: 'discord_score', desc: true },
  ]);
  const parentRef = useRef<HTMLDivElement>(null);

  // Definición de columnas
  const columns = useMemo(
    () => [
      columnHelper.accessor('severidad', {
        header: 'Sev.',
        size: 50,
        cell: (info) => (
          <span
            style={{ backgroundColor: SEVERIDAD_COLORS[info.getValue()] }}
            className="inline-block w-2 h-2 rounded-full"
            title={SEVERIDAD_LABELS[info.getValue()]}
          />
        ),
      }),
      columnHelper.accessor('nodo_id', {
        header: 'Nodo',
        size: 80,
        cell: (info) => (
          <span className="font-mono text-[11px]">
            {info.getValue()}
          </span>
        ),
      }),
      columnHelper.accessor('tipo', {
        header: 'Tipo',
        size: 130,
        cell: (info) => ALERTA_TIPO_LABELS[info.getValue()] ?? info.getValue(),
      }),
      columnHelper.accessor('discord_score', {
        header: 'Score',
        size: 70,
        cell: (info) => (
          <span
            className={cn(
              "font-mono text-[11px]",
              info.getValue() > 0.8 ? "text-red-500" : "text-text-primary"
            )}
          >
            {info.getValue().toFixed(3)}
          </span>
        ),
      }),
      columnHelper.accessor('creada_en', {
        header: 'Fecha',
        size: 140,
        cell: (info) => {
          const d = new Date(info.getValue());
          return (
            <span className="text-[11px] text-text-secondary">
              {d.toLocaleString('es-CO', { dateStyle: 'short', timeStyle: 'short' })}
            </span>
          );
        },
      }),
      columnHelper.display({
        id: 'actions',
        header: '',
        size: 40,
        cell: (info) => (
          <button
            onClick={(e) => {
              e.stopPropagation();
              onReconocer?.(info.row.original.id);
            }}
            className="flex items-center justify-center w-6 h-6 border border-border-default rounded-md bg-transparent text-emerald-500 hover:bg-emerald-500/10 transition-colors"
            title="Reconocer alerta"
          >
            <Check size={14} />
          </button>
        ),
      }),
    ],
    [onReconocer]
  );

  // Instancia de TanStack Table
  const table = useReactTable({
    data: alertas,
    columns,
    state: { sorting },
    onSortingChange: setSorting,
    getCoreRowModel: getCoreRowModel(),
    getSortedRowModel: getSortedRowModel(),
  });

  const { rows } = table.getRowModel();

  // Virtualización de filas para soportar 1000+ rows (R7)
  const rowVirtualizer = useVirtualizer({
    count: rows.length,
    getScrollElement: () => parentRef.current,
    estimateSize: () => 36,
    overscan: 15,
  });

  const virtualRows = rowVirtualizer.getVirtualItems();
  const totalSize = rowVirtualizer.getTotalSize();

  // Click en fila → notificar al padre (para click-to-focus en mapa)
  const handleRowClick = useCallback(
    (index: number) => {
      const row = rows[index];
      if (row && onRowClick) {
        onRowClick(row.original);
      }
    },
    [rows, onRowClick]
  );

  return (
    <div className="flex flex-col h-full bg-bg-surface rounded-md border border-border-default overflow-hidden">
      {/* Header de la tabla */}
      <div className="flex border-b border-border-default bg-bg-secondary">
        {table.getHeaderGroups().map((headerGroup) =>
          headerGroup.headers.map((header) => (
            <div
              key={header.id}
              className="py-2 px-2.5 text-[10px] font-semibold uppercase tracking-wider text-text-muted select-none flex items-center"
              style={{
                width: header.getSize(),
                cursor: header.column.getCanSort() ? 'pointer' : 'default',
              }}
              onClick={header.column.getToggleSortingHandler()}
            >
              {flexRender(header.column.columnDef.header, header.getContext())}
              {header.column.getIsSorted() === 'asc' && ' ↑'}
              {header.column.getIsSorted() === 'desc' && ' ↓'}
            </div>
          ))
        )}
      </div>

      {/* Body virtualizado */}
      <div
        ref={parentRef}
        className="scada-scrollable flex-1 overflow-auto"
      >
        <div style={{ height: totalSize, position: 'relative' }}>
          {virtualRows.map((virtualRow) => {
            const row = rows[virtualRow.index];
            if (!row) return null;
            return (
              <div
                key={row.id}
                onClick={() => handleRowClick(virtualRow.index)}
                className="flex items-center absolute top-0 left-0 w-full border-b border-cyan-400/5 cursor-pointer hover:bg-white/5 transition-colors"
                style={{
                  height: virtualRow.size,
                  transform: `translateY(${virtualRow.start}px)`,
                  borderLeft: `3px solid ${SEVERIDAD_COLORS[row.original.severidad]}`,
                }}
              >
                {row.getVisibleCells().map((cell) => (
                  <div
                    key={cell.id}
                    className="px-2.5 text-xs text-text-primary overflow-hidden text-ellipsis whitespace-nowrap"
                    style={{
                      width: cell.column.getSize(),
                    }}
                  >
                    {flexRender(cell.column.columnDef.cell, cell.getContext())}
                  </div>
                ))}
              </div>
            );
          })}
        </div>
      </div>

      {/* Footer con contador */}
      <div className="py-1.5 px-3 border-t border-border-default text-[10px] text-text-muted text-right">
        <span>{alertas.length} anomalías</span>
      </div>
    </div>
  );
}
