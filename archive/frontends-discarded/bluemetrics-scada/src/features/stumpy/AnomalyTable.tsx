// Tabla virtualizada de anomalías STUMPY — TanStack Table + Virtual (R7)
// Virtualiza 1000+ filas sin scroll nativo del browser
// Click en fila → centra el mapa en el nodo correspondiente

import { useMemo, useRef, useCallback } from 'react';
import {
  useReactTable,
  getCoreRowModel,
  getSortedRowModel,
  flexRender,
  createColumnHelper,
  type SortingState,
} from '@tanstack/react-table';
import { useVirtualizer } from '@tanstack/react-virtual';
import { useState } from 'react';
import type { Alerta } from '@/types/hydraulic';
import {
  SEVERIDAD_COLORS,
  SEVERIDAD_LABELS,
  ALERTA_TIPO_LABELS,
} from '@/types/hydraulic';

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
            style={{
              display: 'inline-block',
              width: 8,
              height: 8,
              borderRadius: '50%',
              backgroundColor: SEVERIDAD_COLORS[info.getValue()],
            }}
            title={SEVERIDAD_LABELS[info.getValue()]}
          />
        ),
      }),
      columnHelper.accessor('nodo_id', {
        header: 'Nodo',
        size: 80,
        cell: (info) => (
          <span style={{ fontFamily: 'var(--scada-font-mono)', fontSize: 11 }}>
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
            style={{
              fontFamily: 'var(--scada-font-mono)',
              fontSize: 11,
              color: info.getValue() > 0.8 ? 'var(--scada-alarm)' : 'var(--scada-text-primary)',
            }}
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
            <span style={{ fontSize: 11, color: 'var(--scada-text-secondary)' }}>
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
            style={ackButtonStyle}
            title="Reconocer alerta"
          >
            ✓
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
    <div style={tableWrapperStyle}>
      {/* Header de la tabla */}
      <div style={tableHeaderRowStyle}>
        {table.getHeaderGroups().map((headerGroup) =>
          headerGroup.headers.map((header) => (
            <div
              key={header.id}
              style={{
                ...headerCellStyle,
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
        className="scada-scrollable"
        style={{ flex: 1, overflow: 'auto' }}
      >
        <div style={{ height: totalSize, position: 'relative' }}>
          {virtualRows.map((virtualRow) => {
            const row = rows[virtualRow.index];
            if (!row) return null;
            return (
              <div
                key={row.id}
                onClick={() => handleRowClick(virtualRow.index)}
                style={{
                  ...rowStyle,
                  height: virtualRow.size,
                  transform: `translateY(${virtualRow.start}px)`,
                  borderLeft: `3px solid ${SEVERIDAD_COLORS[row.original.severidad]}`,
                }}
              >
                {row.getVisibleCells().map((cell) => (
                  <div
                    key={cell.id}
                    style={{
                      ...cellStyle,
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
      <div style={footerStyle}>
        <span>{alertas.length} anomalías</span>
      </div>
    </div>
  );
}

// ── Estilos ─────────────────────────────────────────────────────────────

const tableWrapperStyle: React.CSSProperties = {
  display: 'flex',
  flexDirection: 'column',
  height: '100%',
  backgroundColor: 'var(--scada-bg-surface)',
  borderRadius: 6,
  border: '1px solid var(--scada-border)',
  overflow: 'hidden',
};

const tableHeaderRowStyle: React.CSSProperties = {
  display: 'flex',
  borderBottom: '1px solid var(--scada-border)',
  backgroundColor: 'var(--scada-bg-secondary)',
};

const headerCellStyle: React.CSSProperties = {
  padding: '8px 10px',
  fontSize: 10,
  fontWeight: 600,
  textTransform: 'uppercase',
  letterSpacing: '0.06em',
  color: 'var(--scada-text-muted)',
  userSelect: 'none',
};

const rowStyle: React.CSSProperties = {
  display: 'flex',
  alignItems: 'center',
  position: 'absolute',
  top: 0,
  left: 0,
  width: '100%',
  borderBottom: '1px solid rgba(79,195,247,0.06)',
  cursor: 'pointer',
  transition: 'background-color 100ms',
};

const cellStyle: React.CSSProperties = {
  padding: '0 10px',
  fontSize: 12,
  color: 'var(--scada-text-primary)',
  overflow: 'hidden',
  textOverflow: 'ellipsis',
  whiteSpace: 'nowrap',
};

const ackButtonStyle: React.CSSProperties = {
  width: 24,
  height: 24,
  border: '1px solid var(--scada-border)',
  borderRadius: 4,
  background: 'transparent',
  color: 'var(--scada-normal)',
  cursor: 'pointer',
  fontSize: 12,
  display: 'flex',
  alignItems: 'center',
  justifyContent: 'center',
};

const footerStyle: React.CSSProperties = {
  padding: '6px 12px',
  borderTop: '1px solid var(--scada-border)',
  fontSize: 10,
  color: 'var(--scada-text-muted)',
  textAlign: 'right',
};
