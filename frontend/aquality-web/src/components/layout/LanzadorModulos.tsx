// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"use client";

import React, { useCallback, useEffect, useId, useRef, useSyncExternalStore } from "react";
import Link from "next/link";
import { AnimatePresence, motion, useReducedMotion } from "framer-motion";
import { ChevronDown, LayoutGrid, X } from "lucide-react";
import { DURACION, MOVIMIENTO } from "@/lib/movimiento";
import type { GrupoModulos, Modulo } from "./modulos";

const sinSuscripcion = () => () => {};

// Separación entre la entrada de un módulo y el siguiente (pedido: 20–30 ms).
const ESCALON_S = 0.025;

type Props = {
  grupos: GrupoModulos[];
  /** Módulo actual (o el recién elegido, mientras la ruta cambia). */
  activo: Modulo | null;
  abierto: boolean;
  onAbiertoChange: (abierto: boolean) => void;
  onElegir: (m: Modulo) => void;
  /** El módulo ya está elegido pero Next aún no muestra su pantalla. */
  navegando?: boolean;
};

/**
 * Lanzador de módulos de la barra superior (F24b). En reposo solo muestra el
 * módulo actual como pastilla azul; al abrirlo (clic o Ctrl+K) la barra se
 * expande con todos los módulos agrupados. La pastilla y el módulo de la
 * rejilla comparten `layoutId`, así que el elegido se transforma en la
 * pastilla en su lugar. Patrón de menú ARIA: flechas, Inicio/Fin, Esc y foco
 * atrapado mientras está abierto.
 */
export default function LanzadorModulos({ grupos, activo, abierto, onAbiertoChange, onElegir, navegando = false }: Props) {
  const idMenu = useId();
  const idGrupo = useId();
  const reducir = useReducedMotion() ?? false;
  const disparador = useRef<HTMLButtonElement>(null);
  const items = useRef<(HTMLAnchorElement | null)[]>([]);
  const planos = grupos.flatMap((g) => g.modulos);
  // En Mac el atajo es ⌘K; se decide en el cliente para no desajustar la hidratación.
  const teclaMod = useSyncExternalStore(
    sinSuscripcion,
    () => (/Mac|iPhone|iPad/.test(navigator.platform) ? "⌘" : "Ctrl"),
    () => "Ctrl"
  );

  const cerrar = useCallback(
    (devolverFoco: boolean) => {
      onAbiertoChange(false);
      if (devolverFoco) requestAnimationFrame(() => disparador.current?.focus());
    },
    [onAbiertoChange]
  );

  // Ctrl+K / ⌘K abre y cierra desde cualquier parte; Esc cierra.
  useEffect(() => {
    const alPulsar = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        if (abierto) cerrar(true);
        else onAbiertoChange(true);
      } else if (e.key === "Escape" && abierto) {
        e.preventDefault();
        cerrar(true);
      }
    };
    window.addEventListener("keydown", alPulsar);
    // F24d: marca en el botón que el atajo ya escucha (las E2E lo esperan antes de pulsar Ctrl+K;
    // antes de hidratar la tecla se perdía).
    disparador.current?.setAttribute("data-atajo", "listo");
    return () => window.removeEventListener("keydown", alPulsar);
  }, [abierto, cerrar, onAbiertoChange]);

  // Al abrir, el foco va al módulo actual (o al primero).
  useEffect(() => {
    if (!abierto) return;
    const i = Math.max(0, planos.findIndex((m) => m.path === activo?.path));
    const id = requestAnimationFrame(() => items.current[i]?.focus());
    return () => cancelAnimationFrame(id);
    // Solo al abrir: no se reenfoca si cambian los módulos con el menú abierto.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [abierto]);

  const mover = (desde: number, paso: number | "inicio" | "fin") => {
    const n = planos.length;
    const destino = paso === "inicio" ? 0 : paso === "fin" ? n - 1 : (desde + paso + n) % n;
    items.current[destino]?.focus();
  };

  const alTeclearEnMenu = (e: React.KeyboardEvent) => {
    const actual = items.current.findIndex((el) => el === document.activeElement);
    const teclas: Record<string, number | "inicio" | "fin"> = {
      ArrowDown: 1,
      ArrowRight: 1,
      ArrowUp: -1,
      ArrowLeft: -1,
      Home: "inicio",
      End: "fin",
    };
    if (e.key in teclas) {
      e.preventDefault();
      mover(actual, teclas[e.key]);
    } else if (e.key === "Tab") {
      // Foco atrapado: Tab recorre los módulos sin salir del lanzador.
      e.preventDefault();
      mover(actual, e.shiftKey ? -1 : 1);
    }
  };

  const t = (base: object) => (reducir ? { duration: 0 } : base);
  // F24d: con movimiento reducido no hay estado inicial: el primer cuadro ya es el final. Con
  // `initial` y duración 0, Framer pintaba un cuadro con opacidad 0 antes de animar, y en un
  // equipo cargado ese cuadro duraba lo bastante para verse (y para que la E2E fallara).
  const desde = <T,>(inicial: T): T | false => (reducir ? false : inicial);
  const transicionPastilla = { layout: t(MOVIMIENTO.panel) };
  const IconoActivo = activo?.icono ?? LayoutGrid;

  return (
    <>
      <button
        ref={disparador}
        type="button"
        aria-haspopup="menu"
        aria-expanded={abierto}
        aria-controls={idMenu}
        aria-keyshortcuts="Control+K Meta+K"
        aria-label={abierto ? "Cerrar el lanzador de módulos" : `${activo?.name ?? "Módulos"}: cambiar de módulo`}
        title={abierto ? "Cerrar (Esc)" : "Cambiar de módulo (Ctrl+K)"}
        onClick={() => (abierto ? cerrar(false) : onAbiertoChange(true))}
        className="pulsable flex h-11 shrink-0 items-center rounded-full"
      >
        {abierto ? (
          <span className="flex h-10 items-center gap-2 rounded-full border border-line px-3.5 font-semibold text-fg-muted">
            <X className="size-4" aria-hidden />
            <span className="max-sm:sr-only">Módulos</span>
          </span>
        ) : (
          <motion.span
            layoutId={activo ? `modulo-${activo.path}` : "modulo-ninguno"}
            transition={transicionPastilla}
            aria-busy={navegando || undefined}
            className="pastilla-modulo relative flex h-10 items-center gap-2 overflow-hidden rounded-full px-3.5 font-semibold max-sm:px-3"
          >
            {/* Mientras Next prepara la pantalla nueva, la pastilla ya está en su sitio
                y una línea fina indica que falta poco: sin saltos ni pantallas en blanco. */}
            {navegando && (
              <span className="absolute inset-x-3 bottom-1 h-0.5 overflow-hidden rounded-full" aria-hidden>
                <span className="barra-indeterminada absolute inset-y-0 w-1/3 rounded-full bg-current opacity-70" />
              </span>
            )}
            <IconoActivo className="size-[18px] shrink-0" aria-hidden />
            <span className="whitespace-nowrap max-sm:sr-only">{activo?.name ?? "Módulos"}</span>
            <ChevronDown className="size-4 shrink-0 opacity-80" aria-hidden />
          </motion.span>
        )}
      </button>

      <AnimatePresence>
        {abierto && (
          <motion.div
            key="velo"
            aria-hidden
            onClick={() => cerrar(false)}
            className="fixed inset-x-0 bottom-0 top-14 z-40 bg-surface-base/60"
            initial={desde({ opacity: 0 })}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0 }}
            transition={t(MOVIMIENTO.normal)}
          />
        )}
        {abierto && (
          <motion.div
            key="lanzador"
            id={idMenu}
            role="menu"
            aria-label="Módulos"
            data-testid="app-sidebar"
            onKeyDown={alTeclearEnMenu}
            className="absolute inset-x-0 top-full z-50 max-h-[calc(100dvh-3.5rem)] overflow-y-auto border-b border-line bg-surface-card px-4 pb-5 pt-3 shadow-[0_12px_24px_-12px_rgb(0_0_0/0.45)] max-md:rounded-b-xl"
            initial={desde({ clipPath: "inset(0 0 100% 0)" })}
            animate={{ clipPath: "inset(0 0 0% 0)" }}
            exit={{ clipPath: "inset(0 0 100% 0)", transition: t({ duration: DURACION.lenta, ease: MOVIMIENTO.panel.ease }) }}
            transition={t(MOVIMIENTO.panel)}
          >
            <div className="mx-auto grid max-w-[1180px] grid-cols-2 gap-x-3 gap-y-4 sm:gap-x-6 lg:grid-cols-[repeat(auto-fit,minmax(170px,1fr))]">
              {grupos.map((g) => (
                <div key={g.id} role="group" aria-labelledby={`${idGrupo}-${g.id}`} className="flex flex-col gap-0.5">
                  <motion.p
                    id={`${idGrupo}-${g.id}`}
                    className="px-3 pb-1 text-[12px] font-semibold uppercase tracking-[0.08em] text-fg-subtle"
                    initial={desde({ opacity: 0 })}
                    animate={{ opacity: 1 }}
                    exit={{ opacity: 0, transition: t(MOVIMIENTO.rapido) }}
                    transition={t({ ...MOVIMIENTO.normal, delay: 0.04 })}
                  >
                    {g.rotulo}
                  </motion.p>
                  {g.modulos.map((m) => {
                    const i = planos.indexOf(m);
                    const esActivo = m.path === activo?.path;
                    const Icono = m.icono;
                    return (
                      <Link
                        key={m.path}
                        ref={(el) => {
                          items.current[i] = el;
                        }}
                        href={m.path}
                        role="menuitem"
                        tabIndex={-1}
                        aria-current={esActivo ? "page" : undefined}
                        onClick={(e) => {
                          if (e.metaKey || e.ctrlKey || e.shiftKey || e.button !== 0) return;
                          onElegir(m);
                        }}
                        className="group/modulo rounded-full outline-none"
                      >
                        <motion.span
                          layoutId={`modulo-${m.path}`}
                          transition={{ ...t({ ...MOVIMIENTO.normal, delay: 0.06 + i * ESCALON_S }), ...transicionPastilla }}
                          initial={esActivo ? false : desde({ opacity: 0, y: -6 })}
                          animate={{ opacity: 1, y: 0 }}
                          exit={{ opacity: 0, transition: t(MOVIMIENTO.rapido) }}
                          className={`flex h-11 items-center gap-2.5 rounded-full px-3 font-semibold transition-colors duration-[var(--duration-fast)] group-focus-visible/modulo:ring-2 group-focus-visible/modulo:ring-fg ${
                            esActivo ? "pastilla-modulo" : "text-fg hover:bg-surface-raised group-focus-visible/modulo:bg-surface-raised"
                          }`}
                        >
                          <Icono className={`size-[18px] shrink-0 ${esActivo ? "" : "text-fg-muted"}`} aria-hidden />
                          {m.name}
                        </motion.span>
                      </Link>
                    );
                  })}
                </div>
              ))}
            </div>
            {/* Atajo discreto para que se descubra; solo con el lanzador abierto, nunca en la pastilla */}
            <p className="mx-auto mt-4 flex max-w-[1180px] items-center justify-end gap-1.5 px-3 text-[12px] text-fg-subtle max-md:hidden">
              <kbd className="rounded border border-line px-1.5 py-px font-mono">{teclaMod}</kbd>
              <kbd className="rounded border border-line px-1.5 py-px font-mono">K</kbd>
              <span>abre y cierra · flechas · Esc</span>
            </p>
          </motion.div>
        )}
      </AnimatePresence>
    </>
  );
}
