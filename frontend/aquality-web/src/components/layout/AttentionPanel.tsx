// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
import React, { useId, useState } from "react";
import Link from "next/link";
import { ChevronDown } from "lucide-react";
import ErrorConReintento from "@/components/ErrorConReintento";
import { OcupadoBloque } from "@/components/estado/Ocupado";
import type { AttentionItem, AttentionLevel, useModuleAttention } from "@/hooks/useModuleAttention";
import { DEMO_MODE } from "@/lib/demo";
import { timeAgo } from "@/lib/format";
import type { Module } from "./modules";

/** Shape and colour per level; the text always says it too (DESIGN.md: never colour alone). */
export const LEVEL_MARK: Record<AttentionLevel, { shape: string; color: string; border: string; accent?: string; spoken: string }> = {
  alarm: { shape: "■", color: "text-status-alarm", border: "border-status-alarm", accent: "var(--status-alarm)", spoken: "Alarma" },
  warning: { shape: "▲", color: "text-status-warning", border: "border-status-warning", accent: "var(--status-warning)", spoken: "Advertencia" },
  notice: { shape: "", color: "", border: "border-line-strong", spoken: "Pendiente" },
  no_data: { shape: "", color: "text-fg-muted", border: "border-transparent", spoken: "Sin datos" },
};

type SelectModule = (e: React.MouseEvent, m: Module) => void;
type Props = {
  attention: Pick<ReturnType<typeof useModuleAttention>, "data" | "isError" | "refetch">;
  modules: Module[];
  /** All networks at once: each detail says which one it belongs to. */
  showNetwork: boolean;
  onSelect: SelectModule;
};

/** Right side of the shift board: what needs someone, most severe first, one line each until opened. */
export default function AttentionPanel({ attention, modules, showNetwork, onSelect }: Props) {
  const { data, isError, refetch } = attention;
  const [expanded, setExpanded] = useState<string | null>(null);
  const moduleOf = (id: string) => modules.find((m) => m.path === `/${id}`);
  const rows = (data?.items ?? []).flatMap((item) => {
    const m = moduleOf(item.module);
    return m ? [{ item, module: m }] : [];
  });
  const unavailable = (data?.unavailable ?? []).map((id) => moduleOf(id)?.name ?? id);
  const nothingPending = rows.every((r) => r.item.level === "no_data");

  return (
    <section
      aria-labelledby="attention-title"
      data-testid="attention-panel"
      className="flex flex-col rounded-lg border border-line bg-surface-card p-4 lg:col-start-2 lg:row-start-1 lg:min-h-0"
    >
      <h2 id="attention-title" className="pb-2 text-lg font-semibold leading-5">
        Requiere atención
      </h2>

      {/* On a computer the list scrolls inside its frame: opening a card never moves the modules. */}
      <div className="relative lg:min-h-0 lg:flex-1">
        <div className="flex flex-col gap-2 lg:absolute lg:inset-0 lg:overflow-y-auto">
          {isError ? (
            <ErrorConReintento
              titulo="No se pudo consultar el estado de los módulos."
              detalle="Los módulos siguen disponibles."
              onReintentar={() => void refetch()}
            />
          ) : DEMO_MODE ? (
            <p className="text-fg-muted">Sin datos en el modo demo.</p>
          ) : !data ? (
            <OcupadoBloque texto="Consultando los módulos…" />
          ) : (
            <>
              {nothingPending && (
                <p className="text-fg-muted">
                  {unavailable.length > 0 ? "No hay pendientes en los módulos consultados." : "No hay nada pendiente."}
                </p>
              )}
              {rows.length > 0 && (
                <ul className="flex flex-col gap-2">
                  {rows.map(({ item, module: m }) => (
                    <AttentionCard
                      key={m.path}
                      item={item}
                      module={m}
                      expanded={expanded === m.path}
                      showNetwork={showNetwork}
                      onToggle={() => setExpanded(expanded === m.path ? null : m.path)}
                      onSelect={onSelect}
                    />
                  ))}
                </ul>
              )}
              {unavailable.length > 0 ? (
                <p role="status" className="pt-2 text-sm text-status-warning">
                  ▲ No se pudo consultar: {unavailable.join(", ")}.
                </p>
              ) : (
                !nothingPending && <p className="pt-2 text-sm text-fg-muted">Lo demás no tiene pendientes.</p>
              )}
            </>
          )}
        </div>
      </div>
    </section>
  );
}

function AttentionCard({
  item,
  module: m,
  expanded,
  showNetwork,
  onToggle,
  onSelect,
}: {
  item: AttentionItem;
  module: Module;
  expanded: boolean;
  showNetwork: boolean;
  onToggle: () => void;
  onSelect: SelectModule;
}) {
  const detailsId = useId();
  const mark = LEVEL_MARK[item.level];
  const expandable = item.details.length > 0;
  const hidden = (item.count ?? 0) - item.details.length;
  const summary = (
    <>
      <m.icon className="size-7 shrink-0" />
      <span className="min-w-0 flex-1 text-left">
        <span className={`block font-semibold leading-snug ${mark.color}`}>
          <span className="sr-only">{mark.spoken}: </span>
          {mark.shape && <span aria-hidden>{mark.shape} </span>}
          {item.message}
        </span>
        <span className="block text-sm text-fg-muted">{m.name}</span>
      </span>
    </>
  );
  const area = "flex min-h-16 min-w-0 flex-1 items-center gap-2.5 rounded-lg py-2 pl-3 pr-1";

  return (
    <li
      style={mark.accent ? ({ "--icon-accent": mark.accent } as React.CSSProperties) : undefined}
      className={`rounded-lg border ${mark.border}`}
    >
      <div className="flex items-stretch">
        {expandable ? (
          <button
            type="button"
            aria-expanded={expanded}
            aria-controls={detailsId}
            onClick={onToggle}
            className={`${area} outline-none transition-colors duration-[var(--duration-fast)] hover:bg-surface-raised focus-visible:ring-2 focus-visible:ring-fg`}
          >
            {summary}
            <ChevronDown
              className={`size-4 shrink-0 text-fg-muted transition-transform duration-[var(--duration-fast)] motion-reduce:transition-none ${expanded ? "rotate-180" : ""}`}
              aria-hidden
            />
          </button>
        ) : (
          <div className={area}>{summary}</div>
        )}
        <Link
          href={m.path}
          aria-label={`Ir al módulo ${m.name}`}
          onClick={(e) => onSelect(e, m)}
          className="flex shrink-0 items-center rounded-lg px-2.5 text-sm text-fg-muted outline-none transition-colors duration-[var(--duration-fast)] hover:bg-surface-raised hover:text-fg focus-visible:ring-2 focus-visible:ring-fg"
        >
          Ir al módulo
        </Link>
      </div>
      {expandable && (
        <div id={detailsId} hidden={!expanded} className="mx-3 border-t border-line pb-3">
          {/* Not a nested list: each card is one entry for a screen reader, and this is its content. */}
          {item.details.map((d, i) => (
            <div key={i} className="pt-3 text-sm">
              <p className="flex items-baseline justify-between gap-3">
                <span className="min-w-0 font-semibold">
                  {d.title}
                  {showNetwork && d.network && ` · ${d.network}`}
                </span>
                {d.since && (
                  <time dateTime={d.since} className="shrink-0 text-fg-muted">
                    {timeAgo(d.since)}
                  </time>
                )}
              </p>
              {d.note && <p className="line-clamp-3 text-fg-muted">{d.note}</p>}
            </div>
          ))}
          {hidden > 0 && <p className="pt-3 text-sm text-fg-muted">Hay {hidden} más en el módulo.</p>}
        </div>
      )}
    </li>
  );
}
