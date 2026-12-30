// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"use client";

import React, { useCallback, useEffect, useId, useRef, useState, useSyncExternalStore } from "react";
import Link from "next/link";
import { AnimatePresence, motion, useReducedMotion } from "framer-motion";
import { ChevronDown, LayoutGrid, Search, X } from "lucide-react";
import { useModuleAttention, type AttentionItem } from "@/hooks/useModuleAttention";
import { MOTION } from "@/lib/motion";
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
    trigger.current?.setAttribute("data-shortcut", "ready");
    return () => window.removeEventListener("keydown", onKey);
  }, [open, close, onOpenChange]);

  const ActiveIcon = active?.icon ?? LayoutGrid;
  const transition = reduceMotion ? { duration: 0 } : MOTION.normal;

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
            className="absolute inset-x-0 top-14 z-50 h-[calc(100dvh-3.5rem)] overflow-y-auto bg-surface-base"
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

type Direction = "ArrowRight" | "ArrowLeft" | "ArrowDown" | "ArrowUp";

/** Closest tile in that direction, preferring the row or column the user is in. */
function neighbour(tiles: HTMLElement[], from: HTMLElement, direction: Direction): HTMLElement | undefined {
  const horizontal = direction === "ArrowRight" || direction === "ArrowLeft";
  const forward = direction === "ArrowRight" || direction === "ArrowDown";
  const span = (r: DOMRect) => (horizontal ? { start: r.left, end: r.right } : { start: r.top, end: r.bottom });
  const across = (r: DOMRect) => (horizontal ? r.top + r.height / 2 : r.left + r.width / 2);
  const origin = from.getBoundingClientRect();
  return tiles
    .filter((el) => el !== from)
    .map((el) => ({ el, rect: el.getBoundingClientRect() }))
    .filter(({ rect }) => (forward ? span(rect).start >= span(origin).end - 1 : span(rect).end <= span(origin).start + 1))
    .sort(
      (a, b) =>
        Math.round((forward ? 1 : -1) * (span(a.rect).start - span(b.rect).start)) ||
        Math.abs(across(a.rect) - across(origin)) - Math.abs(across(b.rect) - across(origin))
    )[0]?.el;
}

const COLUMN_SPAN = { 1: "", 2: "lg:col-span-2", 4: "lg:col-span-4" };
const TILE_COLUMNS = { 1: "lg:grid-cols-1", 2: "", 4: "lg:grid-cols-4" };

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
  // Same-width columns with no gaps: the first group takes two and the rest share the others.
  const others = groups.slice(1);
  const half = Math.ceil(others.length / 2);
  const columns: { span: 1 | 2 | 4; groups: ModuleGroup[] }[] = searching
    ? matches.length > 0
      ? [{ span: 4, groups: [{ id: "results", label: "Resultados", modules: matches }] }]
      : []
    : [
        { span: 2 as const, groups: groups.slice(0, 1) },
        { span: 1 as const, groups: others.slice(0, half) },
        { span: 1 as const, groups: others.slice(half) },
      ].filter((c) => c.groups.length > 0);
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
      // The catalogue is one stop (the last) whichever tile the arrows have reached.
      const onTile = focused.getAttribute("role") === "menuitem";
      const next = (onTile ? stops.length - 1 : stops.indexOf(focused)) + (e.shiftKey ? -1 : 1);
      if (onTile || next < 0 || next >= stops.length) {
        e.preventDefault();
        stops.at(next % stops.length)?.focus();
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
      ArrowRight: () => neighbour(all, focused, "ArrowRight") ?? all[(at + 1) % all.length],
      ArrowLeft: () => neighbour(all, focused, "ArrowLeft") ?? all[(at - 1 + all.length) % all.length],
      ArrowDown: () => neighbour(all, focused, "ArrowDown"),
      ArrowUp: () => neighbour(all, focused, "ArrowUp") ?? search.current,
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
        <label className="flex h-11 w-full items-center gap-2.5 rounded-md border border-line-strong bg-surface-card px-3 focus-within:ring-2 focus-within:ring-fg sm:w-[340px] xl:w-[400px] 2xl:w-[460px]">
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

      <div className="grid flex-1 gap-4 lg:grid-cols-[minmax(0,1fr)_340px] xl:grid-cols-[minmax(0,1fr)_400px] 2xl:grid-cols-[minmax(0,1fr)_460px]">
        <AttentionPanel attention={attention} modules={modules} showNetwork={networkId === null} onSelect={select} />

        <div className="flex flex-col lg:col-start-1 lg:row-start-1 lg:rounded-lg lg:border lg:border-line lg:bg-surface-card lg:p-4">
          <div
            role="menu"
            aria-label="Módulos"
            className={`flex flex-col gap-4 lg:grid lg:grid-cols-4 ${searching ? "" : "flex-1"}`}
          >
            {columns.map((column) => (
              <div key={column.groups[0].id} role="none" className={`flex flex-col gap-4 ${COLUMN_SPAN[column.span]}`}>
                {column.groups.map((g) => (
                  <div
                    key={g.id}
                    role="group"
                    aria-labelledby={`${labelId}-${g.id}`}
                    // Height only by number of rows (basis 0): a text that wraps never misaligns the columns
                    style={{ flex: `${Math.ceil(g.modules.length / column.span)} 1 0` }}
                    className="flex flex-col"
                  >
                    <p id={`${labelId}-${g.id}`} className="pb-2 text-sm font-semibold text-fg-muted">
                      {g.label}
                    </p>
                    <div role="none" className={`grid flex-1 auto-rows-fr grid-cols-2 gap-2 ${TILE_COLUMNS[column.span]}`}>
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
            ))}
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
        mark && !active ? ({ "--icon-accent": mark.accent } as React.CSSProperties) : undefined
      }
      className={`pulsable relative flex min-h-16 items-center gap-3 rounded-lg px-3 py-2.5 outline-none transition-colors duration-[var(--duration-fast)] motion-reduce:transition-none focus-visible:ring-2 focus-visible:ring-fg lg:min-h-14 lg:flex-col lg:items-start lg:justify-center lg:gap-2 xl:flex-row xl:items-center xl:justify-start xl:gap-4 xl:px-4 ${
        active ? "pastilla-modulo" : "border border-line bg-surface-base hover:border-line-strong hover:bg-surface-raised"
      }`}
    >
      <m.icon className="size-8 shrink-0 xl:size-9 2xl:size-11" />
      {mark && (
        <span className="absolute right-3 top-2 text-sm font-bold tabular-nums" aria-hidden>
          {/* On the active blue tile red is hard to tell apart: shape and count keep the text color */}
          <span className={active ? "" : mark.color}>{mark.shape}</span> {status.count}
        </span>
      )}
      <span className="min-w-0">
        <span className="block font-semibold leading-tight 2xl:text-lg">{m.name}</span>
        <span id={descriptionId} className={`mt-0.5 text-sm leading-snug max-xl:sr-only xl:[@media(min-height:760px)]:block xl:[@media(max-height:759px)]:sr-only ${active ? "" : "text-fg-muted"}`}>
          {m.description}
        </span>
      </span>
    </Link>
  );
}
