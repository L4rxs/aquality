// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"use client";

import React, { useCallback, useEffect, useId, useRef, useState, useSyncExternalStore } from "react";
import Link from "next/link";
import { AnimatePresence, motion, useReducedMotion } from "framer-motion";
import { ChevronDown, LayoutGrid, Search, X } from "lucide-react";
import { useModuleAttention, type AttentionItem } from "@/hooks/useModuleAttention";
import { MOVIMIENTO } from "@/lib/movimiento";
import { currentShift } from "@/lib/shift";
import AttentionPanel, { LEVEL_MARK } from "./AttentionPanel";
import { filterGroups, type Module, type ModuleGroup } from "./modules";

const noSubscription = () => () => {};

type Props = {
  groups: ModuleGroup[];
  /** Current module (or the one just chosen, while the route changes). */
  active: Module | null;
  open: boolean;
  onOpenChange: (open: boolean) => void;
  onSelect: (m: Module) => void;
  /** The module is chosen but Next has not shown its screen yet. */
  navigating?: boolean;
  networkId: number | null;
  networkName: string;
};

/**
 * Module launcher. At rest it only shows the current module as a blue pill; opened
 * (click or Ctrl+K) it is the full-screen shift board: every module as a tile on the
 * left and what needs attention on the right.
 */
export default function ModuleLauncher(props: Props) {
  const { active, open, onOpenChange, navigating = false } = props;
  const boardId = useId();
  const trigger = useRef<HTMLButtonElement>(null);
  const reduceMotion = useReducedMotion() ?? false;

  const close = useCallback(
    (returnFocus: boolean) => {
      onOpenChange(false);
      if (returnFocus) requestAnimationFrame(() => trigger.current?.focus());
    },
    [onOpenChange]
  );

  // Ctrl+K / ⌘K toggles from anywhere; Esc closes.
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        if (open) close(true);
        else onOpenChange(true);
      } else if (e.key === "Escape" && open) {
        e.preventDefault();
        close(true);
      }
    };
    window.addEventListener("keydown", onKey);
    // Tells the E2E tests that the shortcut is already listening (before hydration the key is lost).
    trigger.current?.setAttribute("data-atajo", "listo");
    return () => window.removeEventListener("keydown", onKey);
  }, [open, close, onOpenChange]);

  const ActiveIcon = active?.icon ?? LayoutGrid;
  const transition = reduceMotion ? { duration: 0 } : MOVIMIENTO.normal;

  return (
    <>
      <button
        ref={trigger}
        type="button"
        aria-haspopup="dialog"
        aria-expanded={open}
        aria-controls={boardId}
        aria-keyshortcuts="Control+K Meta+K"
        aria-label={open ? "Cerrar el lanzador de módulos" : `${active?.name ?? "Módulos"}: cambiar de módulo`}
        title={open ? "Cerrar (Esc)" : "Cambiar de módulo (Ctrl+K)"}
        onClick={() => (open ? close(false) : onOpenChange(true))}
        className="pulsable flex h-11 shrink-0 items-center rounded-full"
      >
        {open ? (
          <span className="flex h-10 items-center gap-2 rounded-full border border-line px-3.5 font-semibold text-fg-muted">
            <X className="size-4" aria-hidden />
            <span className="max-sm:sr-only">Módulos</span>
          </span>
        ) : (
          <span
            aria-busy={navigating || undefined}
            className="pastilla-modulo relative flex h-10 items-center gap-2 overflow-hidden rounded-full px-3.5 font-semibold max-sm:px-3"
          >
            {/* While Next prepares the new screen, a thin line says it is on its way: no jumps, no blanks. */}
            {navigating && (
              <span className="absolute inset-x-3 bottom-1 h-0.5 overflow-hidden rounded-full" aria-hidden>
                <span className="barra-indeterminada absolute inset-y-0 w-1/3 rounded-full bg-current opacity-70" />
              </span>
            )}
            <ActiveIcon className="size-5 shrink-0" />
            <span className="whitespace-nowrap max-sm:sr-only">{active?.name ?? "Módulos"}</span>
            <ChevronDown className="size-4 shrink-0 opacity-80" aria-hidden />
          </span>
        )}
      </button>

      <AnimatePresence>
        {open && (
          <motion.div
            key="board"
            id={boardId}
            role="dialog"
            aria-modal="true"
            aria-label="Tablero de turno"
            data-testid="shift-board"
            className="absolute inset-x-0 top-full z-50 h-[calc(100dvh-3.5rem)] overflow-y-auto bg-surface-base"
            // Reduced motion has no initial state: the first frame is already the final one.
            initial={reduceMotion ? false : { opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0 }}
            transition={transition}
          >
            <ShiftBoard {...props} />
          </motion.div>
        )}
      </AnimatePresence>
    </>
  );
}

/** Closest tile above or below, keeping the column the user is in. */
function verticalNeighbour(tiles: HTMLElement[], from: HTMLElement, direction: 1 | -1): HTMLElement | undefined {
  const origin = from.getBoundingClientRect();
  const center = (r: DOMRect) => r.left + r.width / 2;
  return tiles
    .map((el) => ({ el, rect: el.getBoundingClientRect() }))
    .filter(({ rect }) => (direction === 1 ? rect.top >= origin.bottom - 1 : rect.bottom <= origin.top + 1))
    .sort(
      (a, b) =>
        Math.round(direction * (a.rect.top - b.rect.top)) ||
        Math.abs(center(a.rect) - center(origin)) - Math.abs(center(b.rect) - center(origin))
    )[0]?.el;
}

function ShiftBoard({ groups, active, open, onSelect, networkId, networkName }: Props) {
  const [query, setQuery] = useState("");
  const [shift] = useState(() => currentShift(new Date()));
  const labelId = useId();
  const board = useRef<HTMLDivElement>(null);
  const search = useRef<HTMLInputElement>(null);
  const attention = useModuleAttention(networkId, open);
  const modKey = useSyncExternalStore(
    noSubscription,
    () => (/Mac|iPhone|iPad/.test(navigator.platform) ? "⌘" : "Ctrl"),
    () => "Ctrl"
  );

  const modules = groups.flatMap((g) => g.modules);
  const visible = filterGroups(groups, query);
  const matches = visible.flatMap((g) => g.modules);
  const searching = query.trim() !== "";
  // The first group fills its own rows; the others go in pairs so no column is left half empty.
  const rows: ModuleGroup[][] = searching
    ? matches.length > 0
      ? [[{ id: "results", label: "Resultados", modules: matches }]]
      : []
    : [groups.slice(0, 1), groups.slice(1, 3), groups.slice(3)].filter((r) => r.length > 0);
  // One tab stop for the whole catalogue: the current module, or the first one shown.
  const tabStop = matches.find((m) => m.path === active?.path) ?? matches[0];
  const statusOf = (m: Module) =>
    attention.data?.items.find((i) => `/${i.module}` === m.path && (i.level === "alarm" || i.level === "warning"));

  const tiles = () => [...(board.current?.querySelectorAll<HTMLElement>('[role="menuitem"]') ?? [])];

  // On open, focus the current module.
  useEffect(() => {
    const id = requestAnimationFrame(() =>
      board.current?.querySelector<HTMLElement>('[role="menuitem"][tabindex="0"]')?.focus()
    );
    return () => cancelAnimationFrame(id);
  }, []);

  const select = (e: React.MouseEvent, m: Module) => {
    if (e.metaKey || e.ctrlKey || e.shiftKey || e.button !== 0) return;
    onSelect(m);
  };

  const onKeyDown = (e: React.KeyboardEvent) => {
    const focused = document.activeElement as HTMLElement;
    if (e.key === "Tab") {
      // Focus stays inside the board while it is open.
      const stops = [...board.current!.querySelectorAll<HTMLElement>('input, button, a:not([tabindex="-1"])')];
      const edge = e.shiftKey ? stops[0] : stops.at(-1);
      if (focused === edge) {
        e.preventDefault();
        (e.shiftKey ? stops.at(-1) : stops[0])?.focus();
      }
      return;
    }
    if (focused === search.current) {
      if (e.key === "ArrowDown") {
        e.preventDefault();
        tiles()[0]?.focus();
      } else if (e.key === "Enter" && searching) {
        e.preventDefault();
        tiles()[0]?.click();
      }
      return;
    }
    if (e.key.length === 1 && e.key !== " " && !e.ctrlKey && !e.metaKey && !e.altKey) {
      search.current?.focus(); // start typing anywhere: the character lands in the search box
      return;
    }
    const all = tiles();
    const at = all.indexOf(focused);
    if (at === -1) return;
    const target: Record<string, () => HTMLElement | null | undefined> = {
      ArrowRight: () => all[(at + 1) % all.length],
      ArrowLeft: () => all[(at - 1 + all.length) % all.length],
      ArrowDown: () => verticalNeighbour(all, focused, 1),
      ArrowUp: () => verticalNeighbour(all, focused, -1) ?? search.current,
      Home: () => all[0],
      End: () => all.at(-1),
    };
    if (e.key in target) {
      e.preventDefault();
      target[e.key]()?.focus();
    }
  };

  return (
    <div
      ref={board}
      onKeyDown={onKeyDown}
      className="mx-auto flex min-h-full max-w-[2200px] flex-col gap-4 px-4 py-4 sm:px-6"
    >
      <header className="flex flex-wrap items-end justify-between gap-x-6 gap-y-3">
        <div data-testid="shift-heading">
          <h1 className="text-[28px] font-semibold leading-tight">{shift.title}</h1>
          <p className="text-fg-muted">
            {shift.date} · {networkName}
          </p>
        </div>
        <label className="flex h-11 w-full items-center gap-2.5 rounded-md border border-line-strong bg-surface-card px-3 focus-within:ring-2 focus-within:ring-fg sm:w-80">
          <Search className="size-4 shrink-0 text-fg-muted" aria-hidden />
          <span className="sr-only">Buscar módulo</span>
          <input
            ref={search}
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Buscar módulo"
            autoComplete="off"
            className="min-w-0 flex-1 bg-transparent text-base outline-none placeholder:text-fg-subtle"
          />
        </label>
      </header>

      <div className="grid flex-1 gap-4 lg:grid-cols-[minmax(0,1fr)_320px] xl:grid-cols-[minmax(0,1fr)_380px]">
        <AttentionPanel attention={attention} modules={modules} onSelect={select} />

        <div className="flex flex-col lg:col-start-1 lg:row-start-1">
          <div role="menu" aria-label="Módulos" className="flex flex-1 flex-col gap-4">
            {rows.map((row) => {
              const columns = searching ? 4 : Math.min(4, row[0].modules.length) + (row[1]?.modules.length ?? 0);
              return (
                <div
                  key={row[0].id}
                  role="none"
                  style={
                    {
                      "--columns": columns,
                      flexGrow: searching ? 0 : Math.ceil(row[0].modules.length / 4),
                    } as React.CSSProperties
                  }
                  className="flex flex-col gap-4 lg:grid lg:grid-cols-[repeat(var(--columns),minmax(0,1fr))] lg:gap-3"
                >
                  {row.map((g) => (
                    <div
                      key={g.id}
                      role="group"
                      aria-labelledby={`${labelId}-${g.id}`}
                      style={{ "--span": Math.min(columns, g.modules.length) } as React.CSSProperties}
                      className="flex flex-col lg:col-[span_var(--span)]"
                    >
                      <p id={`${labelId}-${g.id}`} className="pb-1.5 text-sm font-semibold text-fg-muted">
                        {g.label}
                      </p>
                      <div
                        role="none"
                        className="grid flex-1 auto-rows-fr grid-cols-2 gap-3 md:grid-cols-4 lg:grid-cols-[repeat(var(--span),minmax(0,1fr))]"
                      >
                        {g.modules.map((m) => (
                          <ModuleTile
                            key={m.path}
                            module={m}
                            active={m.path === active?.path}
                            tabStop={m === tabStop}
                            status={statusOf(m)}
                            onSelect={select}
                          />
                        ))}
                      </div>
                    </div>
                  ))}
                </div>
              );
            })}
          </div>
          <p role="status" className={searching && matches.length === 0 ? "py-6 text-fg-muted" : "sr-only"}>
            {searching ? (matches.length === 0 ? `Ningún módulo coincide con “${query.trim()}”.` : `${matches.length} módulos`) : ""}
          </p>
        </div>
      </div>

      <p className="flex items-center gap-1.5 text-[13px] text-fg-subtle max-lg:hidden">
        <kbd className="rounded border border-line px-1.5 py-px font-mono">{modKey}</kbd>
        <kbd className="rounded border border-line px-1.5 py-px font-mono">K</kbd>
        <span>abre y cierra · escriba para buscar · flechas · Esc</span>
      </p>
    </div>
  );
}

function ModuleTile({
  module: m,
  active,
  tabStop,
  status,
  onSelect,
}: {
  module: Module;
  active: boolean;
  tabStop: boolean;
  status: AttentionItem | undefined;
  onSelect: (e: React.MouseEvent, m: Module) => void;
}) {
  const descriptionId = useId();
  const mark = status && LEVEL_MARK[status.level];
  return (
    <Link
      href={m.path}
      role="menuitem"
      tabIndex={tabStop ? 0 : -1}
      aria-current={active ? "page" : undefined}
      aria-label={status ? `${m.name}: ${status.message}` : m.name}
      aria-describedby={descriptionId}
      onClick={(e) => onSelect(e, m)}
      // The icon's accent lights up with the module's status; otherwise it stays neutral.
      style={
        status && ({ "--icon-accent": status.level === "alarm" ? "var(--status-alarm)" : "var(--status-warning)" } as React.CSSProperties)
      }
      className={`pulsable relative flex min-h-16 items-center gap-3 rounded-lg px-3 py-2.5 outline-none transition-colors duration-[var(--duration-fast)] focus-visible:ring-2 focus-visible:ring-fg lg:min-h-24 lg:flex-col lg:items-start lg:justify-between lg:px-4 ${
        active ? "pastilla-modulo" : "border border-line bg-surface-card hover:border-line-strong hover:bg-surface-raised"
      }`}
    >
      <m.icon className="size-8 shrink-0 [@media(min-width:1024px)_and_(min-height:840px)]:size-10" />
      {mark && (
        <span className="absolute right-3 top-3 text-sm font-bold tabular-nums" aria-hidden>
          {/* The count keeps the text color: red text fails AA on the active blue tile */}
          <span className={mark.color}>{mark.shape}</span> {status.count}
        </span>
      )}
      <span className="min-w-0">
        <span className="block font-semibold leading-tight lg:text-base">{m.name}</span>
        <span id={descriptionId} className={`mt-0.5 text-sm leading-snug max-xl:sr-only xl:block ${active ? "" : "text-fg-muted"}`}>
          {m.description}
        </span>
      </span>
    </Link>
  );
}
