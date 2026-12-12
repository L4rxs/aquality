// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"use client";

import React, { useState } from "react";
import { useRouter } from "next/navigation";
import { ChevronDown } from "lucide-react";
import { AnimatePresence, motion } from "framer-motion";
import {
  agruparAlertas,
  NOMBRE_ORIGEN,
  NOMBRE_TIPO,
  type AlertaActiva,
  type GrupoAlertas,
} from "@/hooks/useAlertasActivas";
import { fmtInt, timeAgo } from "@/lib/format";
import { MOVIMIENTO } from "@/lib/movimiento";
import { useMapStore } from "@/store/mapStore";
import { useUIStore } from "@/store/uiStore";

/** Marca de severidad: ■ relleno para alarma, ▲ en contorno para advertencia, guion para informativa. */
function Marca({ severidad }: { severidad: GrupoAlertas["severidad"] }) {
  if (severidad === "critical")
    return <span className="grid h-11 w-11 shrink-0 place-items-center bg-status-alarm text-lg font-bold text-surface-base" aria-hidden>■</span>;
  if (severidad === "warning")
    return (
      <span className="grid h-11 w-11 shrink-0 place-items-center border-2 border-status-warning text-lg text-status-warning" aria-hidden>
        ▲
      </span>
    );
  return <span className="grid h-11 w-11 shrink-0 place-items-center border border-line-strong text-fg-muted" aria-hidden>—</span>;
}

const NOMBRE_SEVERIDAD = { critical: "alarma", warning: "advertencia", info: "informativa" } as const;

/**
 * Alertas vigentes agrupadas por tipo, severidad y origen (F24b). Una fila por
 * grupo con cuántas son, qué nudos toca y desde cuándo; se despliega para ver
 * cada alerta. Las de la simulación dicen que vienen del modelo.
 */
export default function AlertasAgrupadas({ alertas, networkId, cargando }: { alertas: AlertaActiva[] | undefined; networkId: number; cargando: boolean }) {
  const router = useRouter();
  const setMapFocusTarget = useUIStore((s) => s.setMapFocusTarget);
  const setNetworkId = useMapStore((s) => s.setNetworkId);
  const [abierto, setAbierto] = useState<string | null>(null);
  const grupos = agruparAlertas(alertas ?? []);

  const irAlMapa = (a?: AlertaActiva) => {
    setNetworkId(networkId);
    if (a?.lon != null && a?.lat != null) setMapFocusTarget({ center: [a.lon, a.lat], zoom: 16 });
    router.push("/mapa");
  };

  return (
    <section aria-label="Alertas activas por tipo" className="rounded-lg bg-surface-card">
      <div className="flex items-baseline justify-between gap-3 border-b border-line px-4 py-3">
        <h2 className="text-lg font-bold">Alertas activas</h2>
        <span className="text-[13px] text-fg-muted">
          {cargando ? "Cargando…" : `${alertas?.length ?? 0} en ${grupos.length} ${grupos.length === 1 ? "grupo" : "grupos"}`}
        </span>
      </div>
      {cargando ? (
        <div className="space-y-2 p-4" aria-hidden>
          {[0, 1].map((i) => (
            <div key={i} className="esqueleto h-11 rounded" />
          ))}
        </div>
      ) : grupos.length === 0 ? (
        <p className="px-4 py-4 text-fg-muted">La red no tiene alertas vigentes.</p>
      ) : (
        <ul>
          {grupos.map((g) => {
            const desplegado = abierto === g.clave;
            const idLista = `grupo-${g.clave.replace(/\W/g, "-")}`;
            const nodos = g.nodos.slice(0, 3).join(", ") + (g.nodos.length > 3 ? ` y ${g.nodos.length - 3} más` : "");
            return (
              <li key={g.clave} className="border-b border-line last:border-b-0">
                <div className="flex items-center gap-3 px-4 py-2.5">
                  <Marca severidad={g.severidad} />
                  <button
                    type="button"
                    onClick={() => setAbierto(desplegado ? null : g.clave)}
                    aria-expanded={desplegado}
                    aria-controls={idLista}
                    className="pulsable flex min-h-11 min-w-0 flex-1 items-center justify-between gap-3 rounded-md px-1 text-left transition-colors hover:bg-surface-raised"
                  >
                    <span className="min-w-0">
                      <span className="flex flex-wrap items-baseline gap-x-2">
                        <span className="font-bold">{NOMBRE_TIPO[g.tipo] ?? g.tipo}</span>
                        {/* F24c (D-M2-9): las alertas agrupadas de la simulación cuentan nodos, como el mapa */}
                        <span className="metric-value font-bold" data-testid="conteo-grupo">
                          {g.nodosAfectados != null
                            ? `${fmtInt(g.nodosAfectados)} ${g.nodosAfectados === 1 ? "nodo" : "nodos"}`
                            : `× ${g.alertas.length}`}
                        </span>
                        <span className="sr-only">, {NOMBRE_SEVERIDAD[g.severidad]}</span>
                      </span>
                      <span className="block truncate text-[13px] text-fg-muted">
                        {NOMBRE_ORIGEN[g.origen] ?? g.origen} · {timeAgo(g.ultima)}
                        {nodos && (
                          <>
                            {" · "}
                            <span className="font-mono">{nodos}</span>
                          </>
                        )}
                      </span>
                    </span>
                    <ChevronDown
                      className={`h-4 w-4 shrink-0 text-fg-muted transition-transform duration-[var(--duration-normal)] ${desplegado ? "rotate-180" : ""}`}
                      aria-hidden
                    />
                  </button>
                  <button
                    type="button"
                    onClick={() => irAlMapa(g.alertas.find((a) => a.lon != null))}
                    className="pulsable h-11 shrink-0 rounded-md border border-line-strong px-3 font-semibold transition-colors hover:border-fg-subtle"
                  >
                    Ver en el mapa
                  </button>
                </div>
                <AnimatePresence initial={false}>
                  {desplegado && (
                    <motion.ul
                      id={idLista}
                      initial={{ height: 0, opacity: 0 }}
                      animate={{ height: "auto", opacity: 1 }}
                      exit={{ height: 0, opacity: 0 }}
                      transition={MOVIMIENTO.panel}
                      className="overflow-hidden"
                    >
                      {g.alertas.map((a) => (
                        <li key={a.id} className="border-t border-line py-2 pr-4 pl-[74px] text-fg-muted">
                          {a.descripcion}
                        </li>
                      ))}
                    </motion.ul>
                  )}
                </AnimatePresence>
              </li>
            );
          })}
        </ul>
      )}
    </section>
  );
}
