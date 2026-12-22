// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
import React from "react";
import Link from "next/link";
import ErrorConReintento from "@/components/ErrorConReintento";
import { OcupadoBloque } from "@/components/estado/Ocupado";
import type { AttentionItem, AttentionLevel, useModuleAttention } from "@/hooks/useModuleAttention";
import { DEMO_MODE } from "@/lib/demo";
import type { Module } from "./modules";

/** Shape and colour per level; the text always says it too (DESIGN.md: never colour alone). */
export const LEVEL_MARK: Record<AttentionLevel, { shape: string; color: string; spoken: string }> = {
  alarm: { shape: "■", color: "text-status-alarm", spoken: "Alarma" },
  warning: { shape: "▲", color: "text-status-warning", spoken: "Advertencia" },
  notice: { shape: "•", color: "text-fg-muted", spoken: "Pendiente" },
  no_data: { shape: "–", color: "text-fg-subtle", spoken: "Sin datos" },
};

type Props = {
  attention: Pick<ReturnType<typeof useModuleAttention>, "data" | "isError" | "refetch">;
  modules: Module[];
  onSelect: (e: React.MouseEvent, m: Module) => void;
};

/** Right side of the shift board: what needs someone, most severe first. */
export default function AttentionPanel({ attention, modules, onSelect }: Props) {
  const { data, isError, refetch } = attention;
  const moduleOf = (id: string) => modules.find((m) => m.path === `/${id}`);
  const rows = (data?.items ?? []).flatMap((item) => {
    const m = moduleOf(item.module);
    return m ? [{ item, module: m }] : [];
  });
  const pending = rows.filter((r) => r.item.level !== "no_data");
  const withoutData = rows.filter((r) => r.item.level === "no_data");
  const unavailable = (data?.unavailable ?? []).map((id) => moduleOf(id)?.name ?? id);

  const row = ({ item, module: m }: { item: AttentionItem; module: Module }) => {
    const mark = LEVEL_MARK[item.level];
    return (
      <li key={m.path}>
        <Link
          href={m.path}
          onClick={(e) => onSelect(e, m)}
          className="flex min-h-14 items-center gap-3 rounded-md px-3 py-2 outline-none transition-colors duration-[var(--duration-fast)] hover:bg-surface-raised focus-visible:ring-2 focus-visible:ring-fg"
        >
          <span className={`w-4 shrink-0 text-center text-base ${mark.color}`} aria-hidden>
            {mark.shape}
          </span>
          <span className="min-w-0">
            <span className="sr-only">{mark.spoken}: </span>
            <span className="block font-semibold">{m.name}</span>
            <span className="block text-sm text-fg-muted">{item.message}</span>
          </span>
        </Link>
      </li>
    );
  };

  return (
    <section
      aria-labelledby="attention-title"
      data-testid="attention-panel"
      className="flex flex-col rounded-lg border border-line bg-surface-card p-3 lg:col-start-2 lg:row-start-1 lg:min-h-0"
    >
      <h2 id="attention-title" className="flex items-baseline justify-between px-3 pb-2 pt-1 text-lg font-semibold">
        Requiere atención
        {pending.length > 0 && <span className="text-sm font-normal text-fg-muted">{pending.length}</span>}
      </h2>

      <div className="lg:min-h-0 lg:flex-1 lg:overflow-y-auto">
        {isError ? (
          <ErrorConReintento
            titulo="No se pudo consultar el estado de los módulos."
            detalle="Los módulos siguen disponibles."
            onReintentar={() => void refetch()}
          />
        ) : DEMO_MODE ? (
          <p className="px-3 py-2 text-fg-muted">Sin datos en el modo demo.</p>
        ) : !data ? (
          <OcupadoBloque texto="Consultando los módulos…" />
        ) : (
          <>
            {pending.length > 0 ? (
              <ul>{pending.map(row)}</ul>
            ) : (
              <p className="px-3 py-2 text-fg-muted">
                {unavailable.length > 0 ? "No hay pendientes en los módulos consultados." : "No hay nada pendiente."}
              </p>
            )}
            {withoutData.length > 0 && (
              <>
                <h3 className="mt-3 border-t border-line px-3 pb-1 pt-4 text-sm font-semibold text-fg-muted">Sin datos</h3>
                <ul>{withoutData.map(row)}</ul>
              </>
            )}
            {unavailable.length > 0 && (
              <p role="status" className="mt-3 border-t border-line px-3 pt-4 text-sm text-status-warning">
                ▲ No se pudo consultar: {unavailable.join(", ")}.
              </p>
            )}
          </>
        )}
      </div>
    </section>
  );
}
